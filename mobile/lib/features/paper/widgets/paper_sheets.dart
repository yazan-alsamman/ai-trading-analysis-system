import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../l10n/app_localizations.dart';
import '../models/paper_failure.dart';
import '../models/paper_models.dart';
import '../view_models/paper_view_models.dart';
import 'paper_parts.dart';

double? _parse(TextEditingController c) {
  final v = double.tryParse(c.text.trim().replaceAll(',', '.'));
  return v == null || !v.isFinite || v <= 0 ? null : v;
}

/// تأكيد عملية (نفس حوار المدرّب)
Future<bool> paperConfirm(BuildContext context, {required String title, required String body, required String action}) async =>
    await showDialog<bool>(
      context: context,
      useRootNavigator: true,
      builder: (context) => AlertDialog(
        scrollable: true,
        title: Text(title),
        content: Text(body),
        actions: [
          TextButton(onPressed: () => Navigator.of(context).pop(false), child: Text(AppLocalizations.of(context)!.cancel)),
          TextButton(onPressed: () => Navigator.of(context).pop(true), child: Text(action)),
        ],
      ),
    ) ??
    false;

void _snack(ScaffoldMessengerState messenger, String text) => messenger
  ..hideCurrentSnackBar()
  ..showSnackBar(SnackBar(content: Text(text)));

Future<T?> _sheet<T>(BuildContext context, Widget child) => showPaperSheet<T>(context, (_) => child);

// ── صفقة ─────────────────────────────────────────────────────

/// تفاصيل صفقة: المفتوحة = السعر والربح الحيين + تعديل الوقف والهدف + سكّر؛
/// المسكّرة = النتيجة وسببها
Future<void> showPaperPositionSheet(BuildContext context, PaperPosition position) =>
    _sheet<void>(context, _PositionSheet(position: position));

class _PositionSheet extends ConsumerStatefulWidget {
  const _PositionSheet({required this.position});

  final PaperPosition position;

  @override
  ConsumerState<_PositionSheet> createState() => _PositionSheetState();
}

class _PositionSheetState extends ConsumerState<_PositionSheet> {
  late final TextEditingController _stop;
  late final TextEditingController _target;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final p = widget.position;
    final precision = p.instrument?.pricePrecision ?? 2;
    _stop = TextEditingController(text: p.stopLoss?.toStringAsFixed(precision) ?? '');
    _target = TextEditingController(text: p.takeProfit?.toStringAsFixed(precision) ?? '');
  }

  @override
  void dispose() {
    _stop.dispose();
    _target.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function(PaperPortfolioViewModel vm) action, String done) async {
    final l10n = AppLocalizations.of(context)!;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action(ref.read(paperPortfolioProvider.notifier));
      if (!mounted) return;
      AppHaptics.confirm();
      final messenger = ScaffoldMessenger.of(context);
      Navigator.of(context).pop();
      _snack(messenger, done);
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _error = paperErrorText(l10n, error);
      });
    }
  }

  Future<void> _close() async {
    final l10n = AppLocalizations.of(context)!;
    final ok =
        await paperConfirm(context, title: l10n.paperCloseTitle, body: l10n.paperCloseBody, action: l10n.paperClosePosition);
    if (!ok || !mounted) return;
    await _run((vm) => vm.closePosition(widget.position.id), l10n.paperClosed);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final c = context.colors;
    final p = widget.position;
    final portfolio = ref.watch(paperPortfolioProvider).valueOrNull;
    final currency = portfolio?.account.currency ?? 'USD';
    final precision = paperPrecisionFor(ref, p.instrument);
    final live = paperLiveValues(ref, p, portfolio?.fetchedAt ?? DateTime.now().toUtc());
    String price(double? v) => v == null ? l10n.paperNone : paperPrice(unit, v, precision);

    return PaperSheetFrame(
      title: UnitText.join(
          [paperSideLabel(l10n, p.side), unit.lots(p.lots), if (p.instrument != null) unit.symbol(p.instrument!.symbol)]),
      // المسكّرة عرض بس: «إغلاق»؛ المفتوحة فيها إدخال: «إلغاء»
      closeLabel: p.open ? null : MaterialLocalizations.of(context).closeButtonLabel,
      closeEnabled: !_busy,
      actions: [
        if (p.open) ...[
          AppButton(
            label: l10n.paperSaveLevels,
            loading: _busy,
            expand: true,
            onPressed: _busy
                ? null
                : () => _run(
                      (vm) => vm.updateLevels(p.id, stopLoss: _parse(_stop), takeProfit: _parse(_target)),
                      l10n.paperLevelsSaved,
                    ),
          ),
          AppButton.secondary(label: l10n.paperClosePosition, expand: true, onPressed: _busy ? null : _close),
        ],
      ],
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          PaperDetailLine(label: l10n.paperEntry, value: price(p.entryPrice)),
          if (p.open) ...[
            PaperDetailLine(label: l10n.paperCurrent, value: price(live.price), numeric: live.price != null),
            PaperDetailLine(
              label: l10n.paperOpenPnl,
              value: live.pnl == null ? l10n.paperNone : paperMoney(unit, live.pnl!, currency, signed: true),
              valueColor: paperPnlColor(context, live.pnl),
              numeric: live.pnl != null,
            ),
            PaperDetailLine(label: l10n.paperMargin, value: paperMoney(unit, p.margin, currency)),
            PaperDetailLine(label: l10n.paperOpenedAt, value: paperDateTime(context, p.openedAt)),
            const SizedBox(height: AppSpacing.md),
            Text(l10n.paperEditLevels, style: context.textTheme.labelLarge),
            const SizedBox(height: AppSpacing.xxs),
            Text(l10n.paperLevelsHint, style: context.textTheme.bodySmall),
            const SizedBox(height: AppSpacing.sm),
            AppTextField(
              label: l10n.paperStopLoss,
              controller: _stop,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
            ),
            const SizedBox(height: AppSpacing.sm),
            AppTextField(
              label: l10n.paperTakeProfit,
              controller: _target,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
            ),
          ] else ...[
            PaperDetailLine(label: l10n.paperExit, value: price(p.closePrice), numeric: p.closePrice != null),
            PaperDetailLine(
              label: l10n.paperResult,
              value: p.pnl == null ? l10n.paperNone : paperMoney(unit, p.pnl!, currency, signed: true),
              valueColor: paperPnlColor(context, p.pnl),
              numeric: p.pnl != null,
            ),
            PaperDetailLine(label: l10n.paperCost, value: paperMoney(unit, p.cost, currency)),
            PaperDetailLine(label: l10n.paperClosedBy, value: paperCloseReasonLabel(l10n, p.closeReason), numeric: false),
            PaperDetailLine(label: l10n.paperOpenedAt, value: paperDateTime(context, p.openedAt)),
            if (p.closedAt != null) PaperDetailLine(label: l10n.paperClosedAt, value: paperDateTime(context, p.closedAt!)),
          ],
          if (_error != null) ...[
            const SizedBox(height: AppSpacing.xs),
            Semantics(liveRegion: true, child: Text(_error!, style: context.textTheme.bodySmall!.copyWith(color: c.danger))),
          ],
        ],
      ),
    );
  }
}

