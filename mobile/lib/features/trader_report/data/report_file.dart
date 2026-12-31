import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/platform/single_pick.dart';

// ═══════════════════════════════════════════════════════════
// ملف تقرير MT5 قبل الرفع: الاختيار والفحص
// ═══════════════════════════════════════════════════════════
//
// الخصوصية: الملف الأصلي ما بينحفظ أبدًا. البايتات بالذاكرة بس لحد ما يخلص
// الطلب، ونسخ file_picker المؤقتة بتنمسح بعد القراءة مباشرة.

/// حد الخادم (`POST /me/trader/evaluate`): 20,000,000 بايت
const int kMaxReportBytes = 20000000;

/// الامتدادات المقبولة (حروف صغيرة، بلا نقطة)
const List<String> kReportExtensions = ['html', 'htm', 'xlsx'];

/// كم بايت من أول الملف منفحص لـ HTML (بعد BOM أو مسافات)
const int kHtmlSniffBytes = 2048;

/// ملف مقروء وجاهز للرفع (بالذاكرة)
@immutable
final class ReportUpload {
  const ReportUpload({required this.bytes, required this.fileName});

  final Uint8List bytes;
  final String fileName;

  int get size => bytes.length;

  bool get isXlsx => fileName.toLowerCase().endsWith('.xlsx');

  String get contentType => isXlsx ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' : 'text/html';

  @override
  String toString() => 'ReportUpload(${bytes.length} bytes)';
}

enum ReportFileProblem {
  /// مش .html / .htm / .xlsx
  wrongType,

  /// أكبر من [kMaxReportBytes]
  tooLarge,

  /// فاضي، أو المحتوى مش HTML / XLSX
  notReport,

  /// ما انقرا
  unreadable,
}

final class ReportFileException implements Exception {
  const ReportFileException(this.problem);

  final ReportFileProblem problem;

  @override
  String toString() => 'ReportFileException(${problem.name})';
}

/// الامتداد مقبول؟
bool hasReportExtension(String fileName) {
  final dot = fileName.lastIndexOf('.');
  if (dot < 0) return false;
  return kReportExtensions.contains(fileName.substring(dot + 1).toLowerCase());
}

/// المحتوى بيشبه الامتداد؟ XLSX = zip (`PK`)، HTML = `<html` أو `<!DOCTYPE` قريب
/// من الأول (بعد BOM، مسافات، أو `<?xml`). MT5 بيكتب HTML بـ UTF-16 أحيانًا، فمنشيل
/// البايتات الصفر قبل ما نفحص.
bool sniffReport(Uint8List bytes, String fileName) {
  if (bytes.isEmpty) return false;
  final lower = fileName.toLowerCase();
  if (lower.endsWith('.xlsx')) {
    return bytes.length >= 2 && bytes[0] == 0x50 && bytes[1] == 0x4B;
  }
  final head = bytes.length > kHtmlSniffBytes ? bytes.sublist(0, kHtmlSniffBytes) : bytes;
  final ascii = String.fromCharCodes([
    for (final b in head)
      if (b != 0 && b < 128) b
  ]).toLowerCase();
  return ascii.contains('<html') || ascii.contains('<!doctype');
}

/// الفحص كله قبل الرفع (امتداد → حجم → محتوى). بيرمي [ReportFileException].
ReportUpload checkReportFile(Uint8List bytes, String fileName) {
  if (!hasReportExtension(fileName)) throw const ReportFileException(ReportFileProblem.wrongType);
  if (bytes.length > kMaxReportBytes) throw const ReportFileException(ReportFileProblem.tooLarge);
  if (!sniffReport(bytes, fileName)) throw const ReportFileException(ReportFileProblem.notReport);
  return ReportUpload(bytes: bytes, fileName: fileName);
}

/// اختيار الملف من الجهاز. null = المستخدم سكّر بلا اختيار.
abstract interface class ReportFilePicker {
  Future<ReportUpload?> pick();
}

/// file_picker: الحجم بيتفحص من `PlatformFile.size` **قبل** القراءة (ملف كبير
/// ما بيدخل الذاكرة أصلًا)؛ القراءة من المسار، وبعدها النسخ المؤقتة بتنمسح
/// (`clearTemporaryFiles`). على المنصات بلا مسار (web) منستعمل `bytes`.
final class DeviceReportFilePicker implements ReportFilePicker {
  const DeviceReportFilePicker();

  @override
  Future<ReportUpload?> pick() async {
    final FilePickerResult? result;
    try {
      result = await FilePicker.platform.pickFiles(
        type: FileType.custom,
        allowedExtensions: kReportExtensions,
        withData: kIsWeb,
        allowMultiple: false,
      );
    } on PlatformException catch (e) {
      // FINAL-PICKER: SinglePick بيحوّلها لـ PickerAlreadyActive (رسالة + محاولة جديدة)
      if (isPickerAlreadyActive(e)) rethrow;
      throw const ReportFileException(ReportFileProblem.unreadable);
    } on Object {
      throw const ReportFileException(ReportFileProblem.unreadable);
    }
    if (result == null || result.files.isEmpty) return null;
    final file = result.files.single;
    try {
      if (!hasReportExtension(file.name)) throw const ReportFileException(ReportFileProblem.wrongType);
      if (file.size > kMaxReportBytes) throw const ReportFileException(ReportFileProblem.tooLarge);
      final Uint8List bytes;
      if (file.bytes != null) {
        bytes = file.bytes!;
      } else if (file.path != null) {
        try {
          bytes = await File(file.path!).readAsBytes();
        } on Object {
          throw const ReportFileException(ReportFileProblem.unreadable);
        }
      } else {
        throw const ReportFileException(ReportFileProblem.unreadable);
      }
      return checkReportFile(bytes, file.name);
    } finally {
      await _clearTemporaryCopies();
    }
  }

  static Future<void> _clearTemporaryCopies() async {
    if (kIsWeb) return;
    try {
      await FilePicker.platform.clearTemporaryFiles();
    } on Object {
      // ما في نسخ (iOS بيقرأ بمكانه أحيانًا) أو المنصة ما بتدعمها
    }
  }
}

/// الاختبارات بتبدّله بـ picker وهمي
final reportFilePickerProvider = Provider<ReportFilePicker>((ref) => const DeviceReportFilePicker());
