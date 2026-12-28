import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/data/market_providers.dart';
import '../data/paper_repository.dart';
import '../models/paper_failure.dart';
import '../models/paper_models.dart';
import '../models/paper_ticket.dart';
import 'paper_parts.dart';

double? _parse(TextEditingController c) {
  final v = double.tryParse(c.text.trim().replaceAll(',', '.'));
  return v == null || !v.isFinite || v <= 0 ? null : v;
}

/// تذكرة أمر تدريبي (من المحفظة ومن رسم الـ Home): شراء / بيع، سوق / محدد /
/// إيقاف، اللوتات بحدود الأداة، السعر بقاعدة الجهة، وقف وهدف اختياريين، ومعاينة
/// الهامش؛ بعدين خطوة تأكيد بتقول "أموال افتراضية". [place] = الإرسال (الـ view
/// model إذا الشاشة مفتوحة، وإلا المستودع مباشرة). true = انبعت.
Future<bool> showPaperOrderTicket(
  BuildContext context, {
  required Future<PaperOrder> Function(PaperOrderDraft draft) place,
  PaperAccount? account,
}) async {
  final order = await showModalBottomSheet<PaperOrder>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (context) => _Ticket(place: place, account: account),
  );
  if (order == null || !context.mounted) return false;
  final l10n = AppLocalizations.of(context)!;
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(
      content: Text(order.status == PaperOrderStatus.filled ? l10n.paperOrderFilled : l10n.paperOrderPlaced),
    ));
  return true;
}

/// من رسم الـ Home: الحساب من الخادم (الرافعة والهامش الحر) والإرسال مباشرة
Future<void> showPaperOrderTicketFromHome(BuildContext context, WidgetRef ref) async {
  final repo = ref.read(paperRepositoryProvider);
  PaperAccount? account;
  try {
    account = await repo.account();
  } catch (_) {
    account = null; // التذكرة بتشتغل بلا معاينة هامش؛ الخادم بيحكم
  }
  if (!context.mounted) return;
  await showPaperOrderTicket(context, place: repo.placeOrder, account: account);
}

class _Ticket extends ConsumerStatefulWidget {
  const _Ticket({required this.place, this.account});

  final Future<PaperOrder> Function(PaperOrderDraft draft) place;
  final PaperAccount? account;

  @override
  ConsumerState<_Ticket> createState() => _TicketState();
}

