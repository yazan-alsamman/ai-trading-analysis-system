import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../models/triad_models.dart';
import '../view_models/triad_view_models.dart';
import '../widgets/triad_parts.dart';

/// MOBILE-TRIAD: تفاصيل صفقة TRIAD (`GET /triad/setups/{id}`): كرت رئيسي
/// (النموذج، الاتجاه، الحالة، R للمغلقة، المستويات، الوقت الباقي)، التسلسل
/// الزمني، النتيجة (الحساب التجريبي أو الورقي) ونتيجة الورقي لما تكون التنتين،
/// وبالآخر كتلة "حساب تجريبي، مش نصيحة". السحب للتحديث.
class TriadSetupScreen extends ConsumerWidget {
  const TriadSetupScreen({super.key, required this.setupId});

  final String setupId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final async = ref.watch(triadSetupProvider(setupId));
    final setup = async.valueOrNull;
    const gap = SizedBox(height: AppSpacing.md);

    final List<Widget> body;
    if (setup != null) {
      body = [
        _HeroCard(setup: setup),
        gap,
        _TimelineCard(setup: setup),
        if (setup.result case final result?) ...[
          gap,
          _ResultCard(
            title: l10n.triadResult,
            result: result,
            source: setup.resultSource,
            lots: setup.lots,
          ),
        ],
        // الورقي جنب التجريبي: العنوان بيقول المصدر، فبلا شارة وبلا تكرار
        if (setup.paper case final paper? when setup.resultSource == TriadResultSource.demoAccount) ...[
          gap,
          _ResultCard(title: l10n.triadPaperResult, result: paper, showR: true),
        ],
        if (setup.result == null && setup.lots != null) ...[
          gap,
          AppCard(child: _InfoRow(label: l10n.triadSize, value: triadKeepTogether(UnitText(l10n).lots(setup.lots!)), kind: _ValueKind.mixed)),
        ],
        if (setup.skippedReason case final reason? when setup.state == TriadState.skipped) ...[
          gap,
          AppCard(child: _InfoRow(label: l10n.triadSkippedReason, value: reason, kind: _ValueKind.text)),
        ],
        // مصدر هالصفقة بس ("حساب تجريبي" أو "تداول ورقي") مع جملة شو معناه
        TriadDisclaimer(source: setup.resultSource),
      ];
    } else if (async.hasError && !async.isLoading) {
      body = [TriadFailureView(error: async.error!, onRetry: () => ref.invalidate(triadSetupProvider(setupId)))];
    } else {
      body = const [
        LoadingRegion(
          child: Column(
            children: [
              Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.heroCard),
              SizedBox(height: AppSpacing.md),
              Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
            ],
          ),
        ),
      ];
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.triadSetupTitle, back: const PageBackButton(), icon: Icons.memory_rounded),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.sm),
              child: const TriadStatusText(),
            ),
            Expanded(
              child: RefreshIndicator(
                onRefresh: () async {
                  ref.invalidate(triadStatusProvider);
                  try {
                    ref.invalidate(triadSetupProvider(setupId));
                    await ref.read(triadSetupProvider(setupId).future);
                  } catch (_) {
                    // الخطأ بينعرض بالشاشة
                  }
                },
                color: context.colors.accent,
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
                  children: body,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// نوع القيمة: [number] رقم / سعر / نسبة صافي (LTR بخط الأرقام)؛ [mixed] رقم +
/// كلمة أو تاريخ (باتجاه السطر، الأرقام بخط الأرقام والكلمات بخط النص)؛ [text] كلمات
enum _ValueKind { number, mixed, text }

/// سطر: التسمية بطرف، والقيمة بالطرف التاني
class _InfoRow extends StatelessWidget {
  const _InfoRow({required this.label, required this.value, this.kind = _ValueKind.number, this.trailing});

  final String label;
  final String value;
  final _ValueKind kind;

  /// بدل [value] (مثلًا R ملوّن)
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return MergeSemantics(
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: AppSpacing.xxs),
        child: Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: AppSpacing.sm,
          runSpacing: AppSpacing.xxs,
          children: [
            Text(label, style: context.textTheme.bodyMedium!.copyWith(color: c.fg2)),
            trailing ??
                switch (kind) {
                  _ValueKind.number => Text(stripBidiIsolates(value), textDirection: TextDirection.ltr, style: context.type.num),
                  _ValueKind.mixed => TriadMixedText(value, style: context.textTheme.bodyLarge!),
                  _ValueKind.text => Text(value, style: context.textTheme.bodyMedium),
                },
          ],
        ),
      ),
    );
  }
}

