import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/network_status.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/atmosphere.dart';
import '../../../core/widgets/brand_mark.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/low_data_suggestion.dart';
import '../../../core/widgets/round_icon_fab.dart';
import '../../../core/widgets/whole_word_title.dart';
import '../../../l10n/app_localizations.dart';
import '../../alerts/view_models/alerts_view_model.dart';
import '../../calendar/view_models/calendar_view_models.dart';
import '../../calendar/widgets/calendar_home_card.dart';
import '../../pre_release/view_models/pre_release_view_model.dart';
import '../../pre_release/widgets/pre_release_banner.dart';
import '../../volatility/view_models/volatility_view_models.dart';
import '../../volatility/widgets/expected_move_card.dart';
import '../../alerts/widgets/set_alert_sheet.dart';
import '../../markets/data/caching_market_data_repository.dart';
import '../../markets/data/market_providers.dart';
import '../../markets/models/market_models.dart';
import '../../markets/view_models/market_view_model.dart';
import '../../markets/widgets/gold_chart.dart';
import '../../markets/widgets/price_chart.dart';
import '../../notifications/view_models/notifications_view_model.dart';
import '../../paper/view_models/paper_view_models.dart';
import '../../paper/widgets/paper_order_ticket.dart';
import '../view_models/home_view_model.dart';
import '../widgets/ai_setup_line.dart';
import '../widgets/gold_header_card.dart';

