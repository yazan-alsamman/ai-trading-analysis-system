import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../l10n/app_localizations.dart';
import '../data/coach_models.dart';
import '../data/coach_session_controller.dart';
import 'coach_format.dart';

double? _parse(TextEditingController c) {
  final v = double.tryParse(c.text.trim().replaceAll(',', '.'));
  return v == null || !v.isFinite || v <= 0 ? null : v;
}

/// تذكرة أمر: سوق / حد / إيقاف، الحجم، الوقف والهدف، المخاطرة المخطّطة، وسبب
/// الدخول (tags + ملاحظة). الإرسال بيسكّر الورقة إذا نجح.
Future<void> showCoachOrderSheet(BuildContext context, WidgetRef ref, CoachSession session, String side) => showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => _OrderSheet(session: session, side: side),
    );

class _OrderSheet extends ConsumerStatefulWidget {
  const _OrderSheet({required this.session, required this.side});

  final CoachSession session;
  final String side;

  @override
  ConsumerState<_OrderSheet> createState() => _OrderSheetState();
}

class _OrderSheetState extends ConsumerState<_OrderSheet> {
  late String _side = widget.side;
  String _type = 'market';
  final _lots = TextEditingController(text: '0.10');
  final _price = TextEditingController();
  final _stop = TextEditingController();
  final _target = TextEditingController();
  final _note = TextEditingController();
  final Set<String> _tags = {};
  bool _sending = false;
  String? _error;

  @override
  void dispose() {
    for (final c in [_lots, _price, _stop, _target, _note]) {
      c.dispose();
    }
    super.dispose();
  }

  double? get _entry => _type == 'market' ? widget.session.account.lastPrice : _parse(_price);

