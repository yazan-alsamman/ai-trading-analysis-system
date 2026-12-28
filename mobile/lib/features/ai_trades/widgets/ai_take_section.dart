import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';
import '../../signals/models/ai_setup.dart';
import '../../signals/view_models/ai_setups_view_model.dart';
import '../../signals/widgets/ai_setup_widgets.dart';
import '../models/ai_trade.dart';
import '../models/ai_trades_failure.dart';
import '../view_models/ai_trades_view_models.dart';
import 'ai_take_sheet.dart';
import 'ai_trade_parts.dart';
import 'ai_trades_failure_text.dart';

/// قسم "I took this trade" بتفاصيل الـ setup:
/// - ARMED / ACTIVE ([live]) ومش مأخود (أو مش معروف): زر "I took this trade" بيفتح
///   الـ sheet + سطر "سجل شخصي، ولا شي لوسيط".
/// - مأخود: "In your journal" + الحجم / سعر الدخول (إذا معروفين) + "Undo" (بس وهو حالي).
/// - خلص ومأخود: نفس السطر بلا "Undo" + "التسجيل نهائي" + الربح / الخسارة إذا معروفين.
/// [isShown] = القسم إله مكان (حتى ما يضل فراغ بالقائمة).
class AiTakeSection extends ConsumerWidget {
  const AiTakeSection({super.key, required this.setup, required this.live});

  final AiSetup setup;
  final bool live;

  static bool isShown(WidgetRef ref, AiSetup setup, {required bool live}) =>
      live || aiTakeStatus(ref, setup.setupId, live: false).taken == true;

  Future<void> _take(BuildContext context) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    final result = await showAiTakeSheet(context, setup: setup);
    if (result == null) return;
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(result.created ? l10n.aiTrSaved : l10n.aiTrAlreadySaved)));
  }

  Future<void> _undo(BuildContext context, WidgetRef ref) async {
    AppHaptics.selection();
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    String message;
    try {
      final removed = await ref.read(aiTakeActionsProvider(setup.setupId).notifier).untake();
      if (removed == null) return;
      message = removed ? l10n.aiTrRemoved : l10n.aiTrWasNotSaved;
    } catch (error) {
      // 409 = الـ setup خلص: التفاصيل بتتحدّث (والزر بيختفي)
      if (aiTradesFailureFrom(error).kind == AiTradesFailureKind.conflict) retryAiSetupDetail(ref, setup.setupId);
      message = aiTradesFailureText(l10n, error, AiTradesAction.untake);
    }
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final status = aiTakeStatus(ref, setup.setupId, live: live);
    final busy = ref.watch(aiTakeActionsProvider(setup.setupId));

    if (status.taken != true) {
      if (!live) return const SizedBox.shrink();
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          AppButton.secondary(
            key: const ValueKey('ai-take-button'),
            label: l10n.aiTrTake,
            icon: Icons.bookmark_add_outlined,
            loading: busy,
            expand: true,
            onPressed: () => _take(context),
          ),
          const SizedBox(height: AppSpacing.xs),
          AiNoteLine(icon: Icons.menu_book_outlined, text: l10n.aiTrTakeHint),
        ],
      );
    }

    final take = status.take;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ExcludeSemantics(child: Icon(Icons.bookmark_added_outlined, size: AppSizes.iconMd, color: c.accent)),
              const SizedBox(width: AppSpacing.sm),
              Expanded(child: Text(l10n.aiTrTakenTitle, style: context.textTheme.titleSmall)),
            ],
          ),
          if (take != null) _TakeDetails(take: take, symbol: setup.symbol),
          if (!live) ...[
            const SizedBox(height: AppSpacing.xs),
            AiNoteLine(icon: Icons.lock_outline_rounded, text: l10n.aiTrTakenFinal),
          ] else
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: Semantics(
                hint: l10n.aiTrUndoHint,
                child: AppButton.ghost(
                  key: const ValueKey('ai-untake-button'),
                  label: l10n.undo,
                  icon: Icons.undo_rounded,
                  loading: busy,
                  compact: true,
                  onPressed: () => _undo(context, ref),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

/// الحجم، سعر دخول المستخدم، والربح / الخسارة (الموجود بس)
class _TakeDetails extends ConsumerWidget {
  const _TakeDetails({required this.take, required this.symbol});

  final AiTake take;
  final String? symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final u = UnitText(l10n);
    final precision = aiPrecision(ref, symbol);
    final currency = aiTradesCurrency(ref);
    final lines = [
      if (take.lots case final v?) AiLevelLine(label: l10n.aiTrLots, value: u.lotsValue(v)),
      if (take.entryPrice case final v?) AiLevelLine(label: l10n.aiTrYourEntry, value: aiPrice(v, precision)),
      if (take.pnl case final v?) AiLevelLine(label: l10n.aiTrPnl, value: u.moneyCode(v, currency, signed: true)),
    ];
    if (lines.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.xs),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: lines),
    );
  }
}
