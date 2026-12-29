import 'package:flutter/material.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../../coach/widgets/coach_format.dart' show CoachPill;
import '../models/volatility_failure.dart';
import '../models/volatility_models.dart';

// ═══════════════════════════════════════════════════════════
// أجزاء مشتركة بين كرت الـ Home وشاشة التفاصيل
// ═══════════════════════════════════════════════════════════

/// مبلغ المدى بالدولار ("37 USD" / "37 دولار"): بلا كسور من 10 وطالع
String volAmount(UnitText unit, double usd) => unit.money(usd, 'USD', decimals: usd >= 10 ? 0 : 1);

/// تسمية المستوى بلغة التطبيق متل ما بعتها الخادم (ولا مرة منترجم `level`)
String? volLevelText(BuildContext context, LocalizedLabel? label) =>
    label?.of(Localizations.localeOf(context).languageCode);

/// الرقم لحاله بنفس صياغة [volAmount] ("37"، معزول بالعربي)
String volNumber(UnitText unit, double usd) => unit.number(usd, decimals: usd >= 10 ? 0 : 1);

/// جملة فيها رقم: النص كامل (من قالب الترجمة الوحيد) + الرقم جوّاه، حتى نرسم
/// "≈ الرقم" بخط الأرقام والكلمات ("دولار اليوم") بخط النص العادي
typedef VolPhrase = ({String text, String number});

/// "≈ 37 دولار اليوم" (الوسيط بالدولار، وإلا بالنسبة)؛ null = ولا رقم
VolPhrase? volHeadlineParts(BuildContext context, VolatilityDay day) {
  final l10n = AppLocalizations.of(context)!;
  final unit = UnitText(l10n);
  if (day.medianUsd case final usd?) return (text: l10n.volHomeAbout(volAmount(unit, usd)), number: volNumber(unit, usd));
  if (day.medianPct case final pct?) return (text: l10n.volHomeAbout(unit.percent(pct)), number: unit.percent(pct));
  return null;
}

/// نفس [volHeadlineParts] كنص (للقارئ الصوتي)
String? volHeadline(BuildContext context, VolatilityDay day) => volHeadlineParts(context, day)?.text;

/// "≈ 37 دولار" (المبلغ لحاله)
VolPhrase volApproxAmount(UnitText unit, double usd) => (text: '≈ ${volAmount(unit, usd)}', number: volNumber(unit, usd));

/// المبلغ بلا "≈" ("37 دولار")
VolPhrase volAmountParts(UnitText unit, double usd) => (text: volAmount(unit, usd), number: volNumber(unit, usd));

/// قبل الرقم / الرقم (مع "≈" إذا قبله مباشرة) / بعده. الرقم مش موجود = كلّه نص.
({String before, String number, String after}) splitVolPhrase(VolPhrase phrase) {
  final i = phrase.number.isEmpty ? -1 : phrase.text.indexOf(phrase.number);
  if (i < 0) return (before: phrase.text, number: '', after: '');
  var start = i;
  final approx = phrase.text.lastIndexOf('≈', i);
  if (approx >= 0 && phrase.text.substring(approx + 1, i).trim().isEmpty) start = approx;
  final end = i + phrase.number.length;
  return (before: phrase.text.substring(0, start), number: phrase.text.substring(start, end), after: phrase.text.substring(end));
}

/// "≈ 37" بخط الأرقام و"دولار اليوم" بخط النص العادي، بفقرة وحدة (نفس السطر
/// الأساسي وترتيب RTL الصحيح)
class VolPhraseText extends StatelessWidget {
  const VolPhraseText(this.phrase, {super.key, required this.numberStyle, required this.textStyle, this.textAlign});

  final VolPhrase phrase;
  final TextStyle numberStyle;
  final TextStyle textStyle;
  final TextAlign? textAlign;

  @override
  Widget build(BuildContext context) {
    final parts = splitVolPhrase(phrase);
    return Text.rich(
      TextSpan(
        style: textStyle,
        children: [
          if (parts.before.isNotEmpty) TextSpan(text: parts.before),
          if (parts.number.isNotEmpty) TextSpan(text: parts.number, style: numberStyle),
          if (parts.after.isNotEmpty) TextSpan(text: parts.after),
        ],
      ),
      textAlign: textAlign,
    );
  }
}

