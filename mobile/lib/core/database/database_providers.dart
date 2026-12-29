import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../features/trader_report/data/saved_reports_repository.dart';
import '../../features/trader_report/data/trader_reports_database.dart';
import 'app_database_holder.dart';

/// قاعدة الكاش الوحيدة بالتطبيق: بتنفتح أول ما حدا يحتاجها، وبتتسكّر مع الـ
/// ProviderScope. الاختبارات: `appDatabaseProvider.overrideWith((ref) => ...memory())`.
final appDatabaseProvider = Provider<AppDatabaseHolder>((ref) {
  final holder = AppDatabaseHolder.file();
  ref.onDispose(holder.close);
  return holder;
});

/// MOBILE-TRADER-REPORT: تقارير المتداول المحفوظة - قاعدة **منفصلة** عن الكاش
/// (`trader_reports.sqlite`؛ clearAll / clearUserRows ما بيلمسوها، وما بتنبنى من
/// جديد على نسخة مش معروفة). الاختبارات: `TraderReportsDatabase.memory()`.
final traderReportsDatabaseProvider = Provider<TraderReportsDatabase>((ref) {
  final db = TraderReportsDatabase.file();
  ref.onDispose(db.close);
  return db;
});

final savedReportsRepositoryProvider =
    Provider<SavedReportsRepository>((ref) => SavedReportsRepository(ref.watch(traderReportsDatabaseProvider)));