  Future<void> _submit() async {
    final l10n = AppLocalizations.of(context)!;
    final lots = _parse(_lots);
    if (lots == null) return setState(() => _error = l10n.coachErrLots);
    if (_type != 'market' && _parse(_price) == null) return setState(() => _error = l10n.coachErrPrice);
    setState(() {
      _sending = true;
      _error = null;
    });
    final order = CoachOrderInput(
      side: _side,
      type: _type,
      lots: lots,
      price: _parse(_price),
      stopLoss: _parse(_stop),
      takeProfit: _parse(_target),
      note: _note.text,
      tags: _tags.toList(),
    );
    final error = await ref.read(coachSessionControllerProvider(widget.session.id).notifier).run((r, id) => r.placeOrder(id, order));
    if (!mounted) return;
    if (error == null) {
      Navigator.of(context).pop();
    } else {
      setState(() {
        _sending = false;
        _error = coachErrorText(l10n, error);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final sc = widget.session.scenario;
    final entry = _entry;
    final lots = _parse(_lots);
    final risk = entry == null || lots == null ? null : sc.plannedRisk(entry, _parse(_stop), lots);
    final riskPct = risk == null ? null : risk / widget.session.account.equity * 100;
    // المخاطرة مش اتجاه: محايد ≤ 1%، تحذير ≤ 2%، خطر فوق (النص بيحكي الرقم)
    final riskColor = riskPct == null ? c.danger : (riskPct <= 1 ? c.fg2 : (riskPct <= 2 ? c.warning : c.danger));

    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              SegmentedButton<String>(
                segments: [
                  ButtonSegment(value: 'buy', label: Text(l10n.coachBuy), icon: const Icon(Icons.north_east_rounded)),
                  ButtonSegment(value: 'sell', label: Text(l10n.coachSell), icon: const Icon(Icons.south_east_rounded)),
                ],
                selected: {_side},
                showSelectedIcon: false,
                onSelectionChanged: (v) => setState(() => _side = v.first),
              ),
              const SizedBox(height: AppSpacing.sm),
              SegmentedButton<String>(
                segments: [
                  ButtonSegment(value: 'market', label: Text(l10n.coachMarket)),
                  ButtonSegment(value: 'limit', label: Text(l10n.coachLimit)),
                  ButtonSegment(value: 'stop', label: Text(l10n.coachStopOrder)),
                ],
                selected: {_type},
                showSelectedIcon: false,
                onSelectionChanged: (v) => setState(() => _type = v.first),
              ),
              const SizedBox(height: AppSpacing.xs),
              Text(
                l10n.coachLastPrice(widget.session.account.lastPrice?.toStringAsFixed(sc.precision) ?? '—'),
                style: context.textTheme.bodySmall,
              ),
              const SizedBox(height: AppSpacing.md),
              Row(
                children: [
                  Expanded(child: _num(l10n.coachLots, _lots, helper: ltr('${coachLots(sc.minLot)}–${coachLots(sc.maxLot)}'))),
                  if (_type != 'market') ...[const SizedBox(width: AppSpacing.sm), Expanded(child: _num(l10n.coachPrice, _price))],
                ],
              ),
              const SizedBox(height: AppSpacing.sm),
              Row(
                children: [
                  Expanded(child: _num(l10n.coachStopLoss, _stop)),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(child: _num(l10n.coachTakeProfit, _target)),
                ],
              ),
              const SizedBox(height: AppSpacing.sm),
              Text(
                risk == null ? l10n.coachNoStopWarning : l10n.coachPlannedRisk(coachMoney(risk), riskPct!.toStringAsFixed(2)),
                style: context.textTheme.labelMedium!.copyWith(color: riskColor),
              ),
              const SizedBox(height: AppSpacing.md),
              Text(l10n.coachWhy, style: context.textTheme.labelLarge),
              const SizedBox(height: AppSpacing.xs),
              Wrap(
                spacing: AppSpacing.xs,
                runSpacing: AppSpacing.xs,
                children: [
                  for (final tag in kCoachTags)
                    FilterChip(
                      label: Text(_tagLabel(l10n, tag)),
                      selected: _tags.contains(tag),
                      onSelected: (on) => setState(() => on ? _tags.add(tag) : _tags.remove(tag)),
                    ),
                ],
              ),
              const SizedBox(height: AppSpacing.sm),
              AppTextField(label: l10n.coachNote, controller: _note, maxLines: 2, maxLength: 280),
              if (_error != null) ...[
                const SizedBox(height: AppSpacing.xs),
                Text(_error!, style: context.textTheme.bodySmall!.copyWith(color: c.danger)),
              ],
              const SizedBox(height: AppSpacing.md),
              AppButton(
                label: _side == 'buy' ? l10n.coachPlaceBuy : l10n.coachPlaceSell,
                loading: _sending,
                onPressed: _submit,
                expand: true,
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _num(String label, TextEditingController controller, {String? helper}) => AppTextField(
        label: label,
        controller: controller,
        helper: helper,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        onChanged: (_) => setState(() {}),
      );

  static String _tagLabel(AppLocalizations l10n, String tag) => switch (tag) {
        'trend' => l10n.coachTagTrend,
        'level' => l10n.coachTagLevel,
        'news' => l10n.coachTagNews,
        'pattern' => l10n.coachTagPattern,
        _ => l10n.coachTagGut,
      };
}

/// تعديل وقف وهدف صفقة مفتوحة (فاضي = بدون)
Future<void> showCoachLevelsSheet(BuildContext context, WidgetRef ref, CoachSession session, CoachPosition position) => showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => _LevelsSheet(session: session, position: position),
    );

class _LevelsSheet extends ConsumerStatefulWidget {
  const _LevelsSheet({required this.session, required this.position});

  final CoachSession session;
  final CoachPosition position;

  @override
  ConsumerState<_LevelsSheet> createState() => _LevelsSheetState();
}

class _LevelsSheetState extends ConsumerState<_LevelsSheet> {
  late final _stop = TextEditingController(text: widget.position.stopLoss?.toStringAsFixed(widget.session.scenario.precision) ?? '');
  late final _target = TextEditingController(text: widget.position.takeProfit?.toStringAsFixed(widget.session.scenario.precision) ?? '');
  bool _sending = false;
  String? _error;

  @override
  void dispose() {
    _stop.dispose();
    _target.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final l10n = AppLocalizations.of(context)!;
    setState(() => _sending = true);
    final error =
        await ref.read(coachSessionControllerProvider(widget.session.id).notifier).run((r, id) => r.updateLevels(id, widget.position.id, stopLoss: _parse(_stop), takeProfit: _parse(_target)));
    if (!mounted) return;
    if (error == null) {
      Navigator.of(context).pop();
    } else {
      setState(() {
        _sending = false;
        _error = coachErrorText(l10n, error);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final p = widget.position;
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('#${p.id} ${coachSide(l10n, p.side)} ${ltr(coachLots(p.lots))}', style: context.textTheme.titleMedium),
              const SizedBox(height: AppSpacing.xs),
              Text(l10n.coachWidenWarning, style: context.textTheme.bodySmall),
              const SizedBox(height: AppSpacing.md),
              Row(
                children: [
                  Expanded(
                    child: AppTextField(
                      label: l10n.coachStopLoss,
                      controller: _stop,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(
                    child: AppTextField(
                      label: l10n.coachTakeProfit,
                      controller: _target,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    ),
                  ),
                ],
              ),
              if (_error != null) ...[
                const SizedBox(height: AppSpacing.xs),
                Text(_error!, style: context.textTheme.bodySmall!.copyWith(color: context.colors.danger)),
              ],
              const SizedBox(height: AppSpacing.md),
              AppButton(label: l10n.coachSave, loading: _sending, onPressed: _save, expand: true),
            ],
          ),
        ),
      ),
    );
  }
}

/// إغلاق جزء من صفقة (التأمين): الباقي بيكمّل على نفس الوقف والهدف
Future<void> showCoachPartialSheet(BuildContext context, WidgetRef ref, CoachSession session, CoachPosition position) => showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => _PartialSheet(session: session, position: position),
    );

class _PartialSheet extends ConsumerStatefulWidget {
  const _PartialSheet({required this.session, required this.position});

  final CoachSession session;
  final CoachPosition position;

  @override
  ConsumerState<_PartialSheet> createState() => _PartialSheetState();
}

class _PartialSheetState extends ConsumerState<_PartialSheet> {
  late final _lots = TextEditingController(
    text: coachLots(coachHalfLots(widget.position.lots, widget.session.scenario.lotStep, widget.session.scenario.minLot) ?? widget.session.scenario.minLot),
  );
  bool _sending = false;
  String? _error;

  @override
  void dispose() {
    _lots.dispose();
    super.dispose();
  }

  Future<void> _close() async {
    final l10n = AppLocalizations.of(context)!;
    final lots = _parse(_lots);
    final sc = widget.session.scenario;
    if (lots == null || lots < sc.minLot - 1e-9 || widget.position.lots - lots < sc.minLot - 1e-9) {
      setState(() => _error = coachErrorText(l10n, 'invalid_lots'));
      return;
    }
    setState(() => _sending = true);
    final error = await ref.read(coachSessionControllerProvider(widget.session.id).notifier).run((r, id) => r.closePosition(id, widget.position.id, lots: lots));
    if (!mounted) return;
    if (error == null) {
      Navigator.of(context).pop();
    } else {
      setState(() {
        _sending = false;
        _error = coachErrorText(l10n, error);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final p = widget.position;
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('#${p.id} ${coachSide(l10n, p.side)} ${coachLots(p.lots)}', style: context.textTheme.titleMedium),
              const SizedBox(height: AppSpacing.xs),
              Text(l10n.coachClosePartHint, style: context.textTheme.bodySmall),
              const SizedBox(height: AppSpacing.md),
              AppTextField(
                label: l10n.coachLotsToClose(coachLots(p.lots)),
                controller: _lots,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
              ),
              if (_error != null) ...[
                const SizedBox(height: AppSpacing.xs),
                Text(_error!, style: context.textTheme.bodySmall!.copyWith(color: context.colors.danger)),
              ],
              const SizedBox(height: AppSpacing.md),
              AppButton(label: l10n.coachClosePart, loading: _sending, onPressed: _close, expand: true),
            ],
          ),
        ),
      ),
    );
  }
}
