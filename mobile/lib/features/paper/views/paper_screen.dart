import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_text.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../coach/widgets/coach_format.dart' show CoachPill;
import '../models/paper_models.dart';
import '../models/paper_ticket.dart';
import '../view_models/paper_view_models.dart';
import '../widgets/paper_order_ticket.dart';
import '../widgets/paper_parts.dart';
import '../widgets/paper_sheets.dart';

enum _Tab { open, pending, history }

/// MOBILE-PAPER: "حساب التدريب" (من Signals و Profile وإشعار `paper_trade`).
/// من فوق لتحت: سطر "أموال افتراضية"، كرت الحقوق (العائد وربح اليوم)، مربعات
/// الملخّص، زر "أمر تدريبي جديد"، بعدين المفتوحة / المعلّقة / السجل (الربح
/// المفتوح حي من تدفّق الأسعار، ورقم الخادم الحقيقة بكل تحديث). الإعدادات (الرافعة،
/// إعادة الضبط) بزر بالرأس. [focusPositionId] / [focusOrderId] = من إشعار: بعد أول
/// تحميل بتنفتح ورقتها.
class PaperScreen extends ConsumerStatefulWidget {
  const PaperScreen({super.key, this.focusPositionId, this.focusOrderId});

  final String? focusPositionId;
  final String? focusOrderId;

  @override
  ConsumerState<PaperScreen> createState() => _PaperScreenState();
}

class _PaperScreenState extends ConsumerState<PaperScreen> {
  _Tab _tab = _Tab.open;
  bool _focused = false;
  String? _highlight;

  /// الصفحة الجاية من السجل بتنطلب لما يبقى هالعدد تحت
  static const int _prefetch = 5;

