import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/network_status.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/models/market_models.dart';
import '../models/strategy_signals_failure.dart';
import '../models/strategy_signals_models.dart';
import '../view_models/strategy_activations_view_model.dart';
import 'activate_sheet.dart';
import 'strategy_signals_text.dart';

/// MOBILE-07: قسم "الإشارات الحية" بالمختبر للإعداد المعروض (الاستراتيجية +
/// الإعدادات + الإطار، على الذهب): "التفعيل على هذا الرسم البياني"، أو الحالة
/// مع مفتاح الإيقاف والإشعارات. وتحته رابطين: استراتيجياتي المفعّلة / إشاراتها.
class LiveActivationSection extends ConsumerWidget {
  const LiveActivationSection({
    super.key,
    required this.strategyKey,
    required this.strategyName,
    required this.instrumentId,
    required this.timeframe,
    this.params = const {},
    this.enabled = true,
  });

  final String strategyKey;
  final String strategyName;
  final String instrumentId;
  final Timeframe timeframe;

  /// الإعدادات يلي بيبعتها المختبر (المخصّصة: `{}`)
  final Map<String, num> params;

  /// false = الإعدادات فيها خطأ (ما في تفعيل لحد ما تتصلّح)
  final bool enabled;

  ActivationQuery get _query => (strategyKey: strategyKey, instrumentId: instrumentId, timeframe: timeframe, params: params);

  Future<void> _activate(BuildContext context) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    final created = await showActivateSheet(
      context,
      strategyKey: strategyKey,
      strategyName: strategyName,
      instrumentId: instrumentId,
      timeframe: timeframe,
      params: params,
    );
    if (created == null) return;
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(l10n.ssActivated)));
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final activations = ref.watch(strategyActivationsProvider);
    final Widget body;
    if (activations.valueOrNull case final list?) {
      final match = activationFor(list, _query);
      body = match == null ? _inactive(context, ref) : _ActiveControls(activation: match);
    } else if (activations.hasError && !activations.isLoading) {
      body = _LoadProblem(error: activations.error!);
    } else {
      body = const LoadingRegion(child: Skeleton(height: AppSpacing.huge, radius: AppRadii.card));
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AppCard(child: body),
        const SizedBox(height: AppSpacing.xxs),
        Wrap(
          spacing: AppSpacing.xs,
          children: [
            Semantics(
              hint: l10n.ssOpenActiveHint,
              child: AppButton.ghost(
                key: const ValueKey('open-active-strategies'),
                label: l10n.ssMyActive,
                icon: Icons.tune_rounded,
                trailingIcon: Icons.chevron_right_rounded,
                compact: true,
                onPressed: context.pushActiveStrategies,
              ),
            ),
            Semantics(
              hint: l10n.ssOpenSignalsHint,
              child: AppButton.ghost(
                key: const ValueKey('open-strategy-signals'),
                label: l10n.ssMySignals,
                icon: Icons.notifications_none_rounded,
                trailingIcon: Icons.chevron_right_rounded,
                compact: true,
                onPressed: () => context.pushStrategySignals(),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _inactive(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(l10n.ssActivateIntro, style: context.textTheme.bodyMedium),
        const SizedBox(height: AppSpacing.sm),
        AppButton.secondary(
          key: const ValueKey('activate-on-chart'),
          label: l10n.ssActivate,
          icon: Icons.notifications_active_outlined,
          expand: true,
          onPressed: enabled && !offline ? () => _activate(context) : null,
        ),
        if (offline) ...[
          const SizedBox(height: AppSpacing.xs),
          Text(l10n.ssSheetOffline, style: context.textTheme.bodySmall),
        ],
      ],
    );
  }
}

/// القائمة ما انحمّلت: سطر هادي + "حاول مجددًا" (503 / offline بلا أحمر)
class _LoadProblem extends ConsumerWidget {
  const _LoadProblem({required this.error});

  final Object error;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final failure = strategySignalsFailureFrom(error);
    final text = switch (failure.kind) {
      StrategySignalsFailureKind.unavailable => l10n.ssUnavailableTitle,
      StrategySignalsFailureKind.generic => l10n.ssActiveLoadError,
      _ => strategySignalsFailureText(l10n, failure, LiveAction.load),
    };
    return Row(
      children: [
        Expanded(child: Text(text, style: context.textTheme.bodyMedium)),
        if (failure.canRetry)
          AppButton.ghost(
            label: l10n.tryAgain,
            compact: true,
            onPressed: () => ref.read(strategyActivationsProvider.notifier).refresh(),
          ),
      ],
    );
  }
}

/// الإعداد مفعّل: الحالة + الإطار، مفتاح "استلام الإشارات الحية" (إيقاف مؤقّت)
/// ومفتاح الإشعارات. الفشل = snackbar والقيمة بترجع.
class _ActiveControls extends ConsumerWidget {
  const _ActiveControls({required this.activation});

  final StrategyActivation activation;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final active = activation.isActive;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        ActivationStatusLine(activation: activation),
        SwitchListTile(
          key: const ValueKey('lab-activation-active'),
          contentPadding: EdgeInsets.zero,
          title: Text(l10n.ssReceiveSwitch),
          subtitle: active ? null : Text(l10n.ssPausedHelp),
          value: active,
          onChanged: (on) => changeActivation(
            context,
            () => ref.read(strategyActivationsProvider.notifier).setActive(activation.id, on),
            done: on ? l10n.ssResumedDone : l10n.ssPausedDone,
          ),
        ),
        SwitchListTile(
          key: const ValueKey('lab-activation-notify'),
          contentPadding: EdgeInsets.zero,
          title: Text(l10n.ssNotifySwitch),
          subtitle: Text(l10n.ssNotifyHelp, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
          value: activation.notify,
          onChanged: (on) => changeActivation(
            context,
            () => ref.read(strategyActivationsProvider.notifier).setNotify(activation.id, on),
          ),
        ),
      ],
    );
  }
}

