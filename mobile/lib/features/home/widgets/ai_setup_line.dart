import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../l10n/app_localizations.dart';
import '../../signals/view_models/ai_setups_view_model.dart';
import '../../signals/widgets/ai_setup_widgets.dart';

/// G2: سطر الـ AI setup بالـ Home - بس لما في setup حالي (ARMED / ACTIVE، نفس
/// مصدر "Current setup" بتبويب Signals: [currentAiSetupProvider]). ولا setup =
/// ولا شي أبدًا (ولا سطر فاضي ولا مسافة: المسافة فوقه جزء منه).
///
/// ما بيعتمد على زر المتابعة: الـ store بيتقرا بلا متابعة (إشعارات `ai_setup`
/// + topic `ai_setups` الحي). الخادم بيبعت ARMED للمتابعين بس، فبلا متابعة
/// السطر بيطلع بس إذا وصل الـ setup من الـ topic الحي.
///
/// شكل مخرجات النموذج (بنفسجي): أيقونة + "AI setup: Buy gold" + شارة الحالة +
/// "View". الضغط = تفاصيل الـ setup (جوّا تبويب Home). عقدة وحدة للقارئ الصوتي.
class AiSetupLine extends ConsumerWidget {
  const AiSetupLine({super.key, required this.symbol, this.topSpacing = AppSpacing.sm});

  final String symbol;
  final double topSpacing;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (!ref.watch(aiSetupsAvailableProvider(symbol))) return const SizedBox.shrink();
    // الاشتراك الحي بـ `ai_setups` بس لما الـ Home ظاهر (متل شاشة الأداة قبل)
    if (TickerMode.valuesOf(context).enabled) ref.watch(aiSetupsLiveProvider(symbol));
    final setup = ref.watch(currentAiSetupProvider(symbol));
    if (setup == null) return const SizedBox.shrink();

    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final title = switch (setup.direction) {
      SignalDirection.long => l10n.aiSetupLineBuy,
      SignalDirection.short => l10n.aiSetupLineSell,
      SignalDirection.neutral => l10n.aiSetupBadge,
    };
    final state = aiStateLabel(l10n, setup.state, setup.stateRaw);
    void open() {
      AppHaptics.selection();
      context.pushAiSetup(setup.setupId);
    }

    return Padding(
      padding: EdgeInsets.only(top: topSpacing),
      child: Semantics(
        container: true,
        button: true,
        label: [title, if (state.isNotEmpty) state, l10n.aiSetupLineView].join(', '),
        hint: l10n.aiSetupOpenHint,
        onTap: open,
        excludeSemantics: true,
        child: Material(
          color: c.forecastSoft,
          shape: const RoundedRectangleBorder(borderRadius: AppRadii.card),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: open,
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: AppSizes.minTap),
              child: Padding(
                padding: const EdgeInsetsDirectional.fromSTEB(AppSpacing.md, AppSpacing.xs, AppSpacing.xs, AppSpacing.xs),
                child: Row(
                  children: [
                    Icon(Icons.auto_awesome_outlined, size: AppSizes.iconMd, color: c.forecast),
                    const SizedBox(width: AppSpacing.sm),
                    Expanded(
                      child: Wrap(
                        spacing: AppSpacing.xs,
                        runSpacing: AppSpacing.xxs,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Text(title, style: context.textTheme.titleSmall!.copyWith(color: c.fg)),
                          AiStateBadge(state: setup.state, raw: setup.stateRaw),
                        ],
                      ),
                    ),
                    const SizedBox(width: AppSpacing.xs),
                    Text(l10n.aiSetupLineView, style: context.textTheme.labelLarge!.copyWith(color: c.forecast)),
                    Icon(Icons.chevron_right_rounded, color: c.forecast),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