class _TicketState extends ConsumerState<_Ticket> {
  PaperSide _side = PaperSide.buy;
  PaperOrderType _type = PaperOrderType.market;
  late final TextEditingController _lots;
  final _price = TextEditingController();
  final _stop = TextEditingController();
  final _target = TextEditingController();
  bool _review = false;
  bool _sending = false;
  bool _tried = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    final gold = ref.read(goldInstrumentProvider).valueOrNull;
    _lots = TextEditingController(text: UnitText.lotsNumber(PaperLotRules.of(gold?.spec).min));
  }

  @override
  void dispose() {
    for (final c in [_lots, _price, _stop, _target]) {
      c.dispose();
    }
    super.dispose();
  }

  String _issueText(AppLocalizations l10n, UnitText unit, PaperTicketIssue issue, PaperLotRules rules) => switch (issue) {
        PaperTicketIssue.lotsMissing => l10n.paperErrLotsMissing,
        PaperTicketIssue.lotsOutOfRange =>
          l10n.paperErrLotsRange(min: unit.lotsValue(rules.min), max: unit.lotsValue(rules.max)),
        PaperTicketIssue.lotsStep => l10n.paperErrLotsStep(unit.lotsValue(rules.step)),
        PaperTicketIssue.priceMissing => l10n.paperErrPriceMissing,
        PaperTicketIssue.priceWrongSide => _ruleText(l10n),
        PaperTicketIssue.noPrice => l10n.paperErrNoLivePrice,
        PaperTicketIssue.stopLossWrongSide =>
          _side == PaperSide.buy ? l10n.paperErrStopBelow : l10n.paperErrStopAbove,
        PaperTicketIssue.takeProfitWrongSide =>
          _side == PaperSide.buy ? l10n.paperErrTargetAbove : l10n.paperErrTargetBelow,
      };

  /// قاعدة الجهة للحد / الإيقاف بكلمات ("حد الشراء تحت السعر الحالي")
  String _ruleText(AppLocalizations l10n) => switch ((_type, _side)) {
        (PaperOrderType.limit, PaperSide.buy) => l10n.paperRuleLimitBuy,
        (PaperOrderType.limit, PaperSide.sell) => l10n.paperRuleLimitSell,
        (PaperOrderType.stop, PaperSide.buy) => l10n.paperRuleStopBuy,
        _ => l10n.paperRuleStopSell,
      };

  Future<void> _send(PaperOrderDraft draft) async {
    final l10n = AppLocalizations.of(context)!;
    setState(() {
      _sending = true;
      _error = null;
    });
    try {
      final order = await widget.place(draft);
      if (!mounted) return;
      AppHaptics.confirm();
      Navigator.of(context).pop(order);
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _sending = false;
        _review = false;
        _error = paperErrorText(l10n, error);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final c = context.colors;
    final gold = ref.watch(goldInstrumentProvider).valueOrNull;
    final quote = gold == null ? null : ref.watch(quoteProvider(gold.symbol));
    final reference = quote?.price;
    final precision = gold?.precision ?? 2;
    final rules = PaperLotRules.of(gold?.spec);
    final account = widget.account;
    final currency = account?.currency ?? 'USD';

    final lots = _parse(_lots);
    final price = _type.pending ? _parse(_price) : null;
    final stop = _parse(_stop);
    final target = _parse(_target);
    final issue = gold == null
        ? PaperTicketIssue.noPrice
        : checkPaperTicket(
            rules: rules,
            side: _side,
            type: _type,
            lots: lots,
            price: price,
            stopLoss: stop,
            takeProfit: target,
            reference: reference,
          );
    final entry = _type.pending ? price : reference;
    final margin = account == null
        ? null
        : paperMarginPreview(spec: gold?.spec, entry: entry, lots: lots, leverage: account.leverage);
    final short = margin != null && account != null && margin > account.freeMargin;
    final draft = gold == null || lots == null
        ? null
        : PaperOrderDraft(
            instrumentId: gold.id,
            side: _side,
            type: _type,
            lots: lots,
            price: price,
            stopLoss: stop,
            takeProfit: target,
          );

    final Widget body = _review && draft != null
        ? _Confirm(
            draft: draft,
            symbol: gold!.symbol,
            precision: precision,
            entry: entry,
            margin: margin,
            currency: currency,
            sending: _sending,
            onBack: () => setState(() => _review = false),
            onConfirm: () => _send(draft),
          )
        : Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(l10n.paperTicketTitle, style: context.textTheme.titleMedium),
              const SizedBox(height: AppSpacing.xs),
              const PaperVirtualNote(),
              const SizedBox(height: AppSpacing.md),
              SegmentedButton<PaperSide>(
                segments: [
                  ButtonSegment(value: PaperSide.buy, label: Text(l10n.paperBuy), icon: const Icon(Icons.north_east_rounded)),
                  ButtonSegment(value: PaperSide.sell, label: Text(l10n.paperSell), icon: const Icon(Icons.south_east_rounded)),
                ],
                selected: {_side},
                showSelectedIcon: false,
                onSelectionChanged: (v) => setState(() => _side = v.first),
              ),
              const SizedBox(height: AppSpacing.sm),
              SegmentedButton<PaperOrderType>(
                segments: [
                  for (final t in PaperOrderType.values) ButtonSegment(value: t, label: Text(paperTypeLabel(l10n, t))),
                ],
                selected: {_type},
                showSelectedIcon: false,
                onSelectionChanged: (v) => setState(() => _type = v.first),
              ),
              const SizedBox(height: AppSpacing.xs),
              Text(
                reference == null
                    ? l10n.paperNoLivePrice
                    : l10n.paperCurrentPrice(paperPrice(unit, reference, precision)),
                style: context.textTheme.bodySmall!.copyWith(color: c.fg2),
              ),
              const SizedBox(height: AppSpacing.md),
              _LotsField(
                controller: _lots,
                rules: rules,
                onChanged: () => setState(() {}),
              ),
              if (_type.pending) ...[
                const SizedBox(height: AppSpacing.sm),
                AppTextField(
                  label: l10n.paperPrice,
                  controller: _price,
                  helper: _ruleText(l10n),
                  errorText: _tried && (issue == PaperTicketIssue.priceMissing || issue == PaperTicketIssue.priceWrongSide)
                      ? _issueText(l10n, unit, issue!, rules)
                      : null,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  onChanged: (_) => setState(() {}),
                ),
              ],
              const SizedBox(height: AppSpacing.sm),
              AppTextField(
                label: l10n.paperStopLossOptional,
                controller: _stop,
                errorText: _tried && issue == PaperTicketIssue.stopLossWrongSide ? _issueText(l10n, unit, issue!, rules) : null,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) => setState(() {}),
              ),
              const SizedBox(height: AppSpacing.sm),
              AppTextField(
                label: l10n.paperTakeProfitOptional,
                controller: _target,
                errorText: _tried && issue == PaperTicketIssue.takeProfitWrongSide ? _issueText(l10n, unit, issue!, rules) : null,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                onChanged: (_) => setState(() {}),
              ),
              const SizedBox(height: AppSpacing.sm),
              if (margin != null)
                Text(
                  l10n.paperMarginPreview(
                    margin: unit.money(margin, currency),
                    free: unit.money(account!.freeMargin, currency),
                  ),
                  style: context.textTheme.bodySmall!.copyWith(color: short ? c.danger : c.fg2),
                ),
              if (short) Text(l10n.paperErrInsufficientMargin, style: context.textTheme.bodySmall!.copyWith(color: c.danger)),
              if (_tried && issue != null && _inlineFieldless(issue)) ...[
                const SizedBox(height: AppSpacing.xs),
                Text(_issueText(l10n, unit, issue, rules), style: context.textTheme.bodySmall!.copyWith(color: c.danger)),
              ],
              if (_error != null) ...[
                const SizedBox(height: AppSpacing.xs),
                Semantics(
                  liveRegion: true,
                  child: Text(_error!, style: context.textTheme.bodySmall!.copyWith(color: c.danger)),
                ),
              ],
              const SizedBox(height: AppSpacing.md),
              AppButton(
                label: l10n.paperReview,
                expand: true,
                onPressed: () {
                  if (issue != null || draft == null) {
                    setState(() => _tried = true);
                    return;
                  }
                  setState(() {
                    _error = null;
                    _review = true;
                  });
                },
              ),
            ],
          );

    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
          child: body,
        ),
      ),
    );
  }

  /// مشاكل بلا حقل خاص (الحقل نفسه بيعرض خطأ اللوتات)
  static bool _inlineFieldless(PaperTicketIssue issue) => issue == PaperTicketIssue.noPrice;
}

