import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/view_models/market_view_model.dart';
import '../../markets/widgets/price_chart.dart';
import '../data/coach_models.dart';
import '../data/coach_session_controller.dart';
import '../widgets/coach_format.dart';
import '../widgets/coach_order_sheet.dart';
import '../widgets/coach_report_view.dart';

/// جلسة إعادة وحدة: الرسم لحد المؤشّر، الحساب، التالي / للخبر الجاي، شراء وبيع،
/// الصفقات المفتوحة والأوامر المعلّقة. المنتهية = الدرجة والتقرير.
/// تدريب بس (حساب افتراضي، بيانات تاريخية): التسمية "Virtual account · Practice" فوق.
class CoachSessionScreen extends ConsumerWidget {
  const CoachSessionScreen({super.key, required this.sessionId});

  final String sessionId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final value = ref.watch(coachSessionControllerProvider(sessionId));
    final session = value.valueOrNull?.session;
    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(
              title: session?.scenario.title(l10n.isArabic) ?? l10n.coachTitle,
              // خط كبير: سطرين بس (العنوان كامل بالـ semantics)، حتى يضل مكان للجلسة
              maxLines: MediaQuery.textScalerOf(context).scale(10) > 13 ? 2 : null,
              back: const PageBackButton(),
              actions: [if (session != null && session.active) _SessionMenu(sessionId: sessionId)],
            ),
            Expanded(
              child: value.when(
                loading: () => Center(child: Semantics(label: l10n.loading, child: const CircularProgressIndicator())),
                error: (error, _) => coachIsOffline(error)
                    ? EmptyState(
                        icon: Icons.cloud_off_rounded,
                        title: l10n.subsOfflineTitle,
                        message: l10n.dashOfflineSection,
                        actionLabel: l10n.tryAgain,
                        onAction: () => ref.invalidate(coachSessionControllerProvider(sessionId)),
                      )
                    : ErrorState(
                        message: coachErrorText(l10n, error),
                        onRetry: () => ref.invalidate(coachSessionControllerProvider(sessionId)),
                      ),
                data: (view) => switch (view.session.status) {
                  'active' => _Replay(view: view),
                  'finished' => CoachReportView(session: view.session),
                  _ => EmptyState(icon: Icons.stop_circle_outlined, title: l10n.coachAbandonedTitle, message: l10n.coachAbandonedBody),
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// يشغّل فعل وبيبيّن الخطأ (إن وجد) بـ snackbar
Future<void> coachAct(BuildContext context, WidgetRef ref, String id, Future<Object?> Function(CoachSessionController c) action) async {
  final l10n = AppLocalizations.of(context)!;
  final messenger = ScaffoldMessenger.of(context);
  final error = await action(ref.read(coachSessionControllerProvider(id).notifier));
  if (error != null) messenger.showSnackBar(SnackBar(content: Text(coachErrorText(l10n, error))));
}

class _SessionMenu extends ConsumerWidget {
  const _SessionMenu({required this.sessionId});

  final String sessionId;

  Future<bool> _confirm(BuildContext context, String title, String body, String action) async =>
      await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(title),
          content: Text(body),
          actions: [
            TextButton(onPressed: () => Navigator.of(context).pop(false), child: Text(AppLocalizations.of(context)!.cancel)),
            TextButton(onPressed: () => Navigator.of(context).pop(true), child: Text(action)),
          ],
        ),
      ) ??
      false;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    return PopupMenuButton<String>(
      tooltip: l10n.coachMore,
      icon: const Icon(Icons.more_vert_rounded),
      onSelected: (choice) async {
        final finish = choice == 'finish';
        final (title, body) = finish ? (l10n.coachFinish, l10n.coachFinishBody) : (l10n.coachAbandon, l10n.coachAbandonBody);
        final ok = await _confirm(context, title, body, title);
        if (!ok || !context.mounted) return;
        await coachAct(context, ref, sessionId, (c) => c.run((r, id) => finish ? r.finish(id) : r.abandon(id)));
      },
      itemBuilder: (context) => [
        PopupMenuItem(value: 'finish', child: Text(l10n.coachFinish)),
        PopupMenuItem(value: 'abandon', child: Text(l10n.coachAbandon)),
      ],
    );
  }
}

class _Replay extends ConsumerWidget {
  const _Replay({required this.view});

