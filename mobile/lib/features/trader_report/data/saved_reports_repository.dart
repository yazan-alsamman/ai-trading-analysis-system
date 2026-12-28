import 'dart:convert';

import 'package:drift/drift.dart';
import 'package:flutter/foundation.dart';

import '../../../core/data/uuid.dart';
import '../models/trader_report.dart';
import 'trader_reports_database.dart';

/// سطر بقائمة "صفقاتي" (بلا الـ JSON)
@immutable
final class SavedReportSummary {
  const SavedReportSummary({
    required this.id,
    required this.createdAt,
    this.periodFrom,
    this.periodTo,
    this.finalScore,
    this.grade,
    this.traderType,
    this.withheld = false,
  });

  final String id;
  final DateTime createdAt;
  final DateTime? periodFrom;
  final DateTime? periodTo;
  final double? finalScore;
  final String? grade;
  final String? traderType;
  final bool withheld;
}

/// تقرير محفوظ كامل (الـ JSON المقصوص مقروء)
@immutable
final class SavedReport {
  const SavedReport({required this.summary, required this.report});

  final SavedReportSummary summary;
  final TraderReport report;
}

/// التقارير المحفوظة لكل حساب ([owner] = معرّف الحساب). كل قراءة وكتابة
/// مربوطة بالحساب: حساب تاني ما بيشوف ولا بيمسح تقارير غيره.
final class SavedReportsRepository {
  SavedReportsRepository(this._db, {DateTime Function()? clock, String Function()? newId})
      : _clock = clock ?? DateTime.now,
        _newId = newId ?? uuidV4;

  final TraderReportsDatabase _db;
  final DateTime Function() _clock;
  final String Function() _newId;

  /// بيحفظ نسخة مقصوصة من التقرير وبيرجّع السطر
  Future<SavedReportSummary> save(String owner, TraderReport report) async {
    final trimmed = trimReportJson(report.raw);
    final parsed = TraderReport.fromJson(trimmed) ?? report;
    final row = SavedTraderReportsCompanion.insert(
      id: _newId(),
      owner: owner,
      createdAt: _clock().toUtc().millisecondsSinceEpoch,
      periodFrom: Value(parsed.period.from?.millisecondsSinceEpoch),
      periodTo: Value(parsed.period.to?.millisecondsSinceEpoch),
      finalScore: Value(parsed.scores.finalScore?.isScored ?? false ? parsed.scores.finalScore!.value : null),
      grade: Value(parsed.scores.finalScore?.grade),
      traderType: Value(parsed.traderType?.isClassified ?? false ? parsed.traderType!.topType : null),
      withheld: Value(parsed.isWithheld),
      engineVersion: Value(parsed.engine.version ?? ''),
      json: jsonEncode(trimmed),
    );
    await _db.into(_db.savedTraderReports).insert(row);
    final saved = await (_db.select(_db.savedTraderReports)..where((r) => r.id.equals(row.id.value))).getSingle();
    return _summary(saved);
  }

  /// الأحدث أول
  Future<List<SavedReportSummary>> list(String owner) async {
    final rows = await (_db.select(_db.savedTraderReports)
          ..where((r) => r.owner.equals(owner))
          ..orderBy([(r) => OrderingTerm.desc(r.createdAt), (r) => OrderingTerm.desc(r.id)]))
        .get();
    return [for (final r in rows) _summary(r)];
  }

  /// null = مش موجود (أو لحساب تاني، أو الـ JSON ما بينقرا)
  Future<SavedReport?> get(String owner, String id) async {
    final row = await (_db.select(_db.savedTraderReports)..where((r) => r.id.equals(id) & r.owner.equals(owner))).getSingleOrNull();
    if (row == null) return null;
    final Object? decoded;
    try {
      decoded = jsonDecode(row.json);
    } on FormatException {
      return null;
    }
    final report = TraderReport.fromJson(decoded);
    return report == null ? null : SavedReport(summary: _summary(row), report: report);
  }

  /// بيمسح وبيرجّع السطر (لـ Undo)؛ null = ما كان موجود
  Future<SavedTraderReportRow?> delete(String owner, String id) async {
    final row = await (_db.select(_db.savedTraderReports)..where((r) => r.id.equals(id) & r.owner.equals(owner))).getSingleOrNull();
    if (row == null) return null;
    await (_db.delete(_db.savedTraderReports)..where((r) => r.id.equals(id) & r.owner.equals(owner))).go();
    return row;
  }

  /// Undo: نفس السطر بنفس المعرّف (بس لنفس الحساب)
  Future<void> restore(String owner, SavedTraderReportRow row) async {
    if (row.owner != owner) return;
    await _db.into(_db.savedTraderReports).insertOnConflictUpdate(row);
  }

  /// تسجيل الخروج: كل تقارير هالحساب
  Future<int> deleteAllForOwner(String owner) => (_db.delete(_db.savedTraderReports)..where((r) => r.owner.equals(owner))).go();

  static SavedReportSummary _summary(SavedTraderReportRow r) => SavedReportSummary(
        id: r.id,
        createdAt: DateTime.fromMillisecondsSinceEpoch(r.createdAt, isUtc: true),
        periodFrom: r.periodFrom == null ? null : DateTime.fromMillisecondsSinceEpoch(r.periodFrom!, isUtc: true),
        periodTo: r.periodTo == null ? null : DateTime.fromMillisecondsSinceEpoch(r.periodTo!, isUtc: true),
        finalScore: r.finalScore,
        grade: r.grade,
        traderType: r.traderType,
        withheld: r.withheld,
      );
}
