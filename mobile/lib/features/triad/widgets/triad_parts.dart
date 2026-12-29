import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../../coach/widgets/coach_format.dart' show CoachPill;
import '../../markets/models/instrument_catalog.dart';
import '../../signals/widgets/ai_setup_widgets.dart' show aiSignedR, aiSignedRLabel, aiRawLabel;
import '../models/triad_failure.dart';
import '../models/triad_models.dart';
import '../view_models/triad_view_models.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-TRIAD: قطع مشتركة (قسم Signals، القوائم، التفاصيل). القاعدة: الاتجاه
// والحالة دايمًا أيقونة / كلمة (مش اللون لحالو)، R مع إشارة، الأرقام بخط
// الأرقام والكلمات بخط النص، وكل شي "حساب تجريبي"، ولا مرة أموال حقيقية.
// ═══════════════════════════════════════════════════════════

/// دقة أسعار الذهب (TRIAD ذهب بس: XAUUSD)
int get triadPrecision => catalogInstrument(kGoldSymbol)?.precision ?? 2;

/// "2,650.50" (فواصل الآلاف، وخانات الدقة كاملة: الأسعار ما بتنقص أصفار)
String triadPrice(double value) {
  final parts = value.toStringAsFixed(triadPrecision).split('.');
  final whole = Formatters.grouped(double.parse(parts.first));
  return parts.length > 1 ? '$whole.${parts.last}' : whole;
}

/// الاتجاه بكلمات التطبيق (صعود / هبوط)، مش "اشترِ / بيع"
SignalDirection triadDirection(TriadSide side) => side == TriadSide.buy ? SignalDirection.long : SignalDirection.short;

String triadStateText(AppLocalizations l10n, TriadSetup s) {
  if (s.expired && s.state == TriadState.signalled) return l10n.triadStateExpired;
  return switch (s.state) {
    TriadState.signalled => l10n.triadStateSignalled,
    TriadState.open => l10n.triadStateOpen,
    TriadState.closed => l10n.triadStateClosed,
    TriadState.skipped => l10n.triadStateSkipped,
    TriadState.unknown => aiRawLabel(s.rawState),
  };
}

String? triadExitText(AppLocalizations l10n, TriadResult? result) => switch (result?.exitReason) {
      null => null,
      TriadExitReason.stop => l10n.triadExitStop,
      TriadExitReason.target => l10n.triadExitTarget,
      TriadExitReason.time => l10n.triadExitTime,
      TriadExitReason.ea => l10n.triadExitEa,
      TriadExitReason.manual => l10n.triadExitManual,
      TriadExitReason.stopOut => l10n.triadExitStopOut,
      TriadExitReason.unknown => aiRawLabel(result!.rawExitReason),
    };

String triadSourceText(AppLocalizations l10n, TriadList source) => switch (source) {
      TriadList.demoAccount => l10n.triadSourceDemo,
      TriadList.paper => l10n.triadSourcePaper,
      TriadList.all || TriadList.open => l10n.triadSourceAll,
    };

String triadSourceHelp(AppLocalizations l10n, TriadList source) => switch (source) {
      TriadList.demoAccount => l10n.triadSourceDemoHelp,
      TriadList.paper => l10n.triadSourcePaperHelp,
      TriadList.all || TriadList.open => l10n.triadSourceAllHelp,
    };

String triadResultSourceText(AppLocalizations l10n, TriadResultSource source) =>
    source == TriadResultSource.demoAccount ? l10n.triadSourceDemo : l10n.triadSourcePaper;

/// "تُغلق بالوقت خلال 2 س 15 د" / "انتهى وقت الإشارة"
String triadTimeLeftText(AppLocalizations l10n, DateTime exitUtc, DateTime now) {
  final left = exitUtc.difference(now);
  if (left.isNegative || left == Duration.zero) return l10n.triadTimeStopPassed;
  if (left.inMinutes < 1) return l10n.triadTimeLeft(l10n.triadUnderMinute);
  final days = left.inDays, hours = left.inHours % 24, minutes = left.inMinutes % 60;
  final parts = [
    if (days > 0) l10n.aiDurDays(days),
    if (hours > 0) l10n.aiDurHours(hours),
    if (minutes > 0 && days == 0) l10n.aiDurMinutes(minutes),
  ];
  return l10n.triadTimeLeft(parts.join(' '));
}