  final CoachSessionView view;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    final s = view.session;
    final id = s.id;
    final first = s.positions.isEmpty ? null : s.positions.first;
    final next = s.nextEvent;
    // خط كبير: الوقت فوق والأطر تحته (ولا overflow)
    final large = MediaQuery.textScalerOf(context).scale(10) > 13;
    final time = Text(coachScenarioTime(context, s.cursor), style: context.textTheme.labelMedium!.copyWith(color: c.fg2));
    final chips = [
      for (final tf in kCoachChartTimeframes)
        Padding(
          padding: const EdgeInsetsDirectional.only(start: AppSpacing.xxs),
          child: ChoiceChip(
            label: Text(tf.label),
            visualDensity: VisualDensity.compact,
            selected: tf == view.timeframe,
            onSelected: view.busy ? null : (_) => coachAct(context, ref, id, (ctl) => ctl.setTimeframe(tf)),
          ),
        ),
    ];

    return Stack(
      children: [
        ListView(
          padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.xxl * 3),
          children: [
            const CoachPracticeLabel(),
            const SizedBox(height: AppSpacing.xs),
            _AccountStrip(session: s),
            const SizedBox(height: AppSpacing.sm),
            if (large) ...[
              time,
              const SizedBox(height: AppSpacing.xxs),
              Wrap(runSpacing: AppSpacing.xxs, children: chips),
            ] else
              Row(children: [Expanded(child: time), ...chips]),
            const SizedBox(height: AppSpacing.xs),
            if (view.candles.isEmpty)
              SizedBox(height: PriceChart.compactHeight, child: Center(child: Text(l10n.coachNoBars, style: context.textTheme.bodySmall)))
            else
              PriceChart(
                candles: view.candles,
                instrument: s.scenario.instrument,
                timeframe: view.timeframe,
                chartType: ChartType.candles,
                indicators: const {},
                levels: first == null ? null : ChartLevels(entry: first.entryPrice, stop: first.stopLoss, target: first.takeProfit),
                height: PriceChart.compactHeight + 40,
                animated: false,
              ),
            const SizedBox(height: AppSpacing.sm),
            LinearProgressIndicator(
              value: (s.progressPct / 100).clamp(0.0, 1.0),
              minHeight: 4,
              borderRadius: AppRadii.pillAll,
              semanticsLabel: l10n.coachProgress,
            ),
            const SizedBox(height: AppSpacing.sm),
            if (next != null) _EventCard(event: next, busy: view.busy, onJump: () => coachAct(context, ref, id, (ctl) => ctl.run((r, i) => r.advance(i, toNextEvent: true)))),
            const SizedBox(height: AppSpacing.sm),
            Row(
              children: [
                Expanded(
                  child: AppButton(
                    label: l10n.coachBuy,
                    icon: Icons.north_east_rounded,
                    onPressed: view.busy ? null : () => showCoachOrderSheet(context, ref, s, 'buy'),
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: AppButton.secondary(
                    label: l10n.coachSell,
                    icon: Icons.south_east_rounded,
                    onPressed: view.busy ? null : () => showCoachOrderSheet(context, ref, s, 'sell'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.md),
            _Positions(view: view),
            if (s.orders.isNotEmpty) ...[const SizedBox(height: AppSpacing.md), _Orders(view: view)],
            if (s.trades.isNotEmpty) ...[const SizedBox(height: AppSpacing.md), _ClosedTrades(session: s)],
          ],
        ),
        // شريط التالي ثابت تحت: الفعل الأكتر تكرار
        PositionedDirectional(
          start: 0,
          end: 0,
          bottom: 0,
          child: Material(
            color: c.raised,
            elevation: 4,
            child: SafeArea(
              top: false,
              child: Padding(
                padding: EdgeInsets.symmetric(horizontal: gutter, vertical: AppSpacing.sm),
                child: Row(
                  children: [
                    Expanded(
                      flex: 2,
                      child: AppButton(
                        label: l10n.coachNext(s.step),
                        icon: Icons.skip_next_rounded,
                        loading: view.busy,
                        onPressed: view.busy ? null : () => coachAct(context, ref, id, (ctl) => ctl.run((r, i) => r.advance(i))),
                      ),
                    ),
                    const SizedBox(width: AppSpacing.sm),
                    Expanded(
                      child: Semantics(
                        label: l10n.coachNext10Spoken,
                        excludeSemantics: true,
                        button: true,
                        enabled: !view.busy,
                        onTap: view.busy ? null : () => coachAct(context, ref, id, (ctl) => ctl.run((r, i) => r.advance(i, steps: 10))),
                        child: AppButton.secondary(
                          label: ltr('×10'),
                          onPressed: view.busy ? null : () => coachAct(context, ref, id, (ctl) => ctl.run((r, i) => r.advance(i, steps: 10))),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

/// "Virtual account · Practice": التطبيق ما بيتداول بمال حقيقي أبدًا (§1)
class CoachPracticeLabel extends StatelessWidget {
  const CoachPracticeLabel({super.key});

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Row(
      children: [
        ExcludeSemantics(child: Icon(Icons.school_outlined, size: AppSizes.iconSm, color: c.fg2)),
        const SizedBox(width: AppSpacing.xxs),
        Flexible(child: Text(AppLocalizations.of(context)!.coachPracticeLabel, style: context.textTheme.labelMedium!.copyWith(color: c.fg2))),
      ],
    );
  }
}

class _AccountStrip extends StatelessWidget {
  const _AccountStrip({required this.session});

  final CoachSession session;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final a = session.account;
    Widget cell(String label, String value, {Color? color}) => Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: context.textTheme.labelSmall!.copyWith(color: c.fg2)),
              const SizedBox(height: 2),
              FittedBox(
                fit: BoxFit.scaleDown,
                alignment: AlignmentDirectional.centerStart,
                child: Text(value, style: context.textTheme.titleSmall!.copyWith(color: color, fontFamily: 'JetBrainsMono')),
              ),
            ],
          ),
        );
    return AppCard(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: Row(
        children: [
          cell(l10n.coachEquity, coachMoney(a.equity)),
          cell(l10n.coachOpenPnl, coachSignedMoney(a.openPnl), color: coachPnlColor(c, a.openPnl)),
          cell(l10n.coachReturn, coachSignedPct(a.returnPct), color: coachPnlColor(c, a.returnPct)),
          cell(l10n.coachFreeMargin, coachMoney(a.freeMargin)),
        ],
      ),
    );
  }
}

class _EventCard extends StatelessWidget {
  const _EventCard({required this.event, required this.busy, required this.onJump});

  final CoachEvent event;
  final bool busy;
  final VoidCallback onJump;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final details = [
      if (event.forecast != null) l10n.coachForecast(event.forecast!),
      if (event.previous != null) l10n.coachPrevious(event.previous!),
    ].join(' · ');
    return AppCard(
      color: c.warningSoft,
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: Row(
        children: [
          Icon(Icons.campaign_outlined, color: c.warning, size: AppSizes.iconMd),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                CoachServerText(l10n.coachNextEvent(event.title), style: context.textTheme.titleSmall),
                Text([coachScenarioTime(context, event.scheduledAt), if (details.isNotEmpty) details].join(' · '), style: context.textTheme.bodySmall),
              ],
            ),
          ),
          TextButton(onPressed: busy ? null : onJump, child: Text(l10n.coachJump)),
        ],
      ),
    );
  }
}

class _Positions extends ConsumerWidget {
  const _Positions({required this.view});

  final CoachSessionView view;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final s = view.session;
    final p = s.scenario.precision;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Text(l10n.coachOpenPositions, style: context.textTheme.titleSmall)),
          if (s.positions.isEmpty)
            Padding(
              padding: const EdgeInsets.only(top: AppSpacing.xs),
              child: Text(l10n.coachNoPositions, style: context.textTheme.bodySmall),
            ),
          for (final pos in s.positions)
            Padding(
              padding: const EdgeInsets.only(top: AppSpacing.sm),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // عقدة وحدة: الصفقة + الربح / الخسارة بكلمة؛ الأزرار عقد لحالها
                  Semantics(
                    container: true,
                    excludeSemantics: true,
                    label: [
                      l10n.coachPositionSpoken(
                          '${pos.id}', coachSide(l10n, pos.side), coachLots(pos.lots), pos.entryPrice.toStringAsFixed(p), coachPnlSpoken(l10n, pos.openPnl)),
                      l10n.coachStopValue(pos.stopLoss?.toStringAsFixed(p) ?? '—'),
                      l10n.coachTargetValue(pos.takeProfit?.toStringAsFixed(p) ?? '—'),
                      if (pos.riskUsd != null) l10n.coachRiskValue(coachMoney(pos.riskUsd!)),
                    ].join(', '),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(
                          children: [
                            Icon(pos.isBuy ? Icons.north_east_rounded : Icons.south_east_rounded, size: AppSizes.iconSm, color: pos.isBuy ? c.up : c.down),
                            const SizedBox(width: AppSpacing.xxs),
                            Expanded(
                              child: Text(
                                '#${pos.id} ${coachSide(l10n, pos.side)} ${ltr('${coachLots(pos.lots)} @ ${pos.entryPrice.toStringAsFixed(p)}')}',
                                style: context.textTheme.bodyMedium,
                              ),
                            ),
                            Text(coachSignedMoney(pos.openPnl), style: context.textTheme.titleSmall!.copyWith(color: coachPnlColor(c, pos.openPnl))),
                          ],
                        ),
                        Text(
                          [
                            l10n.coachStopValue(pos.stopLoss?.toStringAsFixed(p) ?? '—'),
                            l10n.coachTargetValue(pos.takeProfit?.toStringAsFixed(p) ?? '—'),
                            if (pos.riskUsd != null) l10n.coachRiskValue(coachMoney(pos.riskUsd!)),
                          ].join(' · '),
                          style: context.textTheme.bodySmall!.copyWith(color: pos.stopLoss == null ? c.danger : null),
                        ),
                      ],
                    ),
                  ),
                  Wrap(
                    alignment: WrapAlignment.end,
                    children: [
                      TextButton(
                        onPressed: view.busy ? null : () => showCoachLevelsSheet(context, ref, s, pos),
                        child: Text(l10n.coachEditLevels),
                      ),
                      if (coachHalfLots(pos.lots, s.scenario.lotStep, s.scenario.minLot) != null)
                        TextButton(
                          onPressed: view.busy ? null : () => showCoachPartialSheet(context, ref, s, pos),
                          child: Text(l10n.coachClosePart),
                        ),
                      TextButton(
                        onPressed: view.busy ? null : () => coachAct(context, ref, s.id, (ctl) => ctl.run((r, i) => r.closePosition(i, pos.id))),
                        child: Text(l10n.coachClose),
                      ),
                    ],
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

class _Orders extends ConsumerWidget {
  const _Orders({required this.view});

  final CoachSessionView view;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final s = view.session;
    final p = s.scenario.precision;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Text(l10n.coachPendingOrders, style: context.textTheme.titleSmall)),
          for (final o in s.orders)
            ListTile(
              contentPadding: EdgeInsets.zero,
              dense: true,
              title: Semantics(
                container: true,
                excludeSemantics: true,
                label: [
                  l10n.coachOrderSpoken('${o.id}', coachSide(l10n, o.side), coachOrderType(l10n, o.type), coachLots(o.lots), o.price?.toStringAsFixed(p) ?? '—'),
                  l10n.coachStopValue(o.stopLoss?.toStringAsFixed(p) ?? '—'),
                  l10n.coachTargetValue(o.takeProfit?.toStringAsFixed(p) ?? '—'),
                ].join(', '),
                child: Text(
                    '#${o.id} ${coachSide(l10n, o.side)} ${coachOrderType(l10n, o.type)} ${ltr('${coachLots(o.lots)} @ ${o.price?.toStringAsFixed(p) ?? '—'}')}'),
              ),
              subtitle: ExcludeSemantics(
                child: Text(
                    '${l10n.coachStopValue(o.stopLoss?.toStringAsFixed(p) ?? '—')} · ${l10n.coachTargetValue(o.takeProfit?.toStringAsFixed(p) ?? '—')}'),
              ),
              trailing: TextButton(
                onPressed: view.busy ? null : () => coachAct(context, ref, s.id, (ctl) => ctl.run((r, i) => r.cancelOrder(i, o.id))),
                child: Text(l10n.cancel),
              ),
            ),
        ],
      ),
    );
  }
}

class _ClosedTrades extends StatelessWidget {
  const _ClosedTrades({required this.session});