/// "غالبًا بين 24 و57 دولار" (p20 – p80 بالدولار)؛ null = ما في حدّين
String? volBandText(BuildContext context, Quantiles? usd) {
  if (usd == null || !usd.hasBand) return null;
  final l10n = AppLocalizations.of(context)!;
  final unit = UnitText(l10n);
  return l10n.volBandLine(low: volAmount(unit, usd.p20!), high: volAmount(unit, usd.p80!));
}

/// سطر الانتظار حسب السبب (الوقت محسوب من 02:00 نيويورك بتوقيت الهاتف)
String volPendingText(BuildContext context, VolatilityPending pending) {
  final l10n = AppLocalizations.of(context)!;
  final at = pending.expectedAt;
  return switch (pending.reason) {
    PendingReason.beforeWindow when at != null => l10n.volPendingBeforeWindow(calendarClock(context, at)),
    PendingReason.weekend when at != null => l10n.volPendingWeekend(
        day: l10n.weekdayName(at.toLocal().weekday),
        time: calendarClock(context, at),
      ),
    _ => l10n.volPendingNotReceived,
  };
}

/// "يوم التداول: من 09:00 إلى 23:45 بتوقيتك"؛ لما النهاية بيوم تاني بتوقيت
/// الهاتف: "من 10:00 ص حتى 12:45 ص بعد منتصف الليل" / "until 12:45 AM (next day)".
/// [toLocal] للاختبارات (منطقة زمنية ثابتة).
String volWindowText(BuildContext context, DateTime day, {DateTime Function(DateTime utc)? toLocal}) {
  final l10n = AppLocalizations.of(context)!;
  final local = toLocal ?? (DateTime utc) => utc.toLocal();
  final opens = local(volatilityWindowOpens(day)), closes = local(volatilityWindowCloses(day));
  String clock(DateTime wall) => keepClockTogether(westernDigits(MaterialLocalizations.of(context).formatTimeOfDay(
        TimeOfDay.fromDateTime(wall),
        alwaysUse24HourFormat: MediaQuery.alwaysUse24HourFormatOf(context),
      )));
  if (!volWindowCrossesMidnight(opens, closes)) {
    return l10n.volWindowLine(start: clock(opens), end: clock(closes));
  }
  // بالعربي "بعد منتصف الليل" بتغني عن "ص": "حتى 12:45 بعد منتصف الليل"
  // (الإنجليزي بيضل "until 12:45 AM (next day)")
  final end = Localizations.localeOf(context).languageCode == 'ar' ? withoutDayPeriod(clock(closes)) : clock(closes);
  return l10n.volWindowNextDay(start: clock(opens), end: end);
}

/// ساعة عربية بلا "ص" / "م" ("12:45 ص" → "12:45")
String withoutDayPeriod(String clock) => clock.replaceAll(RegExp('[\u0635\u0645]'), '').trim();

/// النهاية بيوم محلي بعد يوم البداية؟
bool volWindowCrossesMidnight(DateTime opens, DateTime closes) =>
    DateTime(closes.year, closes.month, closes.day).isAfter(DateTime(opens.year, opens.month, opens.day));

/// يوم التداول كتاريخ محلي (نفس السنة / الشهر / اليوم) للعرض
DateTime volDisplayDay(DateTime day) => DateTime(day.year, day.month, day.day);

/// شارة المستوى (بنفسجي = ناتج نموذج، نفس شكل باقي الشارات)
class VolLevelChip extends StatelessWidget {
  const VolLevelChip(this.label, {super.key});

  final LocalizedLabel label;

  @override
  Widget build(BuildContext context) {
    final text = volLevelText(context, label)!;
    return Semantics(
      label: AppLocalizations.of(context)!.volLevelSpoken(text),
      excludeSemantics: true,
      child: CoachPill(text: text, color: context.colors.forecast),
    );
  }
}

/// شريط p20 – p80 مع علامة p50 (المحور دايمًا من اليسار متل باقي الرسوم).
/// السلّم من 0 لـ p80 + ربعه. للزينة بس: النص جنبه بيقول الأرقام.
class MoveBandBar extends StatelessWidget {
  const MoveBandBar({super.key, required this.range});

  final Quantiles range;

  /// سماكة الشريط وطول العلامة
  static const double track = AppSpacing.xs;
  static const double marker = AppSpacing.md;

