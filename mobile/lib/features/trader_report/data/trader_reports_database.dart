import 'dart:io';

import 'package:drift/drift.dart';
import 'package:drift/native.dart';
import 'package:path_provider/path_provider.dart';

part 'trader_reports_database.g.dart';

// ═══════════════════════════════════════════════════════════
// TraderReportsDatabase - تقارير المتداول المحفوظة عالجهاز
// ═══════════════════════════════════════════════════════════
//
// قاعدة **منفصلة** عن كاش التطبيق (`app_cache.sqlite`): الكاش بينبنى من جديد
// على نسخة مش معروفة وبينمسح بـ clearAll / clearUserRows، أما هون بيانات
// المستخدم نفسه، فالترحيلات حقيقية ولا مرة منمسح الجداول. الملف
// `trader_reports.sqlite` بمجلد دعم التطبيق. الملف الأصلي (HTML / XLSX) ما بينحفظ
// أبدًا: بس نسخة مقصوصة من JSON التقرير (trimReportJson).
//
// بعد أي تغيير بالجدول: `dart run build_runner build --delete-conflicting-outputs`.

/// تقرير محفوظ واحد. الأوقات ms UTC.
@DataClassName('SavedTraderReportRow')
class SavedTraderReports extends Table {
  /// UUID v4
  TextColumn get id => text()();

  /// معرّف الحساب الداخل (تقارير حساب ما بتبيّن لحساب تاني)
  TextColumn get owner => text()();

  IntColumn get createdAt => integer()();

  /// أول وآخر صفقة بالتقرير (ms UTC، تاريخ بس)
  IntColumn get periodFrom => integer().nullable()();

  IntColumn get periodTo => integer().nullable()();

  RealColumn get finalScore => real().nullable()();

  TextColumn get grade => text().nullable()();

  /// نمط المتداول كما بعته المحرّك (`top_type`؛ الترجمة بالواجهة)
  TextColumn get traderType => text().nullable()();

  BoolColumn get withheld => boolean().withDefault(const Constant(false))();

  TextColumn get engineVersion => text().withDefault(const Constant(''))();

  /// JSON التقرير المقصوص
  TextColumn get json => text()();

  @override
  Set<Column> get primaryKey => {id};
}

@DriftDatabase(tables: [SavedTraderReports])
class TraderReportsDatabase extends _$TraderReportsDatabase {
  TraderReportsDatabase(super.executor);

  /// ملف حقيقي بمجلد دعم التطبيق (SQLite بالخلفية، بينفتح أول ما ينطلب)
  factory TraderReportsDatabase.file({String fileName = kTraderReportsFile}) => TraderReportsDatabase(
        LazyDatabase(() async {
          final dir = await getApplicationSupportDirectory();
          return NativeDatabase.createInBackground(File('${dir.path}${Platform.pathSeparator}$fileName'));
        }),
      );

  /// بالذاكرة (الاختبارات)
  factory TraderReportsDatabase.memory() => TraderReportsDatabase(NativeDatabase.memory());

  /// 1 = MOBILE-TRADER-REPORT (أول نسخة)
  @override
  int get schemaVersion => 1;

  @override
  MigrationStrategy get migration => MigrationStrategy(
        onCreate: (m) => m.createAll(),
        onUpgrade: (m, from, to) async {
          // ترحيل خطوة خطوة لقدّام (لما يصير في نسخة 2: `if (from < 2) { ... }`).
          // ولا مرة منمسح جدول: هاي بيانات المستخدم، مش كاش. نسخة أحدث من يلي
          // منعرفها (رجوع لتطبيق أقدم) = منتركها متل ما هي.
        },
        beforeOpen: (details) async {
          await customStatement('PRAGMA foreign_keys = ON');
        },
      );
}

const String kTraderReportsFile = 'trader_reports.sqlite';
