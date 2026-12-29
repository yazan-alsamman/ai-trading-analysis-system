import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../../strategy_lab/widgets/strategy_lab_widgets.dart';
import '../models/recommendations_failure.dart';
import '../view_models/recommendations_providers.dart';
import 'recommendation_card.dart';
import 'recommendations_text.dart';

/// MOBILE-08: قسم «مقترحات لك» بتبويب Signals (بعد قسم الـ AI setups): أعلى
/// [previewCount] اقتراحات (كروت مختصرة) + "عرض الكل". فاضي / تحميل / خطأ = صف
/// صغير واحد بنفس شكل روابط التبويب (مش كرت كبير): الفاضي بيفتح الشاشة الكاملة
/// (فيها الشرح)، والخطأ فيه «إعادة المحاولة» لما في معنى.
class RecommendationsSection extends ConsumerWidget {
  const RecommendationsSection({super.key});

  /// كم كرت بالتبويب
  static const int previewCount = 3;

  /// السحب للتحديث بالتبويب (الفشل بيضل بالقسم)
  static Future<void> refresh(WidgetRef ref) =>
      ref.refresh(recommendationsProvider.future).then<void>((_) {}, onError: (Object _) {});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final items = ref.watch(recommendationsProvider);

    return items.when(
      skipLoadingOnRefresh: true,
      loading: () => const RecommendationsCompactRow.loading(),
      error: (error, _) => RecommendationsCompactRow.error(error: error, onRetry: () => ref.invalidate(recommendationsProvider)),
      data: (list) {
        if (list.isEmpty) return const RecommendationsCompactRow.empty();
        return Column(
          key: const ValueKey('reco-section'),
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            LabSectionTitle(l10n.recoTitle),
            for (final (i, item) in list.take(previewCount).indexed) ...[
              if (i > 0) const SizedBox(height: AppSpacing.sm),
              RecommendationCard(key: ValueKey('reco-${item.id}'), item: item, compact: true),
            ],
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: AppButton.ghost(
                key: const ValueKey('reco-see-all'),
                label: l10n.recoSeeAll('${list.length}'),
                trailingIcon: Icons.chevron_right_rounded,
                compact: true,
                onPressed: context.pushRecommendations,
              ),
            ),
          ],
        );
      },
    );
  }
}

enum _RowKind { empty, loading, error }

/// صف «مقترحات لك» الصغير (نفس بنية `CoachLink`: أيقونة، عنوان، تلميح بسطر،
/// سهم). التحميل = نفس الصف بالضبط بس النصوص مخفية تحت skeleton (نفس الطول).
class RecommendationsCompactRow extends ConsumerWidget {
  const RecommendationsCompactRow.empty({super.key})
      : _kind = _RowKind.empty,
        error = null,
        onRetry = null;

  const RecommendationsCompactRow.loading({super.key})
      : _kind = _RowKind.loading,
        error = null,
        onRetry = null;

  const RecommendationsCompactRow.error({super.key, required Object this.error, required VoidCallback this.onRetry})
      : _kind = _RowKind.error;

  final _RowKind _kind;
  final Object? error;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return switch (_kind) {
      _RowKind.empty => _Shell(
          key: const ValueKey('reco-compact-empty'),
          onTap: context.pushRecommendations,
          semanticLabel: l10n.recoNoneOpen,
          icon: Icon(Icons.lightbulb_outline_rounded, size: AppSizes.iconMd, color: c.accent),
          title: l10n.recoNoneTitle,
          hint: switch (ref.watch(recoFollowOnProvider)) {
            false => l10n.recoNoneHintFollowOff,
            true => l10n.recoNoneHintFollowOn,
            null => l10n.recoNoneHintGeneric,
          },
          trailing: Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3),
        ),
      _RowKind.loading => LoadingRegion(
          child: _Shell(
            key: const ValueKey('reco-compact-loading'),
            loading: true,
            icon: Icon(Icons.lightbulb_outline_rounded, size: AppSizes.iconMd, color: c.accent),
            title: l10n.recoNoneTitle,
            hint: l10n.recoNoneHintGeneric,
            trailing: Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3),
          ),
        ),
      _RowKind.error => _errorRow(context, l10n),
    };
  }

  Widget _errorRow(BuildContext context, AppLocalizations l10n) {
    final c = context.colors;
    final failure = recommendationsFailureFrom(error!);
    // بلا اتصال و503 هاديين (ولا مرة أحمر)
    final (IconData icon, Color color) = switch (failure.kind) {
      RecommendationsFailureKind.offline => (Icons.cloud_off_outlined, c.fg3),
      RecommendationsFailureKind.unavailable => (Icons.pause_circle_outline_rounded, c.fg3),
      _ => (Icons.error_outline_rounded, c.danger),
    };
    final unavailable = failure.kind == RecommendationsFailureKind.unavailable;
    return Semantics(
      liveRegion: true,
      child: _Shell(
        key: const ValueKey('reco-compact-error'),
        icon: Icon(icon, size: AppSizes.iconMd, color: color),
        title: unavailable ? l10n.recoUnavailableTitle : l10n.recoTitle,
        hint: recommendationsFailureText(l10n, failure, loadError: l10n.recoLoadError),
        // تحت النص (مش بآخر الصف): «إعادة المحاولة» بتوسع بالخط الكبير
        below: failure.canRetry
            ? AppButton.ghost(key: const ValueKey('reco-retry'), label: l10n.recoRetry, compact: true, onPressed: onRetry)
            : null,
      ),
    );
  }
}

