import 'package:flutter/material.dart';

import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';
import '../models/recommendation_models.dart';
import '../models/recommendations_failure.dart';

// MOBILE-08: نصوص «مقترحات لك» المشتركة (سطر السجل، الأسباب، الأخطاء).

/// نسبة 0..1 → "58%" (أرقام لاتينية، معزولة بالعربي)
String recoPercent(UnitText units, double ratio) => units.percent((ratio * 100).roundToDouble());

/// "أصابت 70 من 120 · 49% على الأقل"، أو "لا يوجد سجل" (ولا مرة احتمال)
String trackRecordLine(AppLocalizations l10n, TrackRecord record) {
  final units = UnitText(l10n);
  final won = record.won;
  if (!record.hasHistory || won == null) return l10n.recoTrackNone;
  return l10n.recoTrack(
    units.number(won.toDouble(), decimals: 0),
    units.number(record.decided.toDouble(), decimals: 0),
    recoPercent(units, record.hitRateLower ?? 0),
  );
}

/// الدرجة من 100 (عدد صحيح)
int scoreOutOf100(double score) => (score * 100).round().clamp(0, 100);

final _trackReason = RegExp(r'^track record: (\d+) of (\d+) hit \((\d+)%\), 95% lower bound (\d+)%');
final _priorReason = RegExp(r'^not enough history \((\d+) of (\d+) decided\)');
final _ageReason = RegExp(r'^(\d+) bars? old: x([\d.]+)');
final _riskReason = RegExp(r'^risk profile complete: \+([\d.]+)');

/// سبب من الخادم (نص إنجليزي ثابت، `recommendation_service.score`) بلغة التطبيق.
/// نص مش معروف: بالإنجليزي كما هو، وبالعربي null (ما منخلط لغتين بالسطر).
String? scoreReasonText(AppLocalizations l10n, String reason) {
  final units = UnitText(l10n);
  String n(String digits) => units.number(double.parse(digits), decimals: 0);
  String pct(String digits) => units.percent(double.parse(digits));
  if (_trackReason.firstMatch(reason) case final m?) {
    return l10n.recoReasonTrack(n(m[1]!), n(m[2]!), pct(m[3]!), pct(m[4]!));
  }
  if (_priorReason.firstMatch(reason) case final m?) return l10n.recoReasonPrior(n(m[1]!), n(m[2]!));
  if (reason.startsWith('on the last closed bar')) return l10n.recoReasonFresh;
  if (_ageReason.firstMatch(reason) case final m?) {
    return l10n.recoReasonAge(n(m[1]!), units.iso(Formatters.trimZeros(double.parse(m[2]!).toStringAsFixed(2))));
  }
  if (_riskReason.firstMatch(reason) case final m?) return l10n.recoReasonRisk(units.iso(m[1]!));
  if (reason.startsWith('risk profile uses defaults')) return l10n.recoReasonRiskNone;
  return l10n.locale.languageCode == 'en' ? reason : null;
}

String recommendationsFailureText(AppLocalizations l10n, Object error, {required String loadError}) {
  final failure = recommendationsFailureFrom(error);
  if (failure.code case final code?) {
    if (apiErrorCodeText(l10n, code) case final known?) return known;
  }
  return switch (failure.kind) {
    RecommendationsFailureKind.offline => l10n.ssOfflineBody,
    RecommendationsFailureKind.timeout => l10n.apiErrTimeout,
    RecommendationsFailureKind.sessionEnded => l10n.ssErrSession,
    RecommendationsFailureKind.forbidden => l10n.recoErrForbidden,
    RecommendationsFailureKind.notFound => l10n.recoErrNotFound,
    RecommendationsFailureKind.invalid => l10n.recoErrInvalid,
    RecommendationsFailureKind.rateLimited => switch (failure.retryAfter) {
        final wait? when wait.inSeconds > 0 => l10n.apiErrRateLimitedIn(wait.inSeconds),
        _ => l10n.apiErrRateLimited,
      },
    RecommendationsFailureKind.unavailable => l10n.ssUnavailableBody,
    RecommendationsFailureKind.generic => loadError,
  };
}

/// فشل داخل قسم / كتلة: كرت صغير. بلا اتصال و503 هاديين (ولا مرة أحمر)،
/// والباقي أيقونة danger + "حاول مجددًا" لما في معنى.
class RecommendationsInlineFailure extends StatelessWidget {
  const RecommendationsInlineFailure({super.key, required this.error, required this.loadError, required this.onRetry});

  final Object error;
  final String loadError;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final failure = recommendationsFailureFrom(error);
    final (IconData icon, Color color) = switch (failure.kind) {
      RecommendationsFailureKind.offline => (Icons.cloud_off_outlined, c.fg3),
      RecommendationsFailureKind.unavailable => (Icons.pause_circle_outline_rounded, c.fg3),
      _ => (Icons.error_outline_rounded, c.danger),
    };
    final title = failure.kind == RecommendationsFailureKind.unavailable ? l10n.recoUnavailableTitle : null;
    return AppCard(
      child: Semantics(
        liveRegion: true,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                ExcludeSemantics(child: Icon(icon, size: AppSizes.iconMd, color: color)),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      if (title != null) Text(title, style: context.textTheme.titleSmall),
                      Text(recommendationsFailureText(l10n, failure, loadError: loadError), style: context.textTheme.bodyMedium),
                    ],
                  ),
                ),
              ],
            ),
            if (failure.canRetry) AppButton.ghost(label: l10n.tryAgain, compact: true, onPressed: onRetry),
          ],
        ),
      ),
    );
  }
}
