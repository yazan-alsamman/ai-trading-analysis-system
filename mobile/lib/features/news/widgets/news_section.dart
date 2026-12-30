import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/motion.dart';
import '../../../l10n/app_localizations.dart';
import '../../../core/database/cache_support.dart';
import '../../markets/widgets/saved_data_status.dart';
import '../data/caching_news_repository.dart';
import '../data/news_repository.dart';
import '../models/news_models.dart';
import '../view_models/news_view_models.dart';
import 'news_card.dart';

/// قسم News بتبويب Community: سطر مزاج السوق (24 ساعة) وتحتو الأخبار.
/// سحب للتحديث، وتحميل / فاضي / خطأ.
///
/// N1 (الأداء): القائمة `ListView.builder` (البطاقات يلي عالشاشة بس بتنبنى،
/// مش كل الصفحات المحمّلة)، المزاج بـ widget لحاله (ما بيعيد بناء القائمة)،
/// والقائمة ما بتستنّى المزاج.
class NewsSection extends ConsumerWidget {
  const NewsSection({super.key});

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    try {
      await ref.read(newsViewModelProvider.notifier).refresh();
    } catch (error) {
      if (!context.mounted) return;
      final l10n = AppLocalizations.of(context)!;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        // H5b: بدون اتصال الأخبار المحفوظة بتضل، وبتتحدّث لحالها لما يرجع الاتصال
        ..showSnackBar(SnackBar(
          content: Text(error is NoSavedDataException ? l10n.newsRefreshOffline : l10n.newsLoadError),
        ));
    }
  }

  Future<void> _loadMore(BuildContext context, WidgetRef ref) async {
    try {
      await ref.read(newsViewModelProvider.notifier).loadMore();
    } catch (error) {
      if (!context.mounted) return;
      final l10n = AppLocalizations.of(context)!;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(
          content: Text(switch (error) {
            ApiException(isOffline: true) => l10n.newsRefreshOffline,
            ApiException() => apiErrorText(l10n, error),
            _ => l10n.newsLoadError,
          }),
        ));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final feed = ref.watch(newsViewModelProvider);
    // H5b + N1: الشارة حسب اللغة يلي خدمت القائمة (`en` بعد الرجوع للإنجليزي)
    final language = feed.valueOrNull?.language ?? Localizations.localeOf(context).languageCode;
    final savedAt = ref.watch(newsSavedAtProvider(CachingNewsRepository.articlesKey(language)));
    final padding = EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl);
    final filtered = ref.watch(newsSourceFilterProvider) != null;
    // المصدر المختار ما عاد مفعّل (أو ما عاد موجود) → كل المصادر
    ref.listen(newsSourcesProvider, (_, next) {
      final selected = ref.read(newsSourceFilterProvider);
      final options = next.valueOrNull;
      if (selected != null && options != null && !options.any((o) => o.key == selected)) {
        ref.read(newsSourceFilterProvider.notifier).state = null;
      }
    });

    Widget refreshable(Widget list) => RefreshIndicator(
          color: context.colors.accent,
          onRefresh: () => _refresh(context, ref),
          child: list,
        );

    // حالات قصيرة (تحميل / خطأ / فاضي): عناصر قليلة ثابتة
    Widget scroll(List<Widget> children) => refreshable(ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: padding,
          children: children,
        ));

    return feed.when(
      skipLoadingOnRefresh: true,
      loading: () => scroll([
        const NewsSourceChips(),
        const LoadingRegion(child: Skeleton(height: AppSpacing.huge, radius: AppRadii.card)),
        for (var i = 0; i < 3; i++) ...[
          const SizedBox(height: AppSpacing.md),
          const Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card),
        ],
      ]),
      // H5b: بدون اتصال وما في أخبار محفوظة → السبب (بتتحمّل لحالها لما يرجع الاتصال)
      error: (error, __) => scroll([
        const NewsSourceChips(),
        if (error is NoSavedDataException)
          EmptyState(
            illustrated: true,
            icon: Icons.cloud_off_outlined,
            title: l10n.offlineBannerTitle,
            message: l10n.newsOfflineNoCache,
          )
        else
          ErrorState(
            message: l10n.newsLoadError,
            onRetry: () {
              ref.invalidate(newsViewModelProvider);
              ref.invalidate(newsMoodProvider);
              ref.invalidate(newsSourcesProvider);
            },
          ),
      ]),
      data: (data) {
        if (data.articles.isEmpty) {
          return scroll([
            const NewsSourceChips(),
            SavedDataStatus(updatedAt: savedAt),
            filtered
                ? EmptyState(icon: Icons.newspaper_rounded, title: l10n.newsEmpty, message: l10n.newsSourceEmpty)
                : EmptyState(icon: Icons.newspaper_rounded, title: l10n.newsEmpty, message: l10n.newsEmptyBody),
          ]);
        }
        final articles = data.articles;
        // [0] = "Last updated" + المزاج، بعدين البطاقات، وآخر شي "Show more"
        final count = 1 + articles.length + (data.hasMore ? 1 : 0);
        return refreshable(ListView.builder(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: padding,
          itemCount: count,
          // البطاقة بتنعرف بمعرّفها (صفحة جديدة أو عدد تعليقات ما بيبني الباقي من جديد)
          findChildIndexCallback: (key) {
            if (key is! ValueKey<String>) return null;
            final index = articles.indexWhere((a) => a.id == key.value);
            return index < 0 ? null : index + 1;
          },
          itemBuilder: (context, index) {
            if (index == 0) {
              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const NewsSourceChips(),
                  // H5b: أخبار محفوظة (بدون اتصال / المصدر فشل) → الشارة + "Last updated"
                  SavedDataStatus(updatedAt: savedAt),
                  const _Mood(),
                ],
              );
            }
            final i = index - 1;
            if (i < articles.length) {
              final article = articles[i];
              return Padding(
                key: ValueKey<String>(article.id),
                padding: const EdgeInsets.only(top: AppSpacing.md),
                child: FadeRise(
                  index: i,
                  child: NewsCard(
                    article: article,
                    onTap: () => context.pushNewsDetail(article.id),
                  ),
                ),
              );
            }
            // R6a-news: الصفحة الجاية بضغطة (ما في تحميل تلقائي ولا polling)
            return Padding(
              padding: const EdgeInsets.only(top: AppSpacing.md),
              child: _ShowMore(onLoad: () => _loadMore(context, ref)),
            );
          },
        ));
      },
    );
  }
}

