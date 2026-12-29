import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/models/market_models.dart';
import '../../strategy_lab/models/strategy_lab_models.dart';
import '../../strategy_lab/widgets/strategy_lab_widgets.dart';
import '../models/strategy_signals_models.dart';
import '../view_models/strategy_activations_view_model.dart';
import 'strategy_signals_text.dart';

/// أقصى طول للاسم (`Name` بالخادم: 1–100)
const int kActivationNameMax = 100;

/// "التفعيل على هذا الرسم البياني": الإطار (الحالي مختار)، الاسم، الإشعارات.
/// بيرجّع التفعيل الجديد، أو null إذا تسكّر بلا تفعيل. الأخطاء جوّا الـ sheet.
Future<StrategyActivation?> showActivateSheet(
  BuildContext context, {
  required String strategyKey,
  required String strategyName,
  required String instrumentId,
  required Timeframe timeframe,
  Map<String, num> params = const {},
}) =>
    showModalBottomSheet<StrategyActivation>(
      context: context,
      useRootNavigator: true,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (context) => ActivateSheet(
        strategyKey: strategyKey,
        strategyName: strategyName,
        instrumentId: instrumentId,
        timeframe: timeframe,
        params: params,
      ),
    );

class ActivateSheet extends ConsumerStatefulWidget {
  const ActivateSheet({
    super.key,
    required this.strategyKey,
    required this.strategyName,
    required this.instrumentId,
    required this.timeframe,
    this.params = const {},
  });

  final String strategyKey;
  final String strategyName;
  final String instrumentId;
  final Timeframe timeframe;
  final Map<String, num> params;

  @override
  ConsumerState<ActivateSheet> createState() => _ActivateSheetState();
}

class _ActivateSheetState extends ConsumerState<ActivateSheet> {
  final TextEditingController _name = TextEditingController();
  late Timeframe _timeframe = widget.timeframe;
  bool _notify = true;
  bool _sending = false;
  Object? _error;

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_sending) return;
    setState(() {
      _sending = true;
      _error = null;
    });
    try {
      final created = await ref.read(strategyActivationsProvider.notifier).activate(ActivationDraft(
            strategyKey: widget.strategyKey,
            instrumentId: widget.instrumentId,
            timeframe: _timeframe.apiValue,
            params: widget.params,
            name: _name.text,
            notify: _notify,
          ));
      if (mounted) Navigator.of(context).pop(created);
    } catch (error) {
      if (mounted) setState(() => _error = error);
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    final tooLong = _name.text.trim().length > kActivationNameMax;
    return SafeArea(
      child: Padding(
        padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
        child: ListView(
          shrinkWrap: true,
          padding: const EdgeInsets.fromLTRB(AppSpacing.md, 0, AppSpacing.md, AppSpacing.md),
          children: [
            Semantics(header: true, child: Text(l10n.ssSheetTitle, style: text.titleMedium)),
            const SizedBox(height: AppSpacing.xxs),
            Text(l10n.ssSheetStrategy(widget.strategyName), style: text.bodyMedium!.copyWith(color: c.fg2)),
            const SizedBox(height: AppSpacing.md),
            LabSectionTitle(l10n.timeframe),
            LabChipRow(
              label: l10n.timeframe,
              children: [
                for (final tf in kLabTimeframes)
                  ChoiceChip(
                    key: ValueKey('activate-tf-${tf.apiValue}'),
                    label: Text(tf.label, style: context.type.numSmall),
                    selected: _timeframe == tf,
                    showCheckmark: false,
                    materialTapTargetSize: MaterialTapTargetSize.padded,
                    onSelected: _sending ? null : (_) => setState(() => _timeframe = tf),
                  ),
              ],
            ),
            const SizedBox(height: AppSpacing.md),
            TextField(
              key: const ValueKey('activate-name'),
              controller: _name,
              enabled: !_sending,
              textInputAction: TextInputAction.done,
              decoration: InputDecoration(
                labelText: l10n.ssSheetName,
                helperText: tooLong ? null : l10n.ssSheetNameHelp,
                errorText: tooLong ? l10n.ssNameTooLong : null,
              ),
              onChanged: (_) => setState(() {}),
            ),
            const SizedBox(height: AppSpacing.xs),
            SwitchListTile(
              key: const ValueKey('activate-notify'),
              contentPadding: EdgeInsets.zero,
              title: Text(l10n.ssSheetNotify),
              value: _notify,
              onChanged: _sending ? null : (on) => setState(() => _notify = on),
            ),
            const SizedBox(height: AppSpacing.xs),
            Text(l10n.ssSheetNote, style: text.bodySmall!.copyWith(color: c.fg2)),
            if (_error case final error?) ...[
              const SizedBox(height: AppSpacing.sm),
              Semantics(
                liveRegion: true,
                child: Text(
                  strategySignalsFailureText(l10n, error, LiveAction.activate),
                  key: const ValueKey('activate-error'),
                  style: text.bodyMedium!.copyWith(color: c.danger),
                ),
              ),
            ],
            if (offline) ...[
              const SizedBox(height: AppSpacing.sm),
              Text(l10n.ssSheetOffline, style: text.bodySmall),
            ],
            const SizedBox(height: AppSpacing.md),
            AppButton(
              key: const ValueKey('activate-confirm'),
              label: l10n.ssSheetConfirm,
              icon: Icons.notifications_active_outlined,
              expand: true,
              loading: _sending,
              onPressed: offline || tooLong || _sending ? null : _submit,
            ),
          ],
        ),
      ),
    );
  }
}