// ── أمر ─────────────────────────────────────────────────────

/// تفاصيل أمر: المعلّق = إلغاء؛ المرفوض = السبب
Future<void> showPaperOrderSheet(BuildContext context, PaperOrder order) => _sheet<void>(context, _OrderSheet(order: order));

class _OrderSheet extends ConsumerStatefulWidget {
  const _OrderSheet({required this.order});

  final PaperOrder order;

  @override
  ConsumerState<_OrderSheet> createState() => _OrderSheetState();
}

class _OrderSheetState extends ConsumerState<_OrderSheet> {
  bool _busy = false;
  String? _error;

  Future<void> _cancel() async {
    final l10n = AppLocalizations.of(context)!;
    final ok =
        await paperConfirm(context, title: l10n.paperCancelTitle, body: l10n.paperCancelBody, action: l10n.paperCancelOrder);
    if (!ok || !mounted) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(paperPortfolioProvider.notifier).cancelOrder(widget.order.id);
      if (!mounted) return;
      final messenger = ScaffoldMessenger.of(context);
      Navigator.of(context).pop();
      _snack(messenger, l10n.paperCancelled);
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _error = paperErrorText(l10n, error);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final o = widget.order;
    final precision = paperPrecisionFor(ref, o.instrument);
    String price(double? v) => v == null ? l10n.paperNone : paperPrice(unit, v, precision);
    return PaperSheetFrame(
      title: UnitText.join([paperOrderKind(l10n, o.side, o.type), unit.lots(o.lots)]),
      // ورقة عرض: «إغلاق» (مش «إلغاء» جنب «إلغاء الأمر»)
      closeLabel: MaterialLocalizations.of(context).closeButtonLabel,
      closeEnabled: !_busy,
      actions: [
        if (o.status == PaperOrderStatus.pending)
          AppButton.secondary(label: l10n.paperCancelOrder, loading: _busy, expand: true, onPressed: _busy ? null : _cancel),
      ],
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          PaperDetailLine(label: l10n.paperStatus, value: paperStatusLabel(l10n, o.status), numeric: false),
          if (o.status == PaperOrderStatus.rejected)
            PaperDetailLine(label: l10n.paperRejectReason, value: paperRejectText(l10n, o.rejectReason), numeric: false),
          if (o.type.pending) PaperDetailLine(label: l10n.paperPrice, value: price(o.price)),
          if (o.fillPrice != null) PaperDetailLine(label: l10n.paperFillPrice, value: price(o.fillPrice)),
          PaperDetailLine(label: l10n.paperStopLoss, value: price(o.stopLoss), numeric: o.stopLoss != null),
          PaperDetailLine(label: l10n.paperTakeProfit, value: price(o.takeProfit), numeric: o.takeProfit != null),
          PaperDetailLine(label: l10n.paperPlacedAt, value: paperDateTime(context, o.createdAt)),
          if (o.status == PaperOrderStatus.pending) ...[
            const SizedBox(height: AppSpacing.xs),
            Text(l10n.paperPendingHint, style: context.textTheme.bodySmall),
          ],
          if (_error != null) ...[
            const SizedBox(height: AppSpacing.xs),
            Semantics(
              liveRegion: true,
              child: Text(_error!, style: context.textTheme.bodySmall!.copyWith(color: context.colors.danger)),
            ),
          ],
        ],
      ),
    );
  }
}