/// شرائح فلتر المصدر: "All sources" + مصدر لكل مصدر مفعّل (الاسم كما رجع من
/// الخادم). نفس شكل فلاتر الإشعارات (سكرول أفقي حتى بالخط الكبير). المصادر
/// لسّا عم تتحمّل، فشلت، أو مصدر واحد بس → ولا شي.
class NewsSourceChips extends ConsumerWidget {
  const NewsSourceChips({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final sources = ref.watch(newsSourcesProvider).valueOrNull ?? const <NewsSourceOption>[];
    final selected = ref.watch(newsSourceFilterProvider);
    if (sources.length < 2 && selected == null) return const SizedBox.shrink();
    final options = <(String?, String)>[
      (null, l10n.newsAllSources),
      for (final s in sources) (s.key, s.name),
    ];
    void select(String? key) {
      if (selected == key) return;
      AppHaptics.selection();
      ref.read(newsSourceFilterProvider.notifier).state = key;
    }

    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.xs),
      child: Semantics(
        container: true,
        label: l10n.newsSourcesFilter,
        child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          clipBehavior: Clip.none,
          child: Row(
            children: [
              for (final (i, (key, label)) in options.indexed) ...[
                if (i > 0) const SizedBox(width: AppSpacing.xs),
                ChoiceChip(
                  key: ValueKey<String>('news-source-${key ?? '*'}'),
                  label: Text(label),
                  selected: selected == key,
                  showCheckmark: false,
                  materialTapTargetSize: MaterialTapTargetSize.padded,
                  onSelected: (_) => select(key),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// "Show more news": طلب واحد بالمرة (الزر بيتعطّل ويبيّن تحميل لحد ما يخلص)
class _ShowMore extends StatefulWidget {
  const _ShowMore({required this.onLoad});

  final Future<void> Function() onLoad;

  @override
  State<_ShowMore> createState() => _ShowMoreState();
}

class _ShowMoreState extends State<_ShowMore> {
  bool _busy = false;

  Future<void> _load() async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      await widget.onLoad();
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => AppButton.ghost(
        label: AppLocalizations.of(context)!.newsShowMore,
        icon: Icons.expand_more_rounded,
        expand: true,
        loading: _busy,
        onPressed: _load,
      );
}

/// سطر المزاج (لحاله: وصوله ما بيعيد بناء القائمة). لسّا عم يتحمّل أو فشل →
/// ولا شي (الأخبار بتضل).
class _Mood extends ConsumerWidget {
  const _Mood();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final mood = ref.watch(newsMoodProvider).valueOrNull;
    if (mood == null) return const SizedBox.shrink();
    return MoodLine(mood: mood);
  }
}

/// مزاج السوق بسطر واحد: "Market mood · 24h  Mixed · 2 positive, 1 neutral,
/// 1 negative". بدون شارة مصدر (U2/U3: الأخبار حقيقية دايمًا).
class MoodLine extends StatelessWidget {
  const MoodLine({super.key, required this.mood});

  final MarketMood mood;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final leaning = switch (mood.leaning) {
      Sentiment.positive => l10n.moodPositive,
      Sentiment.negative => l10n.moodNegative,
      Sentiment.neutral => l10n.moodMixed,
      null => l10n.moodNone,
    };
    final u = UnitText(l10n);
    final counts = l10n.moodCounts('${mood.positive}', '${mood.neutral}', '${mood.negative}');
    // Y2: 24 ساعة صفر → الخادم انطلب بـ 7 أيام ("Last 7 days")؛ والـ 7 أيام صفر
    // كمان → "No gold news right now" بدل الأعداد (ولا مرة 0 / 0 / 0)
    final empty = mood.scored == 0;
    final title = switch (mood.window) {
      MoodWindow.day => l10n.moodTitle,
      MoodWindow.week => l10n.moodTitleWindow(l10n.moodLastPeriod(u.days(7))),
    };

    return Semantics(
      container: true,
      label: empty
          ? '${l10n.moodNoGoldNews}.'
          : stripBidiIsolates([
              '$title: $leaning.',
              '$counts.',
            ].join(' ')),
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: c.card,
          borderRadius: AppRadii.card,
          border: Border.all(color: c.hairline),
        ),
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.sm),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Icon(Icons.auto_awesome_rounded, size: AppSizes.iconMd, color: c.forecast),
              ),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: empty
                    ? Text(l10n.moodNoGoldNews, style: text.bodyMedium!.copyWith(color: c.fg2))
                    : Text.rich(
                        TextSpan(children: [
                          TextSpan(text: '$title  ', style: text.bodySmall),
                          TextSpan(text: leaning, style: text.titleSmall),
                          TextSpan(text: ' · $counts', style: text.bodyMedium!.copyWith(color: c.fg2)),
                        ]),
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
