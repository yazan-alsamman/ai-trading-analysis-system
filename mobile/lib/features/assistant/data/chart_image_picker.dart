import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';

import '../../../core/platform/single_pick.dart';

/// مصدر الصورة (كاميرا / معرض)
enum ChartImageSource { camera, gallery }

/// نتيجة اختيار صورة الشارت
sealed class ChartPick {
  const ChartPick();
}

/// صورة مختارة: [bytes] يلي رح تنبعت، و[sizeBytes] حجمها. ملف أكبر من
/// [ChartImagePicker.readLimitBytes] ما بينقرا للذاكرة ([bytes] null): المعاينة
/// بتبيّن حجمه وسبب الرفض.
final class ChartPicked extends ChartPick {
  const ChartPicked(this.path, this.bytes, {int? sizeBytes}) : sizeBytes = sizeBytes ?? bytes?.length ?? 0;

  final String path;
  final Uint8List? bytes;
  final int sizeBytes;
}

final class ChartPickCancelled extends ChartPick {
  const ChartPickCancelled();
}

/// الاختيار فشل أو الملف ما انقرا
final class ChartPickFailed extends ChartPick {
  const ChartPickFailed();
}

/// اختيار صورة الشارت بـ image_picker (موجودة بالتطبيق). الفحص (الحجم والنوع)
/// بالـ ViewModel، فبالاختبارات منبدّل هاد الـ provider بس. التطبيق ما بينسخ
/// الصورة لأي مكان: بس الملف يلي بيعطيه الـ picker.
class ChartImagePicker {
  ChartImagePicker({ImagePicker? picker}) : _picker = picker ?? ImagePicker();

  final ImagePicker _picker;

  /// فوق هيك ما منقرا الملف للذاكرة (أكبر بكتير من حد الخادم 5 MB)
  static const int readLimitBytes = 20 * 1024 * 1024;

  /// الخادم بيصغّر أطول ضلع لـ 1568 (docs/chart-analysis.md §1): ما في داعي نرفع أكبر
  static const double maxSide = 1568;

  Future<ChartPick> pick(ChartImageSource source) async {
    try {
      final picked = await _picker.pickImage(
        source: source == ChartImageSource.camera ? ImageSource.camera : ImageSource.gallery,
        maxWidth: maxSide,
        maxHeight: maxSide,
        imageQuality: 90,
      );
      if (picked == null) return const ChartPickCancelled();
      // الحجم قبل القراءة: ما منحمّل ملف ضخم بالذاكرة
      final size = await File(picked.path).length();
      if (size > readLimitBytes) return ChartPicked(picked.path, null, sizeBytes: size);
      final bytes = await picked.readAsBytes();
      if (bytes.isEmpty) return const ChartPickFailed();
      return ChartPicked(picked.path, bytes);
    } on PlatformException catch (e) {
      // FINAL-PICKER: SinglePick بيحوّلها لـ PickerAlreadyActive
      if (isPickerAlreadyActive(e)) rethrow;
      return const ChartPickFailed();
    } catch (_) {
      return const ChartPickFailed();
    }
  }
}

final chartImagePickerProvider = Provider<ChartImagePicker>((ref) => ChartImagePicker());