/// وقت محلي بأرقام لاتينية: الساعة لنفس اليوم، وإلا التاريخ + الساعة
String triadTime(BuildContext context, DateTime utc, DateTime now) => calendarUpdatedAt(context, utc, now);

/// مسافة ما بتنكسر: الرقم ووحدته ("−14.48 R" / "+34.08 USD") بسطر واحد دايمًا
const String kNbsp = '\u00A0';

String triadKeepTogether(String text) => text.replaceAll(' ', kNbsp);

/// رقم (مع إشارة / فواصل / ساعة) جوّا نص مختلط
final RegExp _numToken = RegExp(r'[+\-−]?\d[\d,.:]*');

/// نص مختلط (تاريخ "22 ديسمبر 4:36 ص"، "0.1 لوت"، "الإشارة: 12:20"): بيمشي
/// باتجاه السطر (RTL بالعربي، ولا مرة LTR مفروض)، الأرقام بخط الأرقام والكلمات
/// بخط النص. [style] = نمط الكلمات؛ الأرقام بنفس الحجم واللون من `context.type.num`.
class TriadMixedText extends StatelessWidget {
  const TriadMixedText(this.text, {super.key, required this.style});

  final String text;
  final TextStyle style;

  @override
  Widget build(BuildContext context) {
    final numStyle = context.type.num.copyWith(fontSize: style.fontSize, height: style.height, color: style.color);
    final spans = <TextSpan>[];
    var last = 0;
    for (final m in _numToken.allMatches(text)) {
      if (m.start > last) spans.add(TextSpan(text: text.substring(last, m.start)));
      spans.add(TextSpan(text: m[0], style: numStyle));
      last = m.end;
    }
    if (last < text.length) spans.add(TextSpan(text: text.substring(last)));
    return Text.rich(TextSpan(style: style, children: spans), semanticsLabel: stripBidiIsolates(text));
  }
}

// ── الحالة ───────────────────────────────────────────────────

/// سطر الحالة ("يعمل الآن · المفتوحة: 2" / "لم يصل تحديث منذ …") + لونه وأيقونته
({String text, IconData icon, Color color}) triadStatusLine(BuildContext context, TriadStatus status, DateTime now) {
  final l10n = AppLocalizations.of(context)!;
  final c = context.colors;
  final unit = UnitText(l10n);
  return switch (status.health) {
    TriadHealth.live => (
        text: UnitText.join([l10n.triadLive, if (status.openSetups > 0) l10n.triadOpenCount(unit.iso('${status.openSetups}'))]),
        icon: Icons.sensors_rounded,
        color: c.info,
      ),
    TriadHealth.stale => (
        text: l10n.triadStaleSince(triadTime(context, status.staleSince!, now)),
        icon: Icons.schedule_rounded,
        color: c.warning,
      ),
    TriadHealth.waiting => (text: l10n.triadWaiting, icon: Icons.hourglass_empty_rounded, color: c.fg2),
    TriadHealth.off => (text: l10n.triadOff, icon: Icons.pause_circle_outline_rounded, color: c.fg2),
  };
}

