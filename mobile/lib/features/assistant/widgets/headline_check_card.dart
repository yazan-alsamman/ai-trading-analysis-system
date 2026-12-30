import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/format/text_direction.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../l10n/app_localizations.dart';
import '../models/headline_check.dart';
import '../view_models/headline_check_view_model.dart';

extension GoldImpactText on GoldImpact {
  String label(AppLocalizations l10n) => switch (this) {
        GoldImpact.positive => l10n.headlinePositive,
        GoldImpact.negative => l10n.headlineNegative,
        GoldImpact.neutral => l10n.headlineNeutral,
      };

  IconData get icon => switch (this) {
        GoldImpact.positive => Icons.north_east_rounded,
        GoldImpact.negative => Icons.south_east_rounded,
        GoldImpact.neutral => Icons.east_rounded,
      };
}

/// "أثر عنوان على الذهب" بتبويب Assistant: نفس إطار كرت تحليل الشارت، مدموج
/// (أيقونة + العنوان + الشرح). الضغط بيفتح [HeadlineCheckSheet]: لصق عنوان أو
/// أكثر (سطر لكل عنوان) → التصنيف لكل عنوان (الكلمة دايمًا، مش اللون لحاله) +
/// اسم النموذج + "تقدير من نموذج لغوي". الحدود من الخادم (32 عنوان، 1000 حرف)
/// قبل الإرسال: عدّاد + الزر بيتعطّل. 503 = الكرت بيختفي لباقي الجلسة. النص
/// الملصوق بالذاكرة بس (ما بينحفظ وما بينكتب بالسجل).
class HeadlineCheckCard extends ConsumerWidget {
  const HeadlineCheckCard({super.key});

