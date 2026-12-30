import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../l10n/app_localizations.dart';
import '../../signals/models/ai_setup.dart';
import '../../signals/view_models/ai_setup_size_view_model.dart';
import '../../signals/view_models/ai_setups_view_model.dart';
import '../../signals/widgets/ai_setup_widgets.dart';
import '../models/ai_trade.dart';
import '../models/ai_trades_failure.dart';
import '../view_models/ai_trades_view_models.dart';
import 'ai_trades_failure_text.dart';

/// "I took this trade": sheet صغير (الحجم معبّى من `/size`، وسعر دخول اختياري).
/// بيرجّع نتيجة الأخد (أو null لو تسكّر).
Future<AiTakeResult?> showAiTakeSheet(BuildContext context, {required AiSetup setup}) {
  AppHaptics.light();
  return showModalBottomSheet<AiTakeResult>(
    useRootNavigator: true,
    context: context,
    sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    builder: (_) => AiTakeSheet(setup: setup),
  );
}

/// قيمة رقم موجبة من الحقل (الفاصلة متل النقطة)؛ null = فاضي أو مش رقم
double? parsePositive(String text) {
  final v = double.tryParse(text.trim().replaceAll(',', '.'));
  return v != null && v.isFinite && v > 0 ? v : null;
}

/// أكبر حجم بيقبله الخادم (`TakeIn.lots le=1e6`)
const double kMaxTakeLots = 1e6;

class AiTakeSheet extends ConsumerStatefulWidget {
  const AiTakeSheet({super.key, required this.setup});

  final AiSetup setup;

  @override
  ConsumerState<AiTakeSheet> createState() => _AiTakeSheetState();
}

class _AiTakeSheetState extends ConsumerState<AiTakeSheet> {
  static final _numberFormatters = [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))];

  final TextEditingController _lots = TextEditingController();
  final TextEditingController _entry = TextEditingController();
  bool _prefilled = false;
  bool _showErrors = false;
  Object? _error;

  SetupSizeKey get _sizeKey => (
        setupId: widget.setup.setupId,
        entry: widget.setup.entry,
        stop: widget.setup.sl,
        buy: widget.setup.direction == SignalDirection.long,
      );

  @override
  void initState() {
    super.initState();
    // معبّى مرة وحدة لما يوصل الحجم (المستخدم بيعدّل بعدها، ما منكتب فوقه)
    ref.listenManual(setupSizeViewProvider(_sizeKey), (_, view) {
      final lots = _suggested(view);
      if (_prefilled || lots == null || _lots.text.isNotEmpty) return;
      _prefilled = true;
      _lots.text = UnitText.lotsNumber(lots);
    }, fireImmediately: true);
  }

  @override
  void dispose() {
    _lots.dispose();
    _entry.dispose();
    super.dispose();
  }

  /// الحجم المقترح (نفس رقم قسم "Size this trade")، null = ما في
  double? _suggested(SetupSizeView view) => view is SetupSizeShown && !view.pending && view.feasible && view.lots > 0 ? view.lots : null;

  String? _lotsError(AppLocalizations l10n) {
    if (!_showErrors) return null;
    final v = parsePositive(_lots.text);
    return v == null || v > kMaxTakeLots ? l10n.aiTrLotsInvalid : null;
  }

  String? _entryError(AppLocalizations l10n) {
    if (!_showErrors || _entry.text.trim().isEmpty) return null;
    return parsePositive(_entry.text) == null ? l10n.aiTrEntryInvalid : null;
  }

  Future<void> _submit() async {
    final l10n = AppLocalizations.of(context)!;
    setState(() => _showErrors = true);
    if (_lotsError(l10n) != null || _entryError(l10n) != null) return;
    setState(() => _error = null);
    final entry = _entry.text.trim().isEmpty ? null : parsePositive(_entry.text);
    try {
      final result = await ref
          .read(aiTakeActionsProvider(widget.setup.setupId).notifier)
          .take(lots: parsePositive(_lots.text), entryPrice: entry);
      if (!mounted || result == null) return;
      Navigator.of(context).pop(result);
    } catch (error) {
      if (!mounted) return;
      // 409 = الـ setup تغيّرت حالته: التفاصيل بتتحدّث تحت الـ sheet
      if (aiTradesFailureFrom(error).kind == AiTradesFailureKind.conflict) {
        retryAiSetupDetail(ref, widget.setup.setupId);
      }
      setState(() => _error = error);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final u = UnitText(l10n);
    final setup = widget.setup;
    final busy = ref.watch(aiTakeActionsProvider(setup.setupId));
    final suggested = _suggested(ref.watch(setupSizeViewProvider(_sizeKey)));
    final precision = aiPrecision(ref, setup.symbol);

    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Semantics(header: true, child: Text(l10n.aiTrTake, style: text.titleLarge)),
            const SizedBox(height: AppSpacing.xs),
            Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xxs,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                DirectionBadge(setup.direction),
                if (setup.symbol case final symbol?)
                  Text(symbol, style: context.type.numSmall, textDirection: TextDirection.ltr),
              ],
            ),
            const SizedBox(height: AppSpacing.sm),
            Text(l10n.aiTrSheetIntro, style: text.bodyMedium),
            const SizedBox(height: AppSpacing.lg),
            TextField(
              key: const ValueKey('ai-take-lots'),
              controller: _lots,
              enabled: !busy,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              inputFormatters: _numberFormatters,
              textInputAction: TextInputAction.next,
              style: context.type.num,
              decoration: InputDecoration(
                labelText: l10n.aiTrLots,
                helperText: suggested == null ? null : l10n.aiTrLotsHelper(u.lotsValue(suggested)),
                helperMaxLines: 2,
                errorText: _lotsError(l10n),
              ),
              onChanged: (_) => setState(() => _error = null),
            ),
            const SizedBox(height: AppSpacing.md),
            TextField(
              key: const ValueKey('ai-take-entry'),
              controller: _entry,
              enabled: !busy,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              inputFormatters: _numberFormatters,
              textInputAction: TextInputAction.done,
              style: context.type.num,
              decoration: InputDecoration(
                labelText: l10n.aiTrEntryLabel,
                helperText: setup.entry == null ? null : l10n.aiTrEntryHelper(u.iso(aiPrice(setup.entry!, precision))),
                helperMaxLines: 2,
                errorText: _entryError(l10n),
              ),
              onChanged: (_) => setState(() => _error = null),
              onSubmitted: (_) => _submit(),
            ),
            const SizedBox(height: AppSpacing.md),
            AiNoteLine(icon: Icons.menu_book_outlined, text: l10n.aiTrJournalNote),
            if (_error case final error?) ...[
              const SizedBox(height: AppSpacing.sm),
              Semantics(
                liveRegion: true,
                child: Text(
                  aiTradesFailureText(l10n, error, AiTradesAction.take),
                  style: text.bodyMedium!.copyWith(color: c.danger),
                ),
              ),
            ],
            const SizedBox(height: AppSpacing.md),
            AppButton(
              label: l10n.aiTrSave,
              icon: Icons.bookmark_add_outlined,
              loading: busy,
              expand: true,
              onPressed: _submit,
            ),
          ],
        ),
      ),
    );
  }
}
