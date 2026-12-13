import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/clock.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_text.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/low_data_pill.dart';
import '../../../core/widgets/price_flash.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/data/market_providers.dart';
import '../../markets/data/market_status.dart';
import '../../markets/models/market_models.dart';
import '../../markets/widgets/gold_price_status.dart';
import '../../markets/widgets/market_status_pill.dart';

/// G2: كرت الذهب بأول الـ Home (الكرت المميّز الوحيد): XAU/USD + الاسم، السعر
/// الحي (وميض؛ لا مع تقليل الحركة ولا والسوق مسكّر)، تغيّر 24س (سهم + كلمة)،
/// حالة السوق (Live / Delayed / Market closed + "Opens …")، و"Last updated"
/// بلا اتصال بس (قاعدة البيانات القديمة، gold_price_status.dart). كله عقدة وحدة
/// للقارئ الصوتي.
class GoldHeaderCard extends ConsumerWidget {
  const GoldHeaderCard({super.key, required this.instrument});

  final Instrument instrument;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final symbol = instrument.symbol;
    // التبويب مخفي (IndexedStack) أو شاشة فوقه: ما في إعادة بناء مع كل نبضة
    final visible = TickerMode.valuesOf(context).enabled;
    final quote = visible ? ref.watch(quoteProvider(symbol)) : ref.read(quoteProvider(symbol));
    // Y2: سعر الخادم من جديد كل 5 دقايق وبالـ resume، والكرت ظاهر بس
    if (visible) ref.watch(quoteAutoRefreshProvider(symbol));
    final status = ref.watch(marketStatusProvider(symbol));
    final offline = goldShowsLastUpdated(ref);
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
    final lowData = ref.watch(lowDataModeProvider);

    final range = goldRangeText(l10n, instrument, quote);
    final spoken = goldSpokenSummary(
      context,
      l10n,
      instrument: instrument,
      quote: quote,
      status: status,
      offline: offline,
      now: now,
    );

    return AppCard(
      highlight: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            container: true,
            header: true,
            label: range == null ? spoken : '$spoken, ${stripBidiIsolates(range)}',
            excludeSemantics: true,
            child: _info(context, l10n, quote: quote, status: status, offline: offline, range: range),
          ),
          // H5b: أبطأ تحديث + شموع أقل - منقول (عقدتها الخاصة، منطقة حيّة)
          if (lowData) ...[
            const SizedBox(height: AppSpacing.xs),
            const Align(alignment: AlignmentDirectional.centerStart, child: LowDataPill()),
          ],
        ],
      ),
    );
  }

  Widget _info(
    BuildContext context,
    AppLocalizations l10n, {
    required Quote? quote,
    required MarketStatus? status,
    required bool offline,
    required String? range,
  }) {
    final c = context.colors;
    final symbol = instrument.symbol;
    return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(symbol, style: context.textTheme.titleLarge),
                      Text(l10n.instrumentName(symbol), style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                    ],
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                // لحد ما تنعرف الحالة ما في شارة (ما في "Live" من الاتصال لحالو)
                if (status != null)
                  Flexible(
                    child: MarketStatusPill(status: status, realSource: true, crossAxisAlignment: CrossAxisAlignment.end),
                  ),
              ],
            ),
            const SizedBox(height: AppSpacing.sm),
            if (quote == null)
              const Align(
                alignment: AlignmentDirectional.centerStart,
                child: LoadingRegion(child: Skeleton(width: AppSpacing.huge * 3, height: AppSpacing.xxxl)),
              )
            else
              Wrap(
                spacing: AppSpacing.sm,
                runSpacing: AppSpacing.xxs,
                crossAxisAlignment: WrapCrossAlignment.end,
                children: [
                  PriceFlash(
                    price: quote.price,
                    text: instrument.format(quote.price),
                    style: context.type.numHero,
                    // R7a3: سوق مسكّر = بلا وميض
                    flash: !(status?.isClosed ?? false),
                  ),
                  Padding(
                    padding: const EdgeInsets.only(bottom: AppSpacing.xxs),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        DirectionText(value: quote.changePercent, style: context.type.numSmall),
                        const SizedBox(width: AppSpacing.xxs),
                        Flexible(
                          child: Text(
                            '${_word(l10n, quote.changePercent)} · ${l10n.change24h}',
                            style: context.textTheme.labelSmall!.copyWith(color: c.fg2),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            // Y2: سطر صغير هادي تحت السعر، بس لما الخادم بعت high_24h / low_24h
            if (range != null) ...[
              const SizedBox(height: AppSpacing.xxs),
              Text(range, style: context.textTheme.labelSmall!.copyWith(color: c.fg3)),
            ],
            // بلا اتصال بس: عمر السعر المحفوظ (ولا "Old data")
            if (offline && quote != null) ...[
              const SizedBox(height: AppSpacing.xs),
              GoldLastUpdated(updatedAt: quote.time),
            ],
          ],
        );
  }

  /// الكلمة جنب السهم (Up / Down / Unchanged)، بنفس تدوير DirectionText
  static String _word(AppLocalizations l10n, double changePercent) {
    final rounded = double.parse(changePercent.abs().toStringAsFixed(2));
    if (rounded == 0) return l10n.directionFlat;
    return changePercent > 0 ? l10n.directionUp : l10n.directionDown;
  }
}

/// Y2: "24h range 3,712.40 – 3,745.10" (أرقام الذهب بدقّته، معزولة بالعربي)؛
/// null = الخادم ما بعت النطاق (خادم قديم / كاش) → ما في سطر
String? goldRangeText(AppLocalizations l10n, Instrument instrument, Quote? quote) {
  if (quote == null || !quote.hasRange) return null;
  final u = UnitText(l10n);
  return l10n.goldRange24h(u.iso(instrument.format(quote.low24h!)), u.iso(instrument.format(quote.high24h!)));
}

/// skeleton الكرت (تحميل الذهب)
class GoldHeaderSkeleton extends StatelessWidget {
  const GoldHeaderSkeleton({super.key});

  @override
  Widget build(BuildContext context) {
    return const AppCard(
      highlight: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Skeleton(width: AppSpacing.huge * 1.5),
          SizedBox(height: AppSpacing.xs),
          Skeleton(width: AppSpacing.huge * 2.5, height: AppSpacing.sm),
          SizedBox(height: AppSpacing.md),
          Skeleton(width: AppSpacing.huge * 3, height: AppSpacing.xxxl),
        ],
      ),
    );
  }
}