class _Shell extends StatelessWidget {
  const _Shell({
    super.key,
    required this.icon,
    required this.title,
    required this.hint,
    this.trailing,
    this.below,
    this.onTap,
    this.semanticLabel,
    this.loading = false,
  });

  final Widget icon;
  final String title;
  final String hint;
  final Widget? trailing;
  final Widget? below;
  final VoidCallback? onTap;
  final String? semanticLabel;
  final bool loading;

  // التلميح قصير (سطر واحد بالخط العادي)، وبالخط الكبير بيلفّ (ما منقصّ نص)
  /// بالتحميل: النص موجود (نفس الطول) بس مخفي، وفوقه skeleton
  Widget _masked(Widget child) => loading
      ? Stack(children: [Opacity(opacity: 0, child: child), const Positioned.fill(child: Skeleton())])
      : child;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final row = Row(
      children: [
        ExcludeSemantics(child: _masked(icon)),
        const SizedBox(width: AppSpacing.sm),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _masked(Text(title, style: context.textTheme.titleSmall)),
              _masked(Text(hint, style: context.textTheme.bodySmall!.copyWith(color: c.fg2))),
              if (below case final b?) b,
            ],
          ),
        ),
        if (trailing case final t?) ExcludeSemantics(excluding: onTap != null || loading, child: _masked(t)),
      ],
    );
    return AppCard(
      onTap: loading ? null : onTap,
      semanticLabel: semanticLabel,
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: loading ? ExcludeSemantics(child: row) : row,
    );
  }
}

/// الحالة الفاضية بالشاشة الكاملة: النص حسب الحالة الحقيقية. المتابعة مطفية =
/// شغّلها؛ شغّالة = ما في فرص هلق وبتظهر لما تجهز. التفعيل بينذكر (مع زر المختبر)
/// بس لما منعرف إنو ما في استراتيجية مفعّلة.
class RecommendationsEmptyCard extends ConsumerWidget {
  const RecommendationsEmptyCard({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final followOn = ref.watch(recoFollowOnProvider);
    final noStrategy = ref.watch(recoHasActiveStrategyProvider) == false;
    // مش معروف = بلا جملة (كرت الشرح فوق بيقول من وين بتجي المقترحات، ما منكرّره)
    final body = switch (followOn) {
      false => l10n.recoEmptyFollowOff(l10n.aiFollowGold, l10n.navSignals),
      true => l10n.recoEmptyFollowOn,
      null => null,
    };
    return AppCard(
      key: const ValueKey('reco-empty'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ExcludeSemantics(child: Icon(Icons.lightbulb_outline_rounded, size: AppSizes.iconMd, color: c.accent)),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(l10n.recoNoneTitle, style: context.textTheme.titleSmall),
                    if (body != null) ...[
                      const SizedBox(height: AppSpacing.xxs),
                      Text(body, key: const ValueKey('reco-empty-body'), style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                    ],
                    if (noStrategy) ...[
                      const SizedBox(height: AppSpacing.xxs),
                      Text(
                        l10n.recoEmptyNoStrategy(l10n.ssActivate),
                        key: const ValueKey('reco-empty-strategy'),
                        style: context.textTheme.bodySmall!.copyWith(color: c.fg2),
                      ),
                    ],
                  ],
                ),
              ),
            ],
          ),
          if (noStrategy) ...[
            const SizedBox(height: AppSpacing.xs),
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: AppButton.ghost(
                key: const ValueKey('reco-empty-lab'),
                label: l10n.labOpen,
                trailingIcon: Icons.chevron_right_rounded,
                compact: true,
                onPressed: context.pushStrategyLab,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