/// G2 (قرار المستخدم 2026-12-13): التطبيق ذهب بس، فالـ Home هو شاشة الذهب.
/// من فوق لتحت بس: كرت الذهب (السعر + 24س + حالة السوق)، سطر الـ AI setup (بس
/// لما في setup حالي)، والرسم مفتوح مباشرة (نوع + مؤشرات + أطر + مستويات)
/// بياخد الارتفاع الباقي، وزر "Set alert" العائم. ما في شاشة أداة منفصلة.
/// MOBILE-CALENDAR: كرت التقويم الاقتصادي تحت الرسم مباشرة (الرسم ما بيصغر).
/// MOBILE-VOLATILITY: كرت "حركة الذهب المتوقعة اليوم" بين الرسم والتقويم.
/// MOBILE-PRE-RELEASE: تنبيه قبل خبر دولار قوي فوق الكرتين (مخفي = بلا مسافة).
/// تبويب أساسي: ما في سهم رجوع. السحب للتحديث بيعيد تحميل السعر والرسم.
class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  /// أقل ارتفاع للرسم الرئيسي (خط كبير / شاشة قصيرة: الصفحة بتنزل)
  static const double chartMinHeight = 240;

  /// المسافة بين الزرّين العائمين
  static const double fabGap = AppSpacing.sm;

  /// فراغ صغير بين آخر محتوى وأعلى الأزرار العائمة
  static const double fabClearance = AppSpacing.xs;

  /// مكان تحت المحتوى للأزرار العائمة (ارتفاعها + هامشها + فراغ + الحافة الآمنة):
  /// آخر كرت بيطلع كامل فوقها لما تنزل الصفحة، والرسم ما بيغطّي محوره زر
  static double fabReserve(BuildContext context) =>
      RoundIconFab.size + kFloatingActionButtonMargin + fabClearance + MediaQuery.paddingOf(context).bottom;

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    // H5a: بدون اتصال (والكاش شغّال) ما في شي يتحدّث - منقول ليش بدل ما نفشل
    if (ref.read(marketCacheEnabledProvider) && ref.read(networkStatusProvider) == NetworkStatus.offline) {
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(AppLocalizations.of(context)!.marketRefreshOffline)));
      return;
    }
    // كرت التقويم بيتحدّث مع السحب كمان (خطأه ما بيوقّف تحديث الذهب)
    ref.invalidate(calendarNextEventProvider);
    // كرت الحركة المتوقعة: اسأل الخادم (خطأه ما بيوقّف تحديث الذهب)
    ref.read(volatilityTodayProvider.notifier).refresh().ignore();
    refreshPreRelease(ref);
    try {
      await ref.read(homeGoldViewModelProvider.notifier).refresh();
    } catch (_) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(AppLocalizations.of(context)!.watchlistError)));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final gold = ref.watch(homeGoldViewModelProvider);
    final instrument = gold.valueOrNull;
    // R6a: التنبيهات على الخادم (بس لما الذهب محلول من الخادم)
    final alertsAvailable = instrument != null && ref.watch(alertsAvailableProvider(instrument.symbol));
    final bottomReserve = alertsAvailable ? fabReserve(context) : AppSpacing.lg;

    Widget padded(Widget child, {double top = 0}) => SliverPadding(
          padding: EdgeInsets.fromLTRB(gutter, top, gutter, 0),
          sliver: SliverToBoxAdapter(child: child),
        );

    final List<Widget> body = gold.when(
      skipLoadingOnRefresh: true,
      loading: () => [
        padded(const LoadingRegion(child: GoldHeaderSkeleton()), top: AppSpacing.xs),
        padded(
          const LoadingRegion(child: Skeleton(height: PriceChart.mainHeight, radius: AppRadii.card)),
          top: AppSpacing.lg,
        ),
      ],
      // H5a: بدون اتصال وما في أسعار محفوظة لسّا → حالة الـ offline
      // (بتتحمّل لحالها لما يرجع الاتصال)
      error: (error, __) => [
        padded(
          error is MarketOfflineException
              ? EmptyState(
                  illustrated: true,
                  icon: Icons.cloud_off_outlined,
                  title: l10n.offlineBannerTitle,
                  message: l10n.marketOfflineNoCache,
                )
              : ErrorState(
                  message: l10n.watchlistError,
                  onRetry: ref.read(homeGoldViewModelProvider.notifier).retry,
                ),
          top: AppSpacing.xl,
        ),
      ],
      data: (gold) => gold == null
          // G1: الخادم ما بيعرض الذهب هلق: حالة هادية + "Try again"
          ? [
              padded(
                EmptyState(
                  icon: Icons.show_chart_rounded,
                  title: l10n.watchlistEmpty,
                  message: l10n.watchlistEmptyBody,
                  actionLabel: l10n.tryAgain,
                  onAction: ref.read(homeGoldViewModelProvider.notifier).retry,
                ),
                top: AppSpacing.xl,
              ),
            ]
          : [
              // سطر الـ AI setup جزء من نفس الـ sliver: مخفي = ولا مسافة
              padded(
                Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    GoldHeaderCard(instrument: gold),
                    AiSetupLine(symbol: gold.symbol),
                  ],
                ),
                top: AppSpacing.xs,
              ),
              padded(ChartControls(symbol: gold.symbol), top: AppSpacing.lg),
              // الرسم بيضل ياخد الارتفاع الباقي متل قبل (نفس الحجز تحته)؛ كرت
              // التقويم بيطلع تحته مباشرة (بيبيّن طرفه فوق الحافة) والصفحة بتنزل له
              SliverPadding(
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.sm, gutter, 0),
                sliver: _ChartFill(
                  instrument: gold,
                  bottomReserve: bottomReserve,
                ),
              ),
              // MOBILE-VOLATILITY (تحت الرسم مباشرة) ثم MOBILE-CALENDAR: الرسم ما بيصغر،
              // والكرتين بيطلعوا تحت الحافة والصفحة بتنزل لهن. تنبيه الخبر القريب قبلهن
              SliverPadding(
                padding: EdgeInsets.fromLTRB(gutter, 0, gutter, bottomReserve),
                sliver: const SliverToBoxAdapter(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [PreReleaseBanner(), ExpectedMoveCard(), CalendarHomeCard()],
                  ),
                ),
              ),
            ],
    );

    return Scaffold(
      // MOBILE-PAPER + زر التنبيه: زرّين دائريين متطابقين بأيقونة بس (نفس شكل أدوات
      // الرسم المختارة). "أمر تدريبي" بس لما الحساب التدريبي شغّال، متل قبل
      floatingActionButton: !alertsAvailable
          ? null
          : Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (ref.watch(paperAvailableProvider).valueOrNull ?? false) ...[
                  RoundIconFab(
                    heroTag: 'paper-order',
                    icon: Icons.swap_vert_rounded,
                    label: l10n.paperHomeOrder,
                    onPressed: () => showPaperOrderTicketFromHome(context, ref),
                  ),
                  const SizedBox(width: fabGap),
                ],
                RoundIconFab(
                  heroTag: 'set-alert',
                  icon: Icons.add_alert_outlined,
                  label: l10n.setAlert,
                  onPressed: () => setAlertAndConfirm(context, instrument: instrument),
                ),
              ],
            ),
      body: RefreshIndicator(
        onRefresh: () => _refresh(context, ref),
        color: context.colors.accent,
        child: CustomScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          slivers: [
            const SliverToBoxAdapter(child: _HomeHeader()),
            // H5b: اقتراح "Low data mode" (بيانات جوال / اتصال بطيء)، مخفي عادةً
            SliverPadding(
              padding: EdgeInsets.symmetric(horizontal: gutter),
              sliver: const SliverToBoxAdapter(child: LowDataSuggestionBanner()),
            ),
            ...body,
          ],
        ),
      ),
    );
  }
}