  Future<void> _refresh() async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.paperRefreshOffline)));
      return;
    }
    try {
      await ref.read(paperPortfolioProvider.notifier).refresh();
    } catch (_) {
      if (!mounted || !ref.read(paperPortfolioProvider).hasValue) return;
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.paperRefreshFailed)));
    }
  }

  /// إشعار: افتح الصفقة / الأمر مرة وحدة بعد أول تحميل
  Future<void> _focus(PaperPortfolio data) async {
    if (_focused) return;
    _focused = true;
    final positionId = widget.focusPositionId;
    final orderId = widget.focusOrderId;
    if (positionId == null && orderId == null) return;
    final l10n = AppLocalizations.of(context)!;

    if (positionId != null) {
      for (final (tab, list) in [(_Tab.open, data.open), (_Tab.history, data.closed)]) {
        for (final p in list) {
          if (p.id != positionId) continue;
          setState(() {
            _tab = tab;
            _highlight = p.id;
          });
          await showPaperPositionSheet(context, p);
          return;
        }
      }
    }
    if (orderId != null) {
      PaperOrder? order;
      for (final o in data.pending) {
        if (o.id == orderId) order = o;
      }
      if (order != null) {
        setState(() {
          _tab = _Tab.pending;
          _highlight = order!.id;
        });
      } else {
        // مرفوض / ملغى: مش بالقوائم، منسأل الخادم
        try {
          order = await ref.read(paperPortfolioProvider.notifier).findOrder(orderId);
        } catch (_) {
          order = null;
        }
      }
      if (!mounted) return;
      if (order != null) {
        await showPaperOrderSheet(context, order);
        return;
      }
    }
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(l10n.paperFocusMissing)));
  }

  Future<void> _newOrder(PaperAccount account) => showPaperOrderTicket(
        context,
        account: account,
        place: ref.read(paperPortfolioProvider.notifier).placeOrder,
      );

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final c = context.colors;
    final state = ref.watch(paperPortfolioProvider);
    final vm = ref.read(paperPortfolioProvider.notifier);
    final data = state.valueOrNull;

    if (data != null && !_focused) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _focus(data);
      });
    }

    final List<Widget> head;
    var rows = 0;
    Widget Function(int index)? row;
    var footer = false;

    if (data == null) {
      head = [
        if (state.hasError && !state.isLoading)
          Padding(
            padding: const EdgeInsets.only(top: AppSpacing.xl),
            child: PaperFailureView(error: state.error!, onRetry: () => ref.invalidate(paperPortfolioProvider)),
          )
        else
          const LoadingRegion(
            child: Column(
              children: [
                Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card),
                SizedBox(height: AppSpacing.md),
                Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
                SizedBox(height: AppSpacing.md),
                Skeleton(height: AppSpacing.huge, radius: AppRadii.card),
              ],
            ),
          ),
      ];
    } else {
      final live = PaperLiveSummary.of(data.account, [for (final p in data.open) paperLiveValues(ref, p, data.fetchedAt).pnl]);
      head = [
        const PaperVirtualNote(),
        const SizedBox(height: AppSpacing.md),
        _HeroCard(account: data.account, live: live),
        const SizedBox(height: AppSpacing.md),
        _SummaryTiles(account: data.account, live: live),
        const SizedBox(height: AppSpacing.md),
        AppButton(
          label: l10n.paperNewOrder,
          icon: Icons.add_rounded,
          expand: true,
          onPressed: () => _newOrder(data.account),
        ),
        const SizedBox(height: AppSpacing.section),
        SegmentedButton<_Tab>(
          showSelectedIcon: false,
          style: const ButtonStyle(tapTargetSize: MaterialTapTargetSize.padded),
          segments: [
            ButtonSegment(value: _Tab.open, label: Text(l10n.paperTabOpen(UnitText(l10n).iso('${data.open.length}')))),
            ButtonSegment(value: _Tab.pending, label: Text(l10n.paperTabPending(UnitText(l10n).iso('${data.pending.length}')))),
            ButtonSegment(value: _Tab.history, label: Text(l10n.paperTabHistory)),
          ],
          selected: {_tab},
          onSelectionChanged: (v) => setState(() => _tab = v.first),
        ),
        const SizedBox(height: AppSpacing.sm),
      ];
      switch (_tab) {
        case _Tab.open:
          if (data.open.isEmpty) {
            head.add(_InlineEmpty(text: l10n.paperOpenEmpty));
          } else {
            rows = data.open.length;
            row = (i) => _PositionRow(position: data.open[i], fetchedAt: data.fetchedAt, highlight: data.open[i].id == _highlight);
          }
        case _Tab.pending:
          if (data.pending.isEmpty) {
            head.add(_InlineEmpty(text: l10n.paperPendingEmpty));
          } else {
            rows = data.pending.length;
            row = (i) => _OrderRow(order: data.pending[i], highlight: data.pending[i].id == _highlight);
          }
        case _Tab.history:
          if (data.closed.isEmpty) {
            head.add(_InlineEmpty(text: l10n.paperHistoryEmpty));
          } else {
            rows = data.closed.length;
            footer = data.closedHasMore || data.loadingMore || data.moreFailed;
            row = (i) {
              if (i >= data.closed.length - _prefetch && data.closedHasMore && !data.loadingMore && !data.moreFailed) {
                WidgetsBinding.instance.addPostFrameCallback((_) => vm.loadMore());
              }
              return _ClosedRow(position: data.closed[i], highlight: data.closed[i].id == _highlight);
            };
          }
      }
    }

    final total = head.length + rows + (footer ? 1 : 0) + 1;

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(
              title: l10n.paperTitle,
              back: const PageBackButton(),
              icon: Icons.account_balance_wallet_outlined,
              actions: [
                if (data != null)
                  IconButton(
                    tooltip: l10n.paperSettings,
                    onPressed: () => showPaperSettingsSheet(context),
                    constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                    icon: Icon(Icons.tune_rounded, color: c.fg),
                  ),
              ],
            ),
            Expanded(
              child: RefreshIndicator(
                onRefresh: _refresh,
                color: c.accent,
                child: ListView.builder(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
                  itemCount: total,
                  itemBuilder: (context, i) {
                    if (i < head.length) return head[i];
                    final index = i - head.length;
                    if (index == total - head.length - 1) {
                      return const Padding(
                        padding: EdgeInsets.only(top: AppSpacing.lg),
                        child: NotAdviceNotice(),
                      );
                    }
                    if (index >= rows) {
                      return _MoreFooter(failed: data!.moreFailed, onRetry: vm.retryMore);
                    }
                    return Padding(
                      padding: EdgeInsets.only(top: index == 0 ? 0 : AppSpacing.xs),
                      child: row!(index),
                    );
                  },
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// كرت البطل: الحقوق (أكبر رقم) + "USD" (متل المربعات؛ "افتراضي" بالملاحظة فوق)،
/// العائد وربح اليوم
class _HeroCard extends StatelessWidget {
  const _HeroCard({required this.account, required this.live});

  final PaperAccount account;
  final PaperLiveSummary live;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final c = context.colors;
    final spoken = [
      l10n.paperEquity,
      stripBidiIsolates(paperMoney(unit, live.equity, account.currency)),
      l10n.paperReturn,
      stripBidiIsolates(unit.signedPercent(live.returnPct)),
      l10n.paperToday,
      stripBidiIsolates(paperMoney(unit, live.todayPnl, account.currency, signed: true)),
    ].join(', ');
    return Semantics(
      container: true,
      label: spoken,
      excludeSemantics: true,
      child: AppCard(
        highlight: true,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(child: Text(l10n.paperEquity, style: context.textTheme.bodySmall!.copyWith(color: c.fg2))),
                Flexible(child: CoachPill(text: l10n.paperVirtualPill, color: c.demo)),
              ],
            ),
            const SizedBox(height: AppSpacing.xs),
            PaperAmount(number: paperGrouped(live.equity), word: paperCurrencyCode(account.currency)),
            const SizedBox(height: AppSpacing.sm),
            Wrap(
              spacing: AppSpacing.lg,
              runSpacing: AppSpacing.xs,
              children: [
                _Metric(
                  label: l10n.paperReturn,
                  child: DirectionText(value: live.returnPct, style: context.type.num),
                ),
                _Metric(
                  label: l10n.paperToday,
                  child: Text(
                    paperMoney(unit, live.todayPnl, account.currency, signed: true),
                    style: context.type.num.copyWith(color: paperPnlColor(context, live.todayPnl)),
                    textDirection: TextDirection.ltr,
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _Metric extends StatelessWidget {
  const _Metric({required this.label, required this.child});

  final String label;
  final Widget child;

  @override
  Widget build(BuildContext context) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          child,
          Text(label, style: context.textTheme.labelSmall!.copyWith(color: context.colors.fg2)),
        ],
      );
}

/// مربعات الملخّص (المبالغ برمز USD اللاتيني: ولا كلمة عربية بخط الأرقام)
class _SummaryTiles extends StatelessWidget {
  const _SummaryTiles({required this.account, required this.live});

  final PaperAccount account;
  final PaperLiveSummary live;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final cur = account.currency;
    StatTileData tile(IconData icon, String label, String value, {Color? color}) =>
        StatTileData(icon: icon, label: label, value: value, valueColor: color, spoken: '$label: ${stripBidiIsolates(value)}');
    return StatTiles(
      perRow: 2,
      tiles: [
        tile(Icons.account_balance_outlined, l10n.paperBalance, paperMoney(unit, account.balance, cur)),
        tile(Icons.show_chart_rounded, l10n.paperOpenPnl, paperMoney(unit, live.unrealizedPnl, cur, signed: true),
            color: paperPnlColor(context, live.unrealizedPnl)),
        tile(Icons.task_alt_rounded, l10n.paperRealizedPnl, paperMoney(unit, account.realizedPnl, cur, signed: true),
            color: paperPnlColor(context, account.realizedPnl)),
        tile(Icons.lock_outline_rounded, l10n.paperMarginUsed, paperMoney(unit, account.marginUsed, cur)),
        tile(Icons.lock_open_rounded, l10n.paperFreeMargin, paperMoney(unit, live.freeMargin, cur)),
        tile(
          Icons.speed_outlined,
          l10n.paperMarginLevel,
          live.marginLevelPct == null ? l10n.paperNone : unit.iso(Formatters.plainPercent(live.marginLevelPct!.roundToDouble())),
        ),
      ],
    );
  }
}

class _PositionRow extends ConsumerWidget {
  const _PositionRow({required this.position, required this.fetchedAt, required this.highlight});

  final PaperPosition position;
  final DateTime fetchedAt;
  final bool highlight;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final p = position;
    final currency = ref.watch(paperPortfolioProvider.select((s) => s.valueOrNull?.account.currency)) ?? 'USD';
    final precision = paperPrecisionFor(ref, p.instrument);
    final live = paperLiveValues(ref, p, fetchedAt);
    final title = UnitText.join([paperSideLabel(l10n, p.side), unit.lots(p.lots)]);
    final detail = UnitText.join([
      l10n.paperEntryAt(paperPrice(unit, p.entryPrice, precision)),
      if (live.price != null) l10n.paperNowAt(paperPrice(unit, live.price!, precision)),
      if (p.stopLoss != null) l10n.paperSlAt(paperPrice(unit, p.stopLoss!, precision)),
      if (p.takeProfit != null) l10n.paperTpAt(paperPrice(unit, p.takeProfit!, precision)),
    ]);
    final pnl = live.pnl == null ? null : paperMoney(unit, live.pnl!, currency, signed: true);
    return PaperRow(
      side: p.side,
      title: title,
      detail: detail,
      trailing: pnl,
      trailingColor: paperPnlColor(context, live.pnl),
      highlight: highlight,
      spoken: stripBidiIsolates(UnitText.join([title, detail, if (pnl != null) l10n.paperOpenPnlSpoken(pnl)])),
      onTap: () => showPaperPositionSheet(context, p),
    );
  }
}

class _OrderRow extends ConsumerWidget {
  const _OrderRow({required this.order, required this.highlight});

  final PaperOrder order;
  final bool highlight;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final o = order;
    final precision = paperPrecisionFor(ref, o.instrument);
    final title = UnitText.join([paperOrderKind(l10n, o.side, o.type), unit.lots(o.lots)]);
    final detail = UnitText.join([
      paperDateTime(context, o.createdAt),
      if (o.stopLoss != null) l10n.paperSlAt(paperPrice(unit, o.stopLoss!, precision)),
      if (o.takeProfit != null) l10n.paperTpAt(paperPrice(unit, o.takeProfit!, precision)),
    ]);
    final price = o.price == null ? null : paperPrice(unit, o.price!, precision);
    return PaperRow(
      side: o.side,
      title: title,
      detail: detail,
      trailing: price,
      highlight: highlight,
      spoken: stripBidiIsolates(UnitText.join([title, if (price != null) l10n.paperAtPrice(price), detail])),
      onTap: () => showPaperOrderSheet(context, o),
    );
  }
}

class _ClosedRow extends ConsumerWidget {
  const _ClosedRow({required this.position, required this.highlight});

  final PaperPosition position;
  final bool highlight;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final p = position;
    final currency = ref.watch(paperPortfolioProvider.select((s) => s.valueOrNull?.account.currency)) ?? 'USD';
    final precision = paperPrecisionFor(ref, p.instrument);
    final title = UnitText.join([paperSideLabel(l10n, p.side), unit.lots(p.lots)]);
    final detail = UnitText.join([
      paperCloseReasonLabel(l10n, p.closeReason),
      if (p.closePrice != null)
        l10n.paperEntryExit(entry: paperPrice(unit, p.entryPrice, precision), exit: paperPrice(unit, p.closePrice!, precision)),
      if (p.closedAt != null) paperDateTime(context, p.closedAt!),
    ]);
    final pnl = p.pnl == null ? null : paperMoney(unit, p.pnl!, currency, signed: true);
    return PaperRow(
      side: p.side,
      title: title,
      detail: detail,
      trailing: pnl,
      trailingColor: paperPnlColor(context, p.pnl),
      highlight: highlight,
      spoken: stripBidiIsolates(UnitText.join([title, detail, if (pnl != null) l10n.paperResultSpoken(pnl)])),
      onTap: () => showPaperPositionSheet(context, p),
    );
  }
}

class _InlineEmpty extends StatelessWidget {
  const _InlineEmpty({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) => AppCard(
        child: Row(
          children: [
            ExcludeSemantics(child: Icon(Icons.inbox_outlined, size: AppSizes.iconMd, color: context.colors.fg3)),
            const SizedBox(width: AppSpacing.sm),
            Expanded(child: Text(text, style: context.textTheme.bodyMedium!.copyWith(color: context.colors.fg2))),
          ],
        ),
      );
}

class _MoreFooter extends StatelessWidget {
  const _MoreFooter({required this.failed, required this.onRetry});

  final bool failed;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.sm),
      child: failed
          ? Column(
              children: [
                Text(l10n.paperMoreFailed, style: context.textTheme.bodySmall),
                TextButton(onPressed: onRetry, child: Text(l10n.tryAgain)),
              ],
            )
          : Semantics(
              label: l10n.paperLoadingMore,
              child: const Center(child: CircularProgressIndicator()),
            ),
    );
  }
}
