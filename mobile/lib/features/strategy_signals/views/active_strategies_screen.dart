import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/motion.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../strategy_lab/models/custom_strategy_models.dart';
import '../models/strategy_signals_failure.dart';
import '../models/strategy_signals_models.dart';
import '../view_models/strategy_activations_view_model.dart';
import '../widgets/activate_sheet.dart' show kActivationNameMax;
import '../widgets/live_activation_section.dart';
import '../widgets/strategy_signals_text.dart';

/// مدة "تراجع" بعد الحذف
const Duration kActivationUndoWindow = Duration(seconds: 5);

/// MOBILE-07: «استراتيجياتي المفعّلة» - كل تفعيل: الاسم، الحالة + الإطار، مفتاح
/// الإيقاف المؤقّت، مفتاح الإشعارات، وقائمة (إعادة التسمية، حذف + تراجع).
class ActiveStrategiesScreen extends ConsumerWidget {
  const ActiveStrategiesScreen({super.key});

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    try {
      await ref.read(strategyActivationsProvider.notifier).refresh();
    } catch (error) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(
          content: Text(strategySignalsFailureFrom(error).isOffline ? l10n.ssRefreshOffline : l10n.ssRefreshFailed),
        ));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final activations = ref.watch(strategyActivationsProvider);

    final body = activations.when(
      skipLoadingOnRefresh: true,
      loading: () => LoadingRegion(
        child: ListView(
          padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, 0),
          children: [
            for (var i = 0; i < 3; i++) ...[
              if (i > 0) const SizedBox(height: AppSpacing.sm),
              const Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
            ],
          ],
        ),
      ),
      error: (error, _) => Center(
        child: SingleChildScrollView(
          padding: EdgeInsets.symmetric(horizontal: gutter),
          child: StrategySignalsFailureView(
            error: error,
            loadError: l10n.ssActiveLoadError,
            onRetry: () => ref.read(strategyActivationsProvider.notifier).refresh(),
          ),
        ),
      ),
      data: (list) => RefreshIndicator(
        onRefresh: () => _refresh(context, ref),
        color: context.colors.accent,
        child: CustomScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          slivers: [
            SliverPadding(
              padding: EdgeInsets.fromLTRB(gutter, 0, gutter, 0),
              sliver: SliverToBoxAdapter(
                child: Align(
                  alignment: AlignmentDirectional.centerStart,
                  child: Semantics(
                    hint: l10n.ssOpenSignalsHint,
                    child: AppButton.ghost(
                      key: const ValueKey('active-open-signals'),
                      label: l10n.ssMySignals,
                      icon: Icons.notifications_none_rounded,
                      trailingIcon: Icons.chevron_right_rounded,
                      compact: true,
                      onPressed: context.pushStrategySignals,
                    ),
                  ),
                ),
              ),
            ),
            if (list.isEmpty)
              SliverPadding(
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xl, gutter, 0),
                sliver: SliverToBoxAdapter(
                  child: EmptyState(
                    illustrated: true,
                    icon: Icons.tune_rounded,
                    title: l10n.ssActiveEmptyTitle,
                    message: l10n.ssActiveEmptyBody,
                  ),
                ),
              )
            else
              SliverPadding(
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, 0),
                sliver: SliverList.builder(
                  itemCount: list.length,
                  itemBuilder: (context, i) {
                    final a = list[i];
                    return Padding(
                      key: ValueKey(a.id),
                      padding: EdgeInsets.only(top: i == 0 ? 0 : AppSpacing.sm),
                      child: FadeRise(index: i, child: ActivationCard(activation: a)),
                    );
                  },
                ),
              ),
            const SliverToBoxAdapter(child: SizedBox(height: AppSpacing.xxl)),
          ],
        ),
      ),
    );

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.ssMyActive, back: const PageBackButton()),
            Expanded(child: body),
          ],
        ),
      ),
    );
  }
}

enum _CardAction { rename, delete }

/// كرت تفعيل واحد
class ActivationCard extends ConsumerWidget {
  const ActivationCard({super.key, required this.activation});

  final StrategyActivation activation;