// ── الإعدادات ────────────────────────────────────────────────

/// الرافعات المعروضة (الخادم بيرفض فوق حدّه بـ 422 invalid_leverage)
const List<int> kPaperLeverages = [1, 10, 20, 50, 100, 200];

/// الرافعة (مقفولة طالما في صفقة مفتوحة) + إعادة ضبط الحساب برصيد جديد
Future<void> showPaperSettingsSheet(BuildContext context) => _sheet<void>(context, const _SettingsSheet());

class _SettingsSheet extends ConsumerStatefulWidget {
  const _SettingsSheet();

  @override
  ConsumerState<_SettingsSheet> createState() => _SettingsSheetState();
}

class _SettingsSheetState extends ConsumerState<_SettingsSheet> {
  TextEditingController? _balance;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _balance?.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function(PaperPortfolioViewModel vm) action, String done, {bool close = false}) async {
    final l10n = AppLocalizations.of(context)!;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action(ref.read(paperPortfolioProvider.notifier));
      if (!mounted) return;
      AppHaptics.confirm();
      setState(() => _busy = false);
      final messenger = ScaffoldMessenger.of(context);
      if (close) Navigator.of(context).pop();
      _snack(messenger, done);
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _error = paperErrorText(l10n, error);
      });
    }
  }

  Future<void> _reset() async {
    final l10n = AppLocalizations.of(context)!;
    final raw = _balance?.text.trim() ?? '';
    final amount = raw.isEmpty ? null : _parse(_balance!);
    if (raw.isNotEmpty && (amount == null || amount < 100 || amount > 10000000)) {
      setState(() => _error = l10n.paperErrBalanceRange);
      return;
    }
    final ok = await paperConfirm(context, title: l10n.paperResetTitle, body: l10n.paperResetBody, action: l10n.paperReset);
    if (!ok || !mounted) return;
    await _run((vm) => vm.reset(initialBalance: amount), l10n.paperResetDone, close: true);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final account = ref.watch(paperPortfolioProvider).valueOrNull?.account;
    if (account == null) return PaperSheetFrame(title: l10n.paperSettings, body: const SizedBox.shrink());
    _balance ??= TextEditingController(text: UnitText.lotsNumber(account.initialBalance));
    final locked = !account.canChangeLeverage;
    final options = {...kPaperLeverages, account.leverage}.toList()..sort();

    return PaperSheetFrame(
      title: l10n.paperSettings,
      closeEnabled: !_busy,
      actions: [
        AppButton.secondary(label: l10n.paperReset, loading: _busy, expand: true, onPressed: _busy ? null : _reset),
      ],
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(l10n.paperLeverage, style: context.textTheme.labelLarge),
          const SizedBox(height: AppSpacing.xxs),
          Text(locked ? l10n.paperLeverageLocked : l10n.paperLeverageHint, style: context.textTheme.bodySmall),
          const SizedBox(height: AppSpacing.sm),
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xs,
            children: [
              for (final v in options)
                ChoiceChip(
                  key: ValueKey('paper-leverage-$v'),
                  // بلا علامات عزل: الـ Text نفسه LTR، فالشريحة بتقيس "1:100" كاملة
                  label: Text(
                    paperLeverageText(l10n, v),
                    style: context.type.numSmall,
                    textDirection: TextDirection.ltr,
                    softWrap: false,
                    overflow: TextOverflow.visible,
                  ),
                  selected: v == account.leverage,
                  showCheckmark: false,
                  materialTapTargetSize: MaterialTapTargetSize.padded,
                  onSelected: locked || _busy || v == account.leverage
                      ? null
                      : (_) => _run((vm) => vm.setLeverage(v), l10n.paperLeverageSaved),
                ),
            ],
          ),
          const SizedBox(height: AppSpacing.xl),
          Text(l10n.paperResetSection, style: context.textTheme.labelLarge),
          const SizedBox(height: AppSpacing.xxs),
          Text(l10n.paperResetHint, style: context.textTheme.bodySmall),
          const SizedBox(height: AppSpacing.sm),
          AppTextField(
            label: l10n.paperStartBalance,
            controller: _balance,
            helper: l10n.paperStartBalanceHelp,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
          ),
          if (_error != null) ...[
            const SizedBox(height: AppSpacing.xs),
            Semantics(liveRegion: true, child: Text(_error!, style: context.textTheme.bodySmall!.copyWith(color: c.danger))),
          ],
        ],
      ),
    );
  }
}