  void _open(BuildContext context) {
    AppHaptics.light();
    showModalBottomSheet<void>(
      useRootNavigator: true,
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (_) => const HeadlineCheckSheet(),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (!ref.watch(headlineCheckAvailableProvider)) return const SizedBox.shrink();
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    return Semantics(
      button: true,
      container: true,
      label: '${l10n.headlineTitle}. ${l10n.headlineHint}',
      onTap: () => _open(context),
      excludeSemantics: true,
      child: Material(
        color: c.card,
        shape: RoundedRectangleBorder(borderRadius: AppRadii.heroCard, side: BorderSide(color: c.hairline)),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => _open(context),
          child: Padding(
            padding: const EdgeInsets.all(AppSpacing.md),
            child: Row(
              children: [
                Container(
                  width: AppSizes.minTap,
                  height: AppSizes.minTap,
                  decoration: BoxDecoration(color: c.forecastSoft, shape: BoxShape.circle),
                  child: Icon(Icons.newspaper_outlined, color: c.forecast, size: AppSizes.iconLg),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(l10n.headlineTitle, style: text.titleSmall),
                      const SizedBox(height: AppSpacing.xxs),
                      Text(l10n.headlineHint, style: text.bodySmall!.copyWith(color: c.fg2)),
                    ],
                  ),
                ),
                const SizedBox(width: AppSpacing.xs),
                Icon(Icons.chevron_right_rounded,
                    size: AppSizes.iconMd, color: c.fg3, textDirection: Directionality.of(context)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// نافذة فحص العناوين (من [HeadlineCheckCard]). لصق
/// عنوان أو أكثر (سطر لكل عنوان) → التصنيف لكل عنوان (الكلمة دايمًا، مش اللون
/// لحاله) + اسم النموذج + "تقدير من نموذج لغوي". الحدود من الخادم (32 عنوان،
/// 1000 حرف) قبل الإرسال: عدّاد + الزر بيتعطّل. 503 = الكرت بيختفي لباقي الجلسة.
/// النص الملصوق بالذاكرة بس (ما بينحفظ وما بينكتب بالسجل).
class HeadlineCheckSheet extends ConsumerStatefulWidget {
  const HeadlineCheckSheet({super.key});

  @override
  ConsumerState<HeadlineCheckSheet> createState() => _HeadlineCheckSheetState();
}

class _HeadlineCheckSheetState extends ConsumerState<HeadlineCheckSheet> {
  final _controller = TextEditingController();
  List<String> _headlines = const [];

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _changed(String value) => setState(() => _headlines = splitHeadlines(value));

  Future<void> _check() async {
    FocusScope.of(context).unfocus();
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    final navigator = Navigator.of(context);
    final available = await ref.read(headlineCheckViewModelProvider.notifier).check(_headlines);
    if (!available) {
      // 503: النافذة بتتسكّر والكرت بيختفي لباقي الجلسة
      if (mounted) navigator.pop();
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.headlineUnavailable)));
    }
  }

  void _clear() {
    _controller.clear();
    setState(() => _headlines = const []);
    ref.read(headlineCheckViewModelProvider.notifier).clear();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final state = ref.watch(headlineCheckViewModelProvider);
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    final issue = headlineInputIssue(_headlines);
    final issueText = switch (issue) {
      TooManyHeadlines() => l10n.headlineTooMany('${HeadlineLimits.maxHeadlines}'),
      HeadlineTooLong(:final line) => l10n.headlineTooLong('$line', '${HeadlineLimits.maxLength}'),
      null => null,
    };
    final canCheck = !offline && !state.busy && _headlines.isNotEmpty && issue == null;
    final result = state.result;
    final error = state.error;

    return SafeArea(
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(
          AppSpacing.gutter(context),
          0,
          AppSpacing.gutter(context),
          AppSpacing.md + MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                ExcludeSemantics(
                  child: Container(
                    width: AppSizes.minTap,
                    height: AppSizes.minTap,
                    decoration: BoxDecoration(color: c.forecastSoft, shape: BoxShape.circle),
                    child: Icon(Icons.newspaper_outlined, color: c.forecast, size: AppSizes.iconLg),
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Semantics(header: true, child: Text(l10n.headlineTitle, style: text.titleSmall)),
                      const SizedBox(height: AppSpacing.xxs),
                      Text(l10n.headlineHint, style: text.bodyMedium),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.md),
            AppTextField(
              controller: _controller,
              label: l10n.headlineFieldLabel,
              keyboardType: TextInputType.multiline,
              textInputAction: TextInputAction.newline,
              maxLines: 5,
              enabled: !state.busy,
              errorText: issueText,
              onChanged: _changed,
            ),
            const SizedBox(height: AppSpacing.xs),
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: Text(
                l10n.headlineCounter(
                  UnitText(l10n).iso('${_headlines.length}'),
                  UnitText(l10n).iso('${HeadlineLimits.maxHeadlines}'),
                ),
                style: context.type.numSmall.copyWith(color: issue is TooManyHeadlines ? c.danger : c.fg2),
              ),
            ),
            const SizedBox(height: AppSpacing.sm),
            AppButton(
              label: l10n.headlineCheck,
              icon: Icons.fact_check_outlined,
              expand: true,
              loading: state.busy,
              onPressed: canCheck ? _check : null,
            ),
            if (error != null) ...[
              const SizedBox(height: AppSpacing.sm),
              Semantics(
                liveRegion: true,
                child: Text(
                  apiErrorText(l10n, error),
                  style: text.bodySmall!.copyWith(color: c.danger),
                ),
              ),
            ],
            if (result != null) ...[
              const SizedBox(height: AppSpacing.md),
              Row(
                children: [
                  Expanded(
                    child: Semantics(header: true, child: Text(l10n.headlineResults, style: text.labelLarge)),
                  ),
                  AppButton.ghost(
                      label: l10n.headlineClear, icon: Icons.close_rounded, compact: true, onPressed: _clear),
                ],
              ),
              for (final verdict in result.verdicts) ...[
                const SizedBox(height: AppSpacing.xs),
                _VerdictRow(verdict: verdict),
              ],
              const SizedBox(height: AppSpacing.sm),
              Text(l10n.headlineModel(UnitText(l10n).iso(result.model)), style: text.bodySmall!.copyWith(color: c.fg2)),
              const SizedBox(height: AppSpacing.xxs),
              NotAdviceNotice(text: l10n.headlineModelNote),
            ],
          ],
        ),
      ),
    );
  }
}

/// عنوان + شارة الأثر (أيقونة + الكلمة، بلون قراءات النموذج)
class _VerdictRow extends StatelessWidget {
  const _VerdictRow({required this.verdict});

  final HeadlineVerdict verdict;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final label = verdict.impact.label(l10n);
    return Semantics(
      container: true,
      label: '$label. ${verdict.text}',
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: c.inset,
          borderRadius: AppRadii.card,
          border: Border.all(color: c.hairline),
        ),
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.sm),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              DecoratedBox(
                decoration: BoxDecoration(color: c.forecastSoft, borderRadius: AppRadii.badge),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(verdict.impact.icon, size: AppSizes.iconSm, color: c.forecast),
                      const SizedBox(width: AppSpacing.xxs),
                      Flexible(child: Text(label, style: text.labelMedium!.copyWith(color: c.forecast))),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: AppSpacing.xxs),
              Text(verdict.text,
                  style: text.bodyMedium, textDirection: textDirectionFor(verdict.text, Directionality.of(context))),
            ],
          ),
        ),
      ),
    );
  }
}