/// "● مفعّلة · 1h" / "‖ متوقفة مؤقتًا · 1h" (أيقونة + كلمة، أبدًا اللون لحالو؛
/// الإطار بخط الأرقام لحالو)
class ActivationStatusLine extends StatelessWidget {
  const ActivationStatusLine({super.key, required this.activation});

  final StrategyActivation activation;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final active = activation.isActive;
    final color = active ? c.up : c.fg2;
    final status = active ? l10n.ssStatusActive : l10n.ssStatusPaused;
    final tf = activation.timeframe?.label ?? activation.timeframeRaw;
    return Semantics(
      container: true,
      label: '$status, ${l10n.timeframe} $tf',
      excludeSemantics: true,
      // Wrap: بالخط الكبير الإطار بينزل لسطر تاني بدل ما يطلع برّا
      child: Wrap(
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: AppSpacing.xxs,
        children: [
          Icon(active ? Icons.check_circle_rounded : Icons.pause_circle_outline_rounded, size: AppSizes.iconSm, color: color),
          Text(status, style: context.textTheme.labelMedium!.copyWith(color: color)),
          Text(kPhraseSeparator.trim(), style: context.textTheme.labelMedium!.copyWith(color: c.fg3)),
          Text(tf, style: context.type.numSmall.copyWith(color: c.fg2), textDirection: TextDirection.ltr),
        ],
      ),
    );
  }
}

/// تغيير واحد (إيقاف / إشعارات / اسم): بيبعت، وبيعرض [done] إذا نجح أو نص الفشل
Future<void> changeActivation(BuildContext context, Future<Object?> Function() run, {String? done}) async {
  final l10n = AppLocalizations.of(context)!;
  final messenger = ScaffoldMessenger.of(context);
  try {
    final result = await run();
    if (result == null || done == null) return;
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(done)));
  } catch (error) {
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(strategySignalsFailureText(l10n, error, LiveAction.change))));
  }
}