  final CoachSession session;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final p = session.scenario.precision;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Text(l10n.coachClosedTrades('${session.trades.length}'), style: context.textTheme.titleSmall)),
          for (final t in session.trades.reversed)
            Semantics(
              container: true,
              excludeSemantics: true,
              label: [
                l10n.coachTradeSpoken('${t.id}', coachSide(l10n, t.side), coachLots(t.lots), t.entryPrice.toStringAsFixed(p), t.exitPrice.toStringAsFixed(p),
                    coachExitReason(l10n, t.reason), coachPnlSpoken(l10n, t.pnl)),
                coachScenarioTime(context, t.exitTime),
              ].join(', '),
              child: ListTile(
                contentPadding: EdgeInsets.zero,
                dense: true,
                title: Text('${t.partial && t.positionId != null ? l10n.coachPartOf('${t.positionId}') : '#${t.id}'} ${coachSide(l10n, t.side)} ${coachLots(t.lots)} · ${ltr('${t.entryPrice.toStringAsFixed(p)} → ${t.exitPrice.toStringAsFixed(p)}')}'),
                subtitle: Text('${coachExitReason(l10n, t.reason)} · ${coachScenarioTime(context, t.exitTime)}'),
                trailing: Text(coachSignedMoney(t.pnl), style: context.textTheme.titleSmall!.copyWith(color: coachPnlColor(c, t.pnl))),
              ),
            ),
        ],
      ),
    );
  }
}