class _CardTitle extends StatelessWidget {
  const _CardTitle(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: AppSpacing.xs),
        child: Semantics(header: true, child: Text(text, style: context.textTheme.titleSmall)),
      );
}

class _HeroCard extends ConsumerWidget {
  const _HeroCard({required this.setup});

  final TriadSetup setup;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final now = ref.watch(triadClockProvider)();
    final closed = setup.state == TriadState.closed;
    final live = setup.state == TriadState.open || (setup.state == TriadState.signalled && !setup.expired);
    final reason = triadExitText(l10n, setup.result);
    return AppCard(
      highlight: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xxs,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              TriadBrainChip(setup.brain),
              if (setup.side case final side?) DirectionBadge(triadDirection(side)),
              TriadStatePill(setup),
            ],
          ),
          if (closed) ...[
            const SizedBox(height: AppSpacing.sm),
            TriadRText(setup.r, large: true),
            if (reason != null) Text(reason, style: context.textTheme.bodyMedium!.copyWith(color: c.fg2)),
          ],
          const SizedBox(height: AppSpacing.md),
          _CardTitle(l10n.triadLevels),
          MergeSemantics(child: TriadLevelsRow(setup: setup)),
          if (setup.target == null && !closed) ...[
            const SizedBox(height: AppSpacing.xs),
            Text(l10n.triadNoTargetNote, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
          ],
          if (live && setup.exitUtc != null) ...[
            const SizedBox(height: AppSpacing.xs),
            Semantics(
              liveRegion: true,
              child: TriadMixedText(triadTimeLeftText(l10n, setup.exitUtc!, now), style: context.textTheme.bodyMedium!),
            ),
          ],
        ],
      ),
    );
  }
}

class _TimelineCard extends ConsumerWidget {
  const _TimelineCard({required this.setup});

  final TriadSetup setup;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final now = ref.watch(triadClockProvider)();
    String at(DateTime utc) => triadTime(context, utc, now);
    final rows = [
      if (setup.signalTs case final t?) (l10n.triadSignalLabel, at(t)),
      if (setup.openedTs case final t?) (l10n.triadOpenedLabel, at(t)),
      if (setup.exitUtc case final t? when setup.closedTs == null) (l10n.triadTimeStopLabel, at(t)),
      if (setup.closedTs case final t?) (l10n.triadClosedLabel, at(t)),
    ];
    if (rows.isEmpty) return const SizedBox.shrink();
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _CardTitle(l10n.triadTimeline),
          for (final (label, time) in rows) _InfoRow(label: label, value: time, kind: _ValueKind.mixed),
        ],
      ),
    );
  }
}

/// النتيجة. الرئيسية: R والسبب بالكرت الرئيسي فوق (مش مكررين هون)، والشارة
/// بتقول مصدرها. الورقي ([showR]): R والسبب تبعه هو، والعنوان بيقول المصدر.
class _ResultCard extends StatelessWidget {
  const _ResultCard({required this.title, required this.result, this.source, this.lots, this.showR = false});

  final String title;
  final TriadResult result;
  final TriadResultSource? source;
  final double? lots;
  final bool showR;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final demo = source == TriadResultSource.demoAccount;
    final reason = triadExitText(l10n, result);
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xxs,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Semantics(header: true, child: Text(title, style: context.textTheme.titleSmall)),
              if (source case final s?) TriadSourcePill(s),
            ],
          ),
          const SizedBox(height: AppSpacing.xs),
          if (showR) ...[
            _InfoRow(label: l10n.triadRLabel, value: '', trailing: TriadRText(result.r)),
            if (reason != null) _InfoRow(label: l10n.triadExitReason, value: reason, kind: _ValueKind.text),
          ],
          if (result.exitPrice case final p?) _InfoRow(label: l10n.triadExitPrice, value: triadPrice(p)),
          if (lots case final v?) _InfoRow(label: l10n.triadSize, value: triadKeepTogether(unit.lots(v)), kind: _ValueKind.mixed),
          // مبالغ الحساب التجريبي بس (افتراضية، مش أموال حقيقية)
          if (result.profitUsd case final p? when demo)
            _InfoRow(label: l10n.triadProfitDemo, value: triadKeepTogether(unit.moneyCode(p, 'USD', signed: true)), kind: _ValueKind.mixed),
          if (result.costsUsd case final v? when demo)
            _InfoRow(label: l10n.triadCosts, value: triadKeepTogether(unit.moneyCode(v, 'USD')), kind: _ValueKind.mixed),
        ],
      ),
    );
  }
}
