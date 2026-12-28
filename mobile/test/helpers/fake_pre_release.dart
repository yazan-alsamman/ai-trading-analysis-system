import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_time.dart';
import 'package:trading_app/features/pre_release/data/pre_release_repository.dart';
import 'package:trading_app/features/pre_release/models/pre_release_models.dart';

const String kPreReleaseServerLabel =
    'Size estimate of the 60-minute range after the release; no direction (baseline B2).';

/// MOBILE-PRE-RELEASE: خبر بشكل `PreReleaseCluster` (للاختبارات بس). الأرقام
/// بتنبعت مع أي حالة حتى نتأكد إنها ما بتنعرض لما لازم تتخبّى.
Map<String, Object?> preReleaseClusterJson({
  DateTime? at,
  String status = 'provisional',
  List<Object?> events = const ['Core CPI m/m', 'CPI m/m'],
  String? lead = 'Core CPI m/m',
  double? q20 = 8.42,
  double? q50 = 13.1,
  double? q80 = 21.4,
}) =>
    {
      // kTestNow = 14:05 UTC
      'scheduled_at': toIsoUtc(at ?? DateTime.utc(2026, 10, 21, 16, 30)),
      'events': events,
      'lead': lead,
      'status': status,
      'range_usd_q20': q20,
      'range_usd_q50': q50,
      'range_usd_q80': q80,
      'coverage_2026': 0.58,
      'reference_price': 4012.5,
    };

Map<String, Object?> preReleaseJson({String status = 'ok', List<Map<String, Object?>>? clusters}) => {
      'status': status,
      'version': status == 'disabled' ? null : 'news-b2-1.0.0',
      'label': kPreReleaseServerLabel,
      'clusters': clusters ?? [preReleaseClusterJson()],
    };

/// خادم بالذاكرة: الافتراضي `disabled` (متل الخادم اليوم). [error] = بيرمي بدل
/// الجواب. [calls] = عدد الطلبات.
class FakePreReleaseRepository implements PreReleaseRepository {
  FakePreReleaseRepository([Map<String, Object?>? json]) : json = json ?? preReleaseJson(status: 'disabled', clusters: []);

  Map<String, Object?> json;
  Object? error;
  int calls = 0;

  @override
  Future<PreReleaseRanges> ranges() async {
    calls++;
    if (error case final e?) throw e;
    return PreReleaseRanges.fromJson(Json(json))!;
  }
}