  @override
  Widget build(BuildContext context) {
    if (!range.hasBand || range.p80! <= 0) return const SizedBox.shrink();
    final c = context.colors;
    final max = range.p80! * 1.25;
    return ExcludeSemantics(
      child: Directionality(
        textDirection: TextDirection.ltr,
        child: SizedBox(
          height: marker,
          child: LayoutBuilder(
            builder: (context, constraints) {
              final w = constraints.maxWidth;
              double x(double v) => (v / max).clamp(0.0, 1.0) * w;
              final mid = range.p50;
              return Stack(
                alignment: Alignment.centerLeft,
                children: [
                  Container(
                    height: track,
                    decoration: BoxDecoration(color: c.inset, borderRadius: AppRadii.pillAll),
                  ),
                  Positioned(
                    left: x(range.p20!),
                    width: (x(range.p80!) - x(range.p20!)).clamp(track, w),
                    child: Container(
                      height: track,
                      decoration: BoxDecoration(color: c.forecastSoft, borderRadius: AppRadii.pillAll, border: Border.all(color: c.forecast)),
                    ),
                  ),
                  if (mid != null)
                    Positioned(
                      left: (x(mid) - AppSpacing.xxs / 2).clamp(0.0, w - AppSpacing.xxs),
                      width: AppSpacing.xxs,
                      top: 0,
                      bottom: 0,
                      child: DecoratedBox(decoration: BoxDecoration(color: c.forecast, borderRadius: AppRadii.pillAll)),
                    ),
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}

/// نص منطوق لشريط المدى ("غالبًا بين … و…، والمعتاد …")
String? volBandSpoken(BuildContext context, Quantiles? usd) {
  if (usd == null || !usd.hasBand) return null;
  final l10n = AppLocalizations.of(context)!;
  final unit = UnitText(l10n);
  final mid = usd.p50;
  return stripBidiIsolates(l10n.volBandSpoken(
    low: volAmount(unit, usd.p20!),
    high: volAmount(unit, usd.p80!),
    mid: mid == null ? l10n.volNoValue : volAmount(unit, mid),
  ));
}

/// النص المعروض لخطأ (رمز الخادم المعروف أولًا)
String volFailureText(AppLocalizations l10n, VolatilityFailure failure) {
  if (failure.code case final code?) {
    if (apiErrorCodeText(l10n, code) case final known?) return known;
  }
  return switch (failure.kind) {
    VolatilityFailureKind.offline => l10n.volOfflineNoCache,
    VolatilityFailureKind.timeout => l10n.apiErrTimeout,
    VolatilityFailureKind.sessionEnded => l10n.volErrSession,
    VolatilityFailureKind.forbidden => l10n.volErrForbidden,
    VolatilityFailureKind.notFound => l10n.volNotFoundBody,
    VolatilityFailureKind.conflict => l10n.volErrConflict,
    VolatilityFailureKind.invalid => l10n.volErrInvalid,
    VolatilityFailureKind.rateLimited => switch (failure.retryAfter) {
        final wait? when wait.inSeconds > 0 => l10n.apiErrRateLimitedIn(wait.inSeconds),
        _ => l10n.apiErrRateLimited,
      },
    VolatilityFailureKind.unavailable => l10n.volUnavailableBody,
    VolatilityFailureKind.generic => l10n.volLoadError,
  };
}

/// سطر الخطأ القصير بكرت الـ Home (التفاصيل بالشاشة)
String volHomeFailureText(AppLocalizations l10n, Object error) => switch (volatilityFailureFrom(error).kind) {
      VolatilityFailureKind.offline => l10n.volHomeOffline,
      VolatilityFailureKind.unavailable => l10n.volHomeUnavailable,
      _ => l10n.volHomeError,
    };

/// حالة الخطأ بالشاشة: offline و503 و404 هادية (ولا مرة أحمر)، الباقي
/// ErrorState مع "حاول مجددًا" لما في معنى
class VolatilityFailureView extends StatelessWidget {
  const VolatilityFailureView({super.key, required this.error, required this.onRetry});

  final Object error;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final failure = volatilityFailureFrom(error);
    final text = volFailureText(l10n, failure);
    return switch (failure.kind) {
      VolatilityFailureKind.offline => EmptyState(
          illustrated: true,
          icon: Icons.cloud_off_outlined,
          title: l10n.offlineBannerTitle,
          message: text,
        ),
      VolatilityFailureKind.unavailable => EmptyState(
          icon: Icons.speed_outlined,
          title: l10n.volUnavailableTitle,
          message: text,
          actionLabel: l10n.tryAgain,
          onAction: onRetry,
        ),
      VolatilityFailureKind.notFound => EmptyState(
          icon: Icons.speed_outlined,
          title: l10n.volNotFoundTitle,
          message: text,
        ),
      _ => ErrorState(message: text, onRetry: failure.canRetry ? onRetry : null),
    };
  }
}

/// الخط كبير (فوق حد مربعات الأرقام): التسميات تحت الشريط بتصير سطور
bool volLargeText(BuildContext context) => MediaQuery.textScalerOf(context).scale(1) > StatTiles.largeTextScale;

/// تسميات الشريط: الأدنى / المعتاد / الأعلى مع قيمها. بالحجم العادي تحت أطراف
/// الشريط (من اليسار متل الشريط)؛ بالخط الكبير سطر لكل قيمة.
class MoveBandLegend extends StatelessWidget {
  const MoveBandLegend({super.key, required this.range});

  final Quantiles range;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final c = context.colors;
    VolPhrase value(double? v) => v == null ? (text: l10n.volNoValue, number: '') : volAmountParts(unit, v);
    final items = [
      (l10n.volLower, value(range.p20)),
      (l10n.volTypical, value(range.p50)),
      (l10n.volUpper, value(range.p80)),
    ];
    final label = context.textTheme.labelSmall!.copyWith(color: c.fg2);
    final number = context.type.num;
    final word = context.textTheme.bodyMedium!;
    final dir = Directionality.of(context);

    final Widget body;
    if (volLargeText(context)) {
      body = Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final (name, v) in items)
            Padding(
              padding: const EdgeInsets.only(top: AppSpacing.xxs),
              child: Wrap(
                spacing: AppSpacing.xs,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [Text(name, style: label), VolPhraseText(v, numberStyle: number, textStyle: word)],
              ),
            ),
        ],
      );
    } else {
      // نفس اتجاه الشريط (الأدنى يسار)، والنص جوّا كل خانة بلغة التطبيق
      Widget cell(int i, CrossAxisAlignment align, TextAlign text) => Expanded(
            child: Column(
              crossAxisAlignment: align,
              children: [
                Text(items[i].$1, style: label, textAlign: text, textDirection: dir),
                Directionality(
                  textDirection: dir,
                  child: VolPhraseText(items[i].$2, numberStyle: number, textStyle: word, textAlign: text),
                ),
              ],
            ),
          );
      body = Directionality(
        textDirection: TextDirection.ltr,
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            cell(0, CrossAxisAlignment.start, TextAlign.left),
            cell(1, CrossAxisAlignment.center, TextAlign.center),
            cell(2, CrossAxisAlignment.end, TextAlign.right),
          ],
        ),
      );
    }
    return Semantics(
      container: true,
      label: stripBidiIsolates([for (final (name, v) in items) '$name: ${v.text}'].join(', ')),
      excludeSemantics: true,
      child: body,
    );
  }
}

/// "كيف أقرأ هذا؟": كل الشرح بـ sheet (الشاشة أرقام بس). نفس شكل sheets التطبيق.
Future<void> showVolatilityHelpSheet(BuildContext context) => showModalBottomSheet<void>(
      context: context,
      useRootNavigator: true,
      useSafeArea: true,
      isScrollControlled: true,
      showDragHandle: true,
      sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (_) => const VolatilityHelpSheet(),
    );

class VolatilityHelpSheet extends StatelessWidget {
  const VolatilityHelpSheet({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    Widget line(IconData icon, String text) => Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.sm),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ExcludeSemantics(child: Icon(icon, size: AppSizes.iconMd, color: c.fg2)),
              const SizedBox(width: AppSpacing.sm),
              Expanded(child: Text(text, style: context.textTheme.bodyMedium)),
            ],
          ),
        );
    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              Expanded(child: Semantics(header: true, child: Text(l10n.volHowToRead, style: context.textTheme.titleMedium))),
              IconButton(
                tooltip: MaterialLocalizations.of(context).closeButtonTooltip,
                onPressed: () => Navigator.of(context).pop(),
                style: IconButton.styleFrom(minimumSize: const Size.square(AppSizes.minTap)),
                icon: const Icon(Icons.close_rounded),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.xs),
          line(Icons.straighten_rounded, l10n.volRangeNote),
          line(Icons.align_horizontal_center_rounded, l10n.volTypicalExplain),
          line(Icons.width_normal_outlined, l10n.volBandExplain),
          line(Icons.speed_outlined, l10n.volLevelExplain),
          line(Icons.lock_clock_outlined, l10n.volFixedExplain),
          line(Icons.auto_awesome_outlined, l10n.volHowMade),
        ],
      ),
    );
  }
}
