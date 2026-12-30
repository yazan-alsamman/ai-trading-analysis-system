import 'package:flutter/material.dart';

import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/theme/app_color_tokens.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../models/signal_check.dart';

// ═══════════════════════════════════════════════════════════
// نصوص وألوان فحص التوصية (نفس معاني الويب: احترافي = نجاح، مخاطرة = تحذير،
// فخ = خطر). اللون دايمًا مع عنوان الحكم، ولا مرة لحاله.
// ═══════════════════════════════════════════════════════════

/// قواعد الخادم كما بالوثيقة (للجدول الثابت "كيف نحسب الدرجة" بس، ولا حساب)
abstract final class SignalRulesDoc {
  static const int missingStop = 40;
  static const int inverted = 50;
  static const int rrTrap = 35;
  static const int wideStop = 20;
  static const int wideStopAbovePoints = 500;
  static const int staleEntry = 25;
  static const double staleEntryAboveUsd = 15;
  static const int hypeEach = 10;
  static const int hypeMax = 30;
  static const int advertisement = 45;
  static const int professionalFrom = 75;
  static const int highRiskFrom = 45;
  static const int pointsPerUsd = 100;
  static const int pipsPerUsd = 10;
}

String verdictTitle(AppLocalizations l10n, SignalVerdict verdict) => switch (verdict) {
      SignalVerdict.professionalSetup => l10n.sdVerdictPro,
      SignalVerdict.highRiskCaution => l10n.sdVerdictHighRisk,
      SignalVerdict.likelyTrap => l10n.sdVerdictTrap,
    };

Color verdictColor(AppColorTokens c, SignalVerdict verdict) => switch (verdict) {
      SignalVerdict.professionalSetup => c.up,
      SignalVerdict.highRiskCaution => c.warning,
      SignalVerdict.likelyTrap => c.danger,
    };

IconData verdictIcon(SignalVerdict verdict) => switch (verdict) {
      SignalVerdict.professionalSetup => Icons.verified_outlined,
      SignalVerdict.highRiskCaution => Icons.warning_amber_rounded,
      SignalVerdict.likelyTrap => Icons.gpp_bad_outlined,
    };

String severityLabel(AppLocalizations l10n, SignalSeverity severity) => switch (severity) {
      SignalSeverity.critical => l10n.sdSevCritical,
      SignalSeverity.high => l10n.sdSevHigh,
      SignalSeverity.warning => l10n.sdSevWarning,
      SignalSeverity.info => l10n.sdSevInfo,
    };

Color severityColor(AppColorTokens c, SignalSeverity severity) => switch (severity) {
      SignalSeverity.critical || SignalSeverity.high => c.danger,
      SignalSeverity.warning => c.warning,
      SignalSeverity.info => c.fg2,
    };

String directionLabel(AppLocalizations l10n, SignalDirection direction) => switch (direction) {
      SignalDirection.buy => l10n.sdDirBuy,
      SignalDirection.sell => l10n.sdDirSell,
      SignalDirection.unknown => l10n.sdDirUnknown,
    };

/// لغة النصوص الثنائية (`ar` / `en`)
String languageOf(BuildContext context) => Localizations.localeOf(context).languageCode == 'ar' ? 'ar' : 'en';

/// سعر ذهب: "4,120.50" (لاتيني، بلا عزل: للنص LTR بالخط الرقمي)
String sdPrice(double v) {
  final parts = v.abs().toStringAsFixed(2).split('.');
  final whole = parts.first.replaceAllMapped(RegExp(r'\B(?=(\d{3})+(?!\d))'), (_) => ',');
  return '${v < 0 ? '−' : ''}$whole.${parts.last}';
}

/// "200" (نقاط بلا كسور)
String sdPointsNumber(double v) => Formatters.grouped(v, decimals: 0);

/// "200 pts" / "200 نقطة"
String sdPoints(UnitText u, double v) => u.l10n.sdPoints(u.iso(sdPointsNumber(v)));

/// فرق الدخول عن السعر الحالي: "+0.50 USD" (خانة رقمية)
String sdDeviation(UnitText u, double v) => u.moneyCode(v, 'USD', signed: true);

/// وقت السعر بتوقيت الجهاز (اليوم = الساعة؛ غير هيك التاريخ + الساعة)، أرقام لاتينية
String sdPriceTime(BuildContext context, DateTime utc, DateTime now) => calendarUpdatedAt(context, utc, now);

/// نص الخطأ (رمز الخادم المعروف أول)
String signalFailureText(AppLocalizations l10n, SignalCheckFailure failure) {
  final code = failure.code;
  if (code != null) {
    final known = apiErrorCodeText(l10n, code);
    if (known != null) return known;
  }
  return switch (failure.kind) {
    SignalCheckFailureKind.offline => l10n.sdErrOffline,
    SignalCheckFailureKind.timeout => l10n.sdErrTimeout,
    SignalCheckFailureKind.invalidText => l10n.sdErrInvalidText,
    SignalCheckFailureKind.invalid => l10n.sdErrInvalid,
    SignalCheckFailureKind.unauthorized => l10n.sdErrSession,
    SignalCheckFailureKind.forbidden => l10n.sdErrForbidden,
    SignalCheckFailureKind.notFound => l10n.sdErrNotFound,
    SignalCheckFailureKind.conflict => l10n.sdErrConflict,
    SignalCheckFailureKind.rateLimited => failure.retryAfter == null || failure.retryAfter!.inSeconds <= 0
        ? l10n.sdErrRateLimited
        : l10n.sdErrRateLimitedIn('${failure.retryAfter!.inSeconds}'),
    SignalCheckFailureKind.busy => l10n.sdErrBusy,
    SignalCheckFailureKind.server => l10n.sdErrServer,
    SignalCheckFailureKind.generic => l10n.sdErrGeneric,
  };
}

/// أيقونة الخطأ: غير متصل = سحابة، مشغول / حد = ساعة، غير هيك = تنبيه
IconData signalFailureIcon(SignalCheckFailure failure) => switch (failure.kind) {
      SignalCheckFailureKind.offline => Icons.cloud_off_outlined,
      SignalCheckFailureKind.busy ||
      SignalCheckFailureKind.rateLimited ||
      SignalCheckFailureKind.timeout =>
        Icons.hourglass_bottom_rounded,
      _ => Icons.error_outline_rounded,
    };

/// أمثلة الويب نفسها، حول سعر الذهب الحالي (حتى فحص "الدخول القديم" يضل صحيح).
/// [livePrice] null = 4120 متل الويب.
List<({String label, String text})> signalExamples(AppLocalizations l10n, double? livePrice) {
  final p = (livePrice ?? 4120).roundToDouble();
  String f(double v) => v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toStringAsFixed(2);
  return [
    (label: l10n.sdExPro, text: l10n.sdExProText(f(p), f(p - 2), f(p + 6), f(p + 10))),
    (label: l10n.sdExSlTrap, text: l10n.sdExSlTrapText(f(p + 2), f(p + 1.85), f(p + 10))),
    (label: l10n.sdExNoStop, text: l10n.sdExNoStopText(f(p), f(p + 3), f(p + 6))),
    (label: l10n.sdExVipAd, text: l10n.sdExVipAdText),
  ];
}