/// سطر الحالة الصغير تحت عنوان الشاشات (من `/triad/status`). خطأ = سطر هادي.
class TriadStatusText extends ConsumerWidget {
  const TriadStatusText({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final status = ref.watch(triadStatusProvider);
    final now = ref.watch(triadClockProvider)();
    final value = status.valueOrNull;
    if (value == null && !status.hasError) {
      return const LoadingRegion(child: Skeleton(height: AppSpacing.md, width: AppSpacing.huge * 3, radius: AppRadii.pillAll));
    }
    final line = value != null
        ? triadStatusLine(context, value, now)
        : (text: l10n.triadStatusUnknown, icon: Icons.info_outline_rounded, color: c.fg2);
    return MergeSemantics(
      child: Semantics(
        liveRegion: true,
        child: Row(
          children: [
            ExcludeSemantics(child: Icon(line.icon, size: AppSizes.iconSm, color: line.color)),
            const SizedBox(width: AppSpacing.xxs),
            Flexible(
              child: TriadMixedText(line.text, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
            ),
          ],
        ),
      ),
    );
  }
}

// ── شارات ────────────────────────────────────────────────────

/// اسم النموذج (LEVELS / TREND / SWARM): بنفسجي = ناتج نموذج
class TriadBrainChip extends StatelessWidget {
  const TriadBrainChip(this.brain, {super.key});

  final String brain;

  @override
  Widget build(BuildContext context) => Semantics(
        label: AppLocalizations.of(context)!.triadBrainSpoken(brain),
        excludeSemantics: true,
        child: CoachPill(text: brain, color: context.colors.forecast),
      );
}

class TriadStatePill extends StatelessWidget {
  const TriadStatePill(this.setup, {super.key});

  final TriadSetup setup;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final color = switch (setup.state) {
      TriadState.open => c.info,
      TriadState.signalled when !setup.expired => c.accent,
      _ => c.fg2,
    };
    return CoachPill(text: triadStateText(AppLocalizations.of(context)!, setup), color: color);
  }
}

class TriadSourcePill extends StatelessWidget {
  const TriadSourcePill(this.source, {super.key});

  final TriadResultSource source;

  @override
  Widget build(BuildContext context) =>
      CoachPill(text: triadResultSourceText(AppLocalizations.of(context)!, source), color: context.colors.demo);
}

/// R مع إشارة (+ / −) بخط الأرقام ولون الإشارة؛ null = "R غير معروف" بخط النص
class TriadRText extends StatelessWidget {
  const TriadRText(this.r, {super.key, this.large = false});

  final double? r;
  final bool large;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final value = r;
    if (value == null) {
      return Text(AppLocalizations.of(context)!.triadRUnknown, style: context.textTheme.bodySmall!.copyWith(color: c.fg2));
    }
    final color = value > 0 ? c.up : (value < 0 ? c.down : c.fg2);
    return Semantics(
      label: aiSignedRLabel(AppLocalizations.of(context)!, value),
      excludeSemantics: true,
      child: Text(
        triadKeepTogether(aiSignedR(value)),
        textDirection: TextDirection.ltr,
        style: (large ? context.type.numLarge : context.type.num).copyWith(color: color),
      ),
    );
  }
}

/// رأس الكرت: النموذج + الاتجاه، وبالطرف التاني [trailing]
class _CardHead extends StatelessWidget {
  const _CardHead({required this.setup, required this.trailing});

  final TriadSetup setup;
  final List<Widget> trailing;

  @override
  Widget build(BuildContext context) => Wrap(
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: AppSpacing.sm,
        runSpacing: AppSpacing.xxs,
        children: [
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xxs,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              TriadBrainChip(setup.brain),
              if (setup.side case final side?) DirectionBadge(triadDirection(side)),
            ],
          ),
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xxs,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: trailing,
          ),
        ],
      );
}

/// مستوى واحد: التسمية بخط النص، والسعر بخط الأرقام ("—" بلا قيمة)
class TriadLevel extends StatelessWidget {
  const TriadLevel({super.key, required this.label, required this.value});

  final String label;
  final double? value;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final v = value;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(label, style: context.textTheme.labelSmall!.copyWith(color: c.fg2)),
        Text(
          v == null ? AppLocalizations.of(context)!.triadNoValue : triadPrice(v),
          textDirection: TextDirection.ltr,
          style: context.type.num,
        ),
      ],
    );
  }
}

/// المستويات الثلاثة: الدخول (أو سعر الإشارة قبل التنفيذ)، الوقف، الهدف
List<(String, double?)> triadLevels(AppLocalizations l10n, TriadSetup s) => [
      (s.hasFill ? l10n.triadEntry : l10n.triadSignalPrice, s.entry),
      (l10n.triadStop, s.stop),
      (l10n.triadTarget, s.target),
    ];