/// حقل اللوتات مع − / + على الـ step، والحدود تحته؛ خطأه تحته مباشرة
class _LotsField extends StatelessWidget {
  const _LotsField({required this.controller, required this.rules, required this.onChanged});

  final TextEditingController controller;
  final PaperLotRules rules;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final lots = _parse(controller);
    final issue = checkPaperTicket(
      rules: rules,
      side: PaperSide.buy,
      type: PaperOrderType.limit,
      lots: lots,
      price: 1,
      stopLoss: null,
      takeProfit: null,
      reference: null,
    );
    final error = switch (issue) {
      PaperTicketIssue.lotsMissing => l10n.paperErrLotsMissing,
      PaperTicketIssue.lotsOutOfRange => l10n.paperErrLotsRange(min: unit.lotsValue(rules.min), max: unit.lotsValue(rules.max)),
      PaperTicketIssue.lotsStep => l10n.paperErrLotsStep(unit.lotsValue(rules.step)),
      _ => null,
    };

    void nudge(bool up) {
      controller.text = UnitText.lotsNumber(rules.nudge(lots, up: up));
      onChanged();
    }

    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        IconButton(
          onPressed: () => nudge(false),
          tooltip: l10n.paperLotsLess,
          constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
          icon: const Icon(Icons.remove_rounded),
        ),
        Expanded(
          child: AppTextField(
            label: l10n.paperLots,
            controller: controller,
            helper: l10n.paperLotsRules(
              min: unit.lotsValue(rules.min),
              step: unit.lotsValue(rules.step),
              max: unit.lotsValue(rules.max),
            ),
            errorText: controller.text.isEmpty ? null : error,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            onChanged: (_) => onChanged(),
          ),
        ),
        IconButton(
          onPressed: () => nudge(true),
          tooltip: l10n.paperLotsMore,
          constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
          icon: const Icon(Icons.add_rounded),
        ),
      ],
    );
  }
}