  Future<void> _rename(BuildContext context, WidgetRef ref) async {
    final name = await showDialog<String>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (context) => _RenameDialog(initial: activation.name ?? ''),
    );
    if (name == null || !context.mounted || name.trim() == (activation.name ?? '')) return;
    await changeActivation(context, () => ref.read(strategyActivationsProvider.notifier).rename(activation.id, name));
  }

  Future<void> _delete(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    final notifier = ref.read(strategyActivationsProvider.notifier);
    final StrategyActivation? removed;
    try {
      removed = await notifier.remove(activation.id);
    } catch (error) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(strategySignalsFailureText(l10n, error, LiveAction.change))));
      return;
    }
    if (removed == null) return;
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(
        duration: kActivationUndoWindow,
        content: Text(l10n.ssDeleted),
        action: SnackBarAction(
          label: l10n.undo,
          onPressed: () async {
            try {
              await notifier.restore(removed!);
              messenger.showSnackBar(SnackBar(content: Text(l10n.ssRestored)));
            } catch (error) {
              final failure = strategySignalsFailureFrom(error);
              final text = failure.kind == StrategySignalsFailureKind.generic
                  ? l10n.ssRestoreFailed
                  : strategySignalsFailureText(l10n, failure, LiveAction.activate);
              messenger.showSnackBar(SnackBar(content: Text(text)));
            }
          },
        ),
      ));
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final strategyName = liveStrategyName(l10n, ref, activation.strategyKey);
    final title = activation.name ?? strategyName;
    final notifier = ref.read(strategyActivationsProvider.notifier);
    return AppCard(
      padding: const EdgeInsets.fromLTRB(AppSpacing.md, AppSpacing.sm, AppSpacing.xxs, AppSpacing.xs),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: text.titleSmall),
                    if (activation.name != null) Text(strategyName, style: text.bodySmall!.copyWith(color: c.fg2)),
                    if (isCustomStrategyKey(activation.strategyKey))
                      Text(l10n.myStrategyLabel, style: text.labelSmall!.copyWith(color: c.fg3)),
                    const SizedBox(height: AppSpacing.xxs),
                    ActivationStatusLine(activation: activation),
                  ],
                ),
              ),
              PopupMenuButton<_CardAction>(
                key: ValueKey('activation-menu-${activation.id}'),
                tooltip: l10n.ssMoreOptions,
                icon: Icon(Icons.more_vert_rounded, color: c.fg2),
                onSelected: (action) => switch (action) {
                  _CardAction.rename => _rename(context, ref),
                  _CardAction.delete => _delete(context, ref),
                },
                itemBuilder: (context) => [
                  PopupMenuItem(value: _CardAction.rename, child: Text(l10n.ssRename)),
                  PopupMenuItem(value: _CardAction.delete, child: Text(l10n.ssDelete)),
                ],
              ),
            ],
          ),
          Padding(
            padding: const EdgeInsetsDirectional.only(end: AppSpacing.sm),
            child: Column(
              children: [
                SwitchListTile(
                  key: ValueKey('activation-active-${activation.id}'),
                  contentPadding: EdgeInsets.zero,
                  title: Text(l10n.ssReceiveSwitch),
                  subtitle: activation.isActive ? null : Text(l10n.ssPausedHelp),
                  value: activation.isActive,
                  onChanged: (on) => changeActivation(
                    context,
                    () => notifier.setActive(activation.id, on),
                    done: on ? l10n.ssResumedDone : l10n.ssPausedDone,
                  ),
                ),
                SwitchListTile(
                  key: ValueKey('activation-notify-${activation.id}'),
                  contentPadding: EdgeInsets.zero,
                  title: Text(l10n.ssNotifySwitch),
                  value: activation.notify,
                  onChanged: (on) => changeActivation(context, () => notifier.setNotify(activation.id, on)),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _RenameDialog extends StatefulWidget {
  const _RenameDialog({required this.initial});

  final String initial;

  @override
  State<_RenameDialog> createState() => _RenameDialogState();
}

class _RenameDialogState extends State<_RenameDialog> {
  late final TextEditingController _controller = TextEditingController(text: widget.initial);

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final tooLong = _controller.text.trim().length > kActivationNameMax;
    return AlertDialog(
      title: Text(l10n.ssRename),
      content: TextField(
        key: const ValueKey('rename-field'),
        controller: _controller,
        autofocus: true,
        decoration: InputDecoration(
          labelText: l10n.ssSheetName,
          helperText: tooLong ? null : l10n.ssRenameHelp,
          helperMaxLines: 2,
          errorText: tooLong ? l10n.ssNameTooLong : null,
        ),
        onChanged: (_) => setState(() {}),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.of(context).pop(), child: Text(l10n.cancel)),
        TextButton(
          key: const ValueKey('rename-save'),
          onPressed: tooLong ? null : () => Navigator.of(context).pop(_controller.text),
          child: Text(l10n.save),
        ),
      ],
    );
  }
}
