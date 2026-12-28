import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_time.dart';
import '../../volatility/models/volatility_models.dart' show Quantiles;

// ═══════════════════════════════════════════════════════════
// مدى الذهب المتوقع قبل أخبار الدولار - models (عقد `GET /ai/news/pre-release`)
// ═══════════════════════════════════════════════════════════
//
// تقدير حجم بس (أعلى سعر − أدنى سعر بالساعة بعد الخبر)، بلا اتجاه. الأرقام
// بتنعرض بس لـ `ok` و`provisional`؛ لأي حالة تانية بتنشال من وقت القراءة.

/// كرت الـ Home بيبيّن لما الخبر يكون خلال هالمدة
const Duration kPreReleaseBannerWindow = Duration(hours: 6);

/// الخادم بيضل يرجّع الخبر لدقيقة بعد موعده، ونحنا كمان
const Duration kPreReleaseGrace = Duration(minutes: 1);

/// حالة الميزة عالخادم: غير `ok` = ما منعرض شي
enum PreReleaseStatus {
  ok('ok'),
  disabled('disabled'),
  notReady('not_ready'),

  /// حالة جديدة ما منعرفها: متل المطفية
  unknown('');

  const PreReleaseStatus(this.api);

  final String api;

  static PreReleaseStatus fromApi(String value) => values.firstWhere((s) => s.api == value, orElse: () => unknown);
}

enum PreReleaseClusterStatus {
  ok('ok'),

  /// الأرقام ممكن تتغيّر لحد وقت الخبر
  provisional('provisional'),
  hiddenCoverage('hidden_coverage'),
  noLead('no_lead'),
  noBars('no_bars'),
  unknown('');

  const PreReleaseClusterStatus(this.api);

  final String api;

  bool get showsNumbers => this == ok || this == provisional;

  static PreReleaseClusterStatus fromApi(String value) =>
      values.firstWhere((s) => s.api == value, orElse: () => unknown);
}

/// أخبار بتصدر بنفس الدقيقة + المدى المتوقع بعدها
@immutable
final class PreReleaseCluster {
  const PreReleaseCluster({
    required this.scheduledAt,
    required this.events,
    required this.status,
    this.lead,
    this.range,
  });

  /// UTC، على الدقيقة
  final DateTime scheduledAt;

  /// عناوين التقويم
  final List<String> events;

  /// الخبر الرئيسي يلي التقدير مبني عليه (اسمه غير عنوان التقويم أحيانًا)
  final String? lead;
  final PreReleaseClusterStatus status;

  /// q20 / q50 / q80 بالدولار؛ null = ولا رقم مسموح ينعرض
  final Quantiles? range;

  bool get isProvisional => status == PreReleaseClusterStatus.provisional;

  /// الاسم المعروض
  String get title => lead ?? events.first;

  /// آخر لحظة منعرض فيها الخبر
  DateTime get endsAt => scheduledAt.add(kPreReleaseGrace);

  static PreReleaseCluster? fromJson(Json json) {
    final at = fromIsoUtc(json.raw['scheduled_at']);
    final status = json.string('status');
    final rawEvents = json.raw['events'];
    if (at == null || status == null || rawEvents is! List) return null;
    final events = [
      for (final e in rawEvents)
        if (e is String && e.trim().isNotEmpty) e.trim(),
    ];
    if (events.isEmpty) return null;
    final parsed = PreReleaseClusterStatus.fromApi(status);
    final lead = json.string('lead')?.trim();
    return PreReleaseCluster(
      scheduledAt: at,
      events: events,
      status: parsed,
      lead: lead == null || lead.isEmpty ? null : lead,
      range: parsed.showsNumbers ? _range(json) : null,
    );
  }

  /// الأرقام التلاتة موجودة ومرتّبة، وإلا ولا رقم
  static Quantiles? _range(Json json) {
    final low = json.number('range_usd_q20'), mid = json.number('range_usd_q50'), high = json.number('range_usd_q80');
    if (low == null || mid == null || high == null) return null;
    if (low < 0 || mid < low || high < mid || high <= 0) return null;
    return Quantiles(p20: low, p50: mid, p80: high);
  }
}

/// جواب `GET /ai/news/pre-release`
@immutable
final class PreReleaseRanges {
  const PreReleaseRanges({required this.status, required this.label, this.clusters = const []});

  final PreReleaseStatus status;

  /// وصف التقدير من الخادم (إنجليزي)، بينعرض متل ما هو بالشرح
  final String label;

  /// الأقرب أول
  final List<PreReleaseCluster> clusters;

  /// يلي إلو أرقام ولسّا ما خلص وقته، الأقرب أول
  List<PreReleaseCluster> active(DateTime now) => status != PreReleaseStatus.ok
      ? const []
      : [
          for (final c in clusters)
            if (c.range != null && now.isBefore(c.endsAt)) c,
        ];

  /// أقرب خبر للـ Home (خلال [kPreReleaseBannerWindow])
  PreReleaseCluster? near(DateTime now) {
    final first = active(now).firstOrNull;
    return first == null || first.scheduledAt.difference(now) > kPreReleaseBannerWindow ? null : first;
  }

  /// نفس الدقيقة ونفس العنوان بالتقويم
  PreReleaseCluster? matching({required DateTime? scheduledAt, required String title, required DateTime now}) {
    if (scheduledAt == null) return null;
    for (final c in active(now)) {
      if (_minute(c.scheduledAt) == _minute(scheduledAt) && c.events.contains(title.trim())) return c;
    }
    return null;
  }

  static int _minute(DateTime t) => t.millisecondsSinceEpoch ~/ Duration.millisecondsPerMinute;

  static PreReleaseRanges? fromJson(Json? json) {
    final status = json?.string('status');
    if (json == null || status == null || json.raw['clusters'] is! List) return null;
    return PreReleaseRanges(
      status: PreReleaseStatus.fromApi(status),
      label: json.string('label')?.trim() ?? '',
      clusters: mapValid(json.objects('clusters'), PreReleaseCluster.fromJson)
        ..sort((a, b) => a.scheduledAt.compareTo(b.scheduledAt)),
    );
  }
}