/// خطوة التأكيد: ملخّص الأمر + "أموال افتراضية، ما في وسيط" + تأكيد / تعديل
class _Confirm extends StatelessWidget {
  const _Confirm({
    required this.draft,
    required this.symbol,
    required this.precision,
    required this.entry,
    required this.margin,
    required this.currency,
    required this.sending,
    required this.onBack,
    required this.onConfirm,
  });

  final PaperOrderDraft draft;
  final String symbol;
  final int precision;
  final double? entry;
  final double? margin;
  final String currency;
  final bool sending;
  final VoidCallback onBack;
  final VoidCallback onConfirm;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    String price(double? v) => v == null ? l10n.paperNone : paperPrice(unit, v, precision);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(l10n.paperConfirmTitle, style: context.textTheme.titleMedium),
        const SizedBox(height: AppSpacing.sm),
        PaperVirtualNote(text: l10n.paperConfirmVirtual),
        const SizedBox(height: AppSpacing.md),
        PaperDetailLine(label: l10n.paperInstrument, value: unit.symbol(symbol)),
        PaperDetailLine(label: l10n.paperOrder, value: paperOrderKind(l10n, draft.side, draft.type), numeric: false),
        PaperDetailLine(label: l10n.paperLots, value: unit.lotsValue(draft.lots)),
        PaperDetailLine(
          label: draft.type.pending ? l10n.paperPrice : l10n.paperApproxEntry,
          value: price(entry),
          numeric: entry != null,
        ),
        PaperDetailLine(label: l10n.paperStopLoss, value: price(draft.stopLoss), numeric: draft.stopLoss != null),
        PaperDetailLine(label: l10n.paperTakeProfit, value: price(draft.takeProfit), numeric: draft.takeProfit != null),
        if (margin != null) PaperDetailLine(label: l10n.paperMarginRequired, value: paperMoney(unit, margin!, currency)),
        if (!draft.type.pending) ...[
          const SizedBox(height: AppSpacing.xs),
          Text(l10n.paperMarketFillNote, style: context.textTheme.bodySmall),
        ],
        const SizedBox(height: AppSpacing.md),
        AppButton(
          label: draft.side == PaperSide.buy ? l10n.paperConfirmBuy : l10n.paperConfirmSell,
          loading: sending,
          onPressed: sending ? null : onConfirm,
          expand: true,
        ),
        const SizedBox(height: AppSpacing.xs),
        AppButton.ghost(label: l10n.paperEdit, onPressed: sending ? null : onBack, expand: true),
      ],
    );
  }
}