/// الرسم بياخد الارتفاع الباقي من الشاشة (تحت الكرت والأدوات، فوق مكان الزر
/// العائم)، ولوحات RSI / MACD من ضمنه. أقل من [HomeScreen.chartMinHeight] =
/// منلتزم بالحد الأدنى والصفحة بتنزل (خط كبير، شاشة قصيرة).
class _ChartFill extends ConsumerWidget {
  const _ChartFill({required this.instrument, required this.bottomReserve});

  final Instrument instrument;
  final double bottomReserve;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final indicators = ref.watch(marketViewModelProvider(instrument.symbol).select((v) => v.indicators));
    final panels = indicators.where((i) => i.isOscillator).length;
    return _FillSliver(
      instrument: instrument,
      reserved: bottomReserve + panels * PriceChart.oscillatorHeight,
    );
  }
}

class _FillSliver extends StatefulWidget {
  const _FillSliver({required this.instrument, required this.reserved});

  final Instrument instrument;

  /// تحت الرسم الرئيسي: اللوحات + مكان الزر
  final double reserved;

  @override
  State<_FillSliver> createState() => _FillSliverState();
}

class _FillSliverState extends State<_FillSliver> {
  double? _height;
  Widget? _child;

  /// نفس الـ widget لنفس الارتفاع: السكرول (constraints جديدة كل إطار) ما بيعيد
  /// بناء الرسم
  Widget _sliverFor(double height) {
    if (_height == height && _child != null) return _child!;
    _height = height;
    return _child = SliverToBoxAdapter(child: ChartBody(instrument: widget.instrument, height: height));
  }

  @override
  void didUpdateWidget(_FillSliver old) {
    super.didUpdateWidget(old);
    if (old.instrument != widget.instrument || old.instrument.precision != widget.instrument.precision) {
      _child = null;
    }
  }

  @override
  Widget build(BuildContext context) {
    return SliverLayoutBuilder(
      builder: (context, SliverConstraints constraints) {
        final available =
            constraints.viewportMainAxisExtent - constraints.precedingScrollExtent - widget.reserved;
        final height = math.max(HomeScreen.chartMinHeight, available).floorToDouble();
        return _sliverFor(height);
      },
    );
  }
}

/// الشريط العلوي فوق الـ Atmosphere: الشعار + "Home" + الجرس. تبويب أساسي:
/// ما في سهم رجوع.
class _HomeHeader extends ConsumerWidget {
  const _HomeHeader();

  static const double _glyph = 28;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final unread = ref.watch(unreadNotificationsProvider);

    return Atmosphere(
      child: SafeArea(
        bottom: false,
        child: Padding(
          padding: EdgeInsetsDirectional.fromSTEB(gutter, AppSpacing.xs, gutter - AppSpacing.xs, AppSpacing.sm),
          child: Row(
            children: [
              const ExcludeSemantics(child: BrandGlyph(size: _glyph)),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: Semantics(
                  header: true,
                  child: WholeWordTitle(l10n.navHome, style: context.textTheme.displaySmall, maxLines: 2),
                ),
              ),
              IconButton(
                onPressed: context.pushNotifications,
                tooltip: unread > 0 ? l10n.notificationsUnread('$unread') : l10n.notifications,
                constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                icon: ExcludeSemantics(
                  child: Badge(
                    isLabelVisible: unread > 0,
                    backgroundColor: c.accent,
                    textColor: c.onAccent,
                    label: Text(unread > 99 ? '99+' : '$unread'),
                    child: Icon(Icons.notifications_none_rounded, color: c.fg, size: AppSizes.iconLg),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