String triadLevelsSpoken(AppLocalizations l10n, TriadSetup s) => [
      for (final (label, v) in triadLevels(l10n, s)) '$label: ${v == null ? l10n.triadNoValue : triadPrice(v)}',
    ].join(', ');

class TriadLevelsRow extends StatelessWidget {
  const TriadLevelsRow({super.key, required this.setup});

  final TriadSetup setup;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return Wrap(
      spacing: AppSpacing.lg,
      runSpacing: AppSpacing.xs,
      children: [for (final (label, v) in triadLevels(l10n, setup)) TriadLevel(label: label, value: v)],
    );
  }
}

// ── الكروت ───────────────────────────────────────────────────

/// صفقة مفتوحة / إشارة: النموذج، الاتجاه، الحالة، المستويات، الوقت الباقي
class TriadOpenCard extends ConsumerWidget {
  const TriadOpenCard({super.key, required this.setup});

  final TriadSetup setup;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final now = ref.watch(triadClockProvider)();
    final exit = setup.exitUtc;
    final timeLeft = exit == null ? null : triadTimeLeftText(l10n, exit, now);
    final signalAt = setup.signalTs == null ? null : l10n.triadSignalAt(triadTime(context, setup.signalTs!, now));
    final spoken = [
      l10n.triadBrainSpoken(setup.brain),
      if (setup.side case final side?) triadDirection(side).label(l10n),
      triadStateText(l10n, setup),
      triadLevelsSpoken(l10n, setup),
      if (timeLeft != null) timeLeft,
      if (signalAt != null) signalAt,
    ].join(', ');
    return AppCard(
      onTap: () => context.pushTriadSetup(setup.id),
      semanticLabel: stripBidiIsolates(spoken),
      child: ExcludeSemantics(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _CardHead(setup: setup, trailing: [TriadStatePill(setup)]),
            const SizedBox(height: AppSpacing.sm),
            TriadLevelsRow(setup: setup),
            if (timeLeft != null || signalAt != null) ...[
              const SizedBox(height: AppSpacing.xs),
              TriadMixedText(
                UnitText.join([if (timeLeft != null) timeLeft, if (signalAt != null) signalAt]),
                style: context.textTheme.bodySmall!.copyWith(color: c.fg2),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// صفقة مسكّرة: النموذج، الاتجاه، (المصدر)، R، والسبب + وقت الإغلاق
class TriadClosedRow extends ConsumerWidget {
  const TriadClosedRow({super.key, required this.setup, this.showSource = false});

  final TriadSetup setup;
  final bool showSource;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final now = ref.watch(triadClockProvider)();
    final reason = triadExitText(l10n, setup.result);
    final closedAt = setup.closedTs == null ? null : l10n.triadClosedAtLine(triadTime(context, setup.closedTs!, now));
    final source = showSource ? setup.resultSource : null;
    final r = setup.r;
    final spoken = [
      l10n.triadBrainSpoken(setup.brain),
      if (setup.side case final side?) triadDirection(side).label(l10n),
      if (source != null) triadResultSourceText(l10n, source),
      r == null ? l10n.triadRUnknown : aiSignedRLabel(l10n, r),
      if (reason != null) reason,
      if (closedAt != null) closedAt,
    ].join(', ');
    return AppCard(
      onTap: () => context.pushTriadSetup(setup.id),
      semanticLabel: stripBidiIsolates(spoken),
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: ExcludeSemantics(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _CardHead(setup: setup, trailing: [if (source != null) TriadSourcePill(source), TriadRText(r)]),
            if (reason != null || closedAt != null) ...[
              const SizedBox(height: AppSpacing.xxs),
              TriadMixedText(
                UnitText.join([if (reason != null) reason, if (closedAt != null) closedAt]),
                style: context.textTheme.bodySmall!.copyWith(color: c.fg2),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

// ── الأخطاء والملاحظات ────────────────────────────────────────

String triadFailureText(AppLocalizations l10n, TriadFailure failure) {
  if (failure.code case final code?) {
    if (apiErrorCodeText(l10n, code) case final known?) return known;
  }
  return switch (failure.kind) {
    TriadFailureKind.offline => l10n.triadOfflineBody,
    TriadFailureKind.timeout => l10n.apiErrTimeout,
    TriadFailureKind.sessionEnded => l10n.triadErrSession,
    TriadFailureKind.forbidden => l10n.triadForbiddenBody,
    TriadFailureKind.notFound => l10n.triadNotFoundBody,
    TriadFailureKind.conflict => l10n.triadErrConflict,
    TriadFailureKind.invalid => l10n.triadErrInvalid,
    TriadFailureKind.rateLimited => switch (failure.retryAfter) {
        final wait? when wait.inSeconds > 0 => l10n.apiErrRateLimitedIn(wait.inSeconds),
        _ => l10n.apiErrRateLimited,
      },
    TriadFailureKind.unavailable => l10n.triadOffBody,
    TriadFailureKind.generic => l10n.triadLoadError,
  };
}

/// حالة الخطأ: offline و403 و404 و503 هادية (ولا مرة أحمر)، الباقي ErrorState
class TriadFailureView extends StatelessWidget {
  const TriadFailureView({super.key, required this.error, required this.onRetry});

  final Object error;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final failure = triadFailureFrom(error);
    final text = triadFailureText(l10n, failure);
    return switch (failure.kind) {
      TriadFailureKind.offline => EmptyState(
          illustrated: true,
          icon: Icons.cloud_off_outlined,
          title: l10n.offlineBannerTitle,
          message: text,
        ),
      TriadFailureKind.unavailable => EmptyState(
          icon: Icons.pause_circle_outline_rounded,
          title: l10n.triadOffTitle,
          message: text,
          actionLabel: l10n.tryAgain,
          onAction: onRetry,
        ),
      TriadFailureKind.forbidden => EmptyState(
          icon: Icons.lock_outline_rounded,
          title: l10n.triadForbiddenTitle,
          message: text,
        ),
      TriadFailureKind.notFound => EmptyState(
          icon: Icons.search_off_rounded,
          title: l10n.triadNotFoundTitle,
          message: text,
        ),
      _ => ErrorState(message: text, onRetry: failure.canRetry ? onRetry : null),
    };
  }
}

/// المصدر بجملة: شو معنى "حساب تجريبي" / "تداول ورقي" لهالصفقة؛ null = الجملة العامة
String triadNoteText(AppLocalizations l10n, TriadResultSource? source) => switch (source) {
      TriadResultSource.demoAccount => l10n.triadNoteDemo,
      TriadResultSource.paper => l10n.triadNotePaper,
      null => l10n.triadAdvisory,
    };

/// كتلة وحدة بالآخر: "حساب تجريبي، ولا أموال حقيقية" فوق `NotAdviceNotice`.
/// بالتفاصيل [source] = مصدر هالصفقة بس (مش التنين مع بعض).
class TriadDisclaimer extends StatelessWidget {
  const TriadDisclaimer({super.key, this.source});

  final TriadResultSource? source;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.section),
      child: MergeSemantics(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(triadNoteText(AppLocalizations.of(context)!, source), style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
            const SizedBox(height: AppSpacing.xs),
            const NotAdviceNotice(),
          ],
        ),
      ),
    );
  }
}

/// آخر القائمة: تحميل الصفحة الجاية، أو "حاول مجددًا" لما فشلت
class TriadMoreFooter extends StatelessWidget {
  const TriadMoreFooter({super.key, required this.failed, required this.onRetry});

  final bool failed;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    if (!failed) {
      return Padding(
        padding: const EdgeInsets.only(top: AppSpacing.xs),
        child: LoadingRegion(
          child: Semantics(
            label: l10n.triadLoadingMore,
            child: const Skeleton(height: AppSpacing.huge, radius: AppRadii.card),
          ),
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.md),
      child: Column(
        children: [
          Text(l10n.triadMoreFailed, style: context.textTheme.bodyMedium, textAlign: TextAlign.center),
          AppButton.ghost(label: l10n.tryAgain, icon: Icons.refresh_rounded, compact: true, onPressed: onRetry),
        ],
      ),
    );
  }
}
