import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/data/market_providers.dart';
import '../models/paper_failure.dart';
import '../models/paper_models.dart';
import '../view_models/paper_view_models.dart';

// ── النصوص ──────────────────────────────────────────────────

String paperSideLabel(AppLocalizations l10n, PaperSide side) => side == PaperSide.buy ? l10n.paperBuy : l10n.paperSell;

String paperTypeLabel(AppLocalizations l10n, PaperOrderType type) => switch (type) {
      PaperOrderType.market => l10n.paperTypeMarket,
      PaperOrderType.limit => l10n.paperTypeLimit,
      PaperOrderType.stop => l10n.paperTypeStop,
    };

/// "Buy · Limit" / «شراء · محدد السعر»
String paperOrderKind(AppLocalizations l10n, PaperSide side, PaperOrderType type) =>
    UnitText.join([paperSideLabel(l10n, side), paperTypeLabel(l10n, type)]);

String paperStatusLabel(AppLocalizations l10n, PaperOrderStatus status) => switch (status) {
      PaperOrderStatus.pending => l10n.paperStatusPending,
      PaperOrderStatus.filled => l10n.paperStatusFilled,
      PaperOrderStatus.cancelled => l10n.paperStatusCancelled,
      PaperOrderStatus.rejected => l10n.paperStatusRejected,
    };

String paperCloseReasonLabel(AppLocalizations l10n, PaperCloseReason? reason) => switch (reason) {
      PaperCloseReason.stopLoss => l10n.paperReasonStopLoss,
      PaperCloseReason.takeProfit => l10n.paperReasonTakeProfit,
      PaperCloseReason.reset => l10n.paperReasonReset,
      PaperCloseReason.manual || null => l10n.paperReasonManual,
    };

/// سبب رفض الأمر (رمز الخادم → نص؛ مش معروف = نص عام)
String paperRejectText(AppLocalizations l10n, String? reason) =>
    (reason == null ? null : paperErrorCodeText(l10n, reason)) ?? l10n.paperStatusRejected;

/// سعر بخانات الأداة (أرقام لاتينية، معزول بالعربي)
String paperPrice(UnitText unit, double value, int precision) => unit.iso(value.toStringAsFixed(precision));

/// مبلغ لمربع / صف (رمز العملة اللاتيني: ولا كلمة عربية بخط الأرقام)
String paperMoney(UnitText unit, double value, String currency, {bool signed = false}) =>
    unit.moneyCode(value, currency, signed: signed);

/// تاريخ وساعة محلية بأرقام لاتينية ("Dec 28 14:05")
String paperDateTime(BuildContext context, DateTime utc) =>
    '${calendarShortDate(context, utc.toLocal())} ${calendarClock(context, utc)}';

/// لون ربح / خسارة (الاتجاه بس، مع الإشارة دايمًا)
Color paperPnlColor(BuildContext context, double? value) {
  final c = context.colors;
  if (value == null || value.abs() < 0.005) return c.fg;
  return value > 0 ? c.up : c.down;
}

// ── الأسعار الحية ─────────────────────────────────────────────

/// رمز الأداة بالتطبيق (من المعرّف، وإلا رمز الخادم)
String? paperSymbolFor(WidgetRef ref, PaperInstrumentRef? instrument) {
  if (instrument == null) return null;
  final resolved = ref.watch(resolvedInstrumentsProvider).valueOrNull?.values;
  for (final r in resolved ?? const <ResolvedInstrument>[]) {
    if (r.id == instrument.id) return r.symbol;
  }
  return instrument.symbol;
}

/// خانات السعر: من الخادم، وإلا من الأداة المحلولة، وإلا 2
int paperPrecisionFor(WidgetRef ref, PaperInstrumentRef? instrument) {
  if (instrument?.pricePrecision case final p? when p >= 0) return p;
  final symbol = paperSymbolFor(ref, instrument);
  return ref.watch(resolvedInstrumentsProvider).valueOrNull?[symbol]?.precision ?? 2;
}

/// السعر والربح المفتوح: السعر الحي إذا أحدث من آخر تحميل (والسوق مفتوح)، وإلا
/// رقم الخادم (هو الحقيقة بعد كل تحديث)
({double? price, double? pnl}) paperLiveValues(WidgetRef ref, PaperPosition position, DateTime fetchedAt) {
  if (!position.open) return (price: position.closePrice, pnl: position.pnl);
  final symbol = paperSymbolFor(ref, position.instrument);
  final quote = symbol == null ? null : ref.watch(quoteProvider(symbol));
  if (quote != null && !quote.closed && quote.time.isAfter(fetchedAt)) {
    return (price: quote.price, pnl: position.pnlAt(quote.price));
  }
  return (price: position.currentPrice, pnl: position.unrealizedPnl);
}

/// "1:100" لشريحة / سطر: بلا علامات عزل (الـ Text نفسه LTR). علامات العزل
/// بخط الأرقام كانت بتنقص قياس العرض والشريحة بتقص آخر حرف ("1:10").
String paperLeverageText(AppLocalizations l10n, int leverage) => l10n.unitLeverage('$leverage');

/// رمز العملة اللاتيني لجانب رقم كبير ("USD")
String paperCurrencyCode(String currency) => UnitText.currencyCode(currency);

// ── الأوراق (bottom sheets) ──────────────────────────────────

/// كل أوراق الميزة: فوق شريط التنقّل السفلي (الـ navigator الجذري)، تحت الـ
/// safe area، والإطار [PaperSheetFrame] بيرفعها فوق الكيبورد
Future<T?> showPaperSheet<T>(BuildContext context, WidgetBuilder builder) => showModalBottomSheet<T>(
      context: context,
      useRootNavigator: true,
      useSafeArea: true,
      isScrollControlled: true,
      showDragHandle: true,
      sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: builder,
    );

/// رأس الورقة: عنوان + «إلغاء» ظاهر (نفس رأس أوراق التطبيق: عنوان ممتد + فعل
/// 48 dp على الطرف)
class PaperSheetHeader extends StatelessWidget {
  const PaperSheetHeader({super.key, required this.title, this.closeLabel, this.onClose});

  final String title;

  /// الافتراضي «إلغاء»؛ ورقة عرض بس (بلا إدخال) بتمرّر «إغلاق»
  final String? closeLabel;

  /// الافتراضي يسكّر الورقة؛ null = معطّل وقت الإرسال
  final VoidCallback? onClose;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: Padding(
            padding: const EdgeInsets.only(top: AppSpacing.sm),
            child: Semantics(header: true, child: Text(title, style: context.textTheme.titleMedium)),
          ),
        ),
        const SizedBox(width: AppSpacing.xs),
        TextButton(
          key: const ValueKey('paper-sheet-close'),
          onPressed: onClose,
          style: TextButton.styleFrom(minimumSize: const Size.square(AppSizes.minTap)),
          child: Text(closeLabel ?? l10n.cancel),
        ),
      ],
    );
  }
}

/// إطار الورقة: الرأس فوق، المحتوى بيتمرّر بالنص، والأفعال [actions] مثبّتة تحت
/// (ظاهرة دايمًا، حتى مع الكيبورد: الإطار كله فوق الـ view insets)
class PaperSheetFrame extends StatelessWidget {
  const PaperSheetFrame({
    super.key,
    required this.title,
    required this.body,
    this.actions = const [],
    this.closeLabel,
    this.closeEnabled = true,
  });

  final String title;
  final Widget body;
  final List<Widget> actions;
  final String? closeLabel;
  final bool closeEnabled;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        top: false,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: AppSpacing.lg),
              child: PaperSheetHeader(
                title: title,
                closeLabel: closeLabel,
                onClose: closeEnabled ? () => Navigator.of(context).pop() : null,
              ),
            ),
            Flexible(
              child: SingleChildScrollView(
                padding: EdgeInsets.fromLTRB(
                  AppSpacing.lg,
                  AppSpacing.xs,
                  AppSpacing.lg,
                  actions.isEmpty ? AppSpacing.lg : AppSpacing.sm,
                ),
                child: body,
              ),
            ),
            if (actions.isNotEmpty)
              DecoratedBox(
                decoration: BoxDecoration(border: Border(top: BorderSide(color: context.colors.hairline))),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(AppSpacing.lg, AppSpacing.sm, AppSpacing.lg, AppSpacing.md),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      for (var i = 0; i < actions.length; i++) ...[
                        if (i > 0) const SizedBox(height: AppSpacing.xs),
                        actions[i],
                      ],
                    ],
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

// ── المكوّنات ────────────────────────────────────────────────

/// "أموال افتراضية للتدريب فقط" (لون المحاكاة، سطر واحد بأعلى الشاشة والتذكرة)
class PaperVirtualNote extends StatelessWidget {
  const PaperVirtualNote({super.key, this.text});

  final String? text;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.sm, vertical: AppSpacing.xs),
      decoration: BoxDecoration(color: c.demoSoft, borderRadius: AppRadii.card),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(child: Icon(Icons.info_outline_rounded, size: AppSizes.iconSm, color: c.demo)),
          const SizedBox(width: AppSpacing.xs),
          Expanded(child: Text(text ?? l10n.paperVirtualNote, style: context.textTheme.bodySmall!.copyWith(color: c.fg))),
        ],
      ),
    );
  }
}

/// مدخل "حساب التدريب" بتبويب Signals: نفس بنية وشكل `CoachLink` (أيقونة، عنوان،
/// تلميح، سهم)، تحته مباشرة
class PracticeAccountLink extends StatelessWidget {
  const PracticeAccountLink({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return AppCard(
      onTap: context.pushPaper,
      semanticLabel: l10n.paperOpen,
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: Row(
        children: [
          ExcludeSemantics(child: Icon(Icons.account_balance_wallet_outlined, size: AppSizes.iconMd, color: c.accent)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(l10n.paperTitle, style: context.textTheme.titleSmall),
                Text(l10n.paperLinkHint, style: context.textTheme.bodySmall),
              ],
            ),
          ),
          ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3)),
        ],
      ),
    );
  }
}

/// [PracticeAccountLink] بقائمة Signals بنفس مسافة كرت المدرّب؛ مخفي (ولا مسافة)
/// بس لما الخادم يقول الميزة مطفية (503)
class PracticeAccountSliver extends ConsumerWidget {
  const PracticeAccountSliver({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (!(ref.watch(paperAvailableProvider).valueOrNull ?? false)) return const SliverToBoxAdapter(child: SizedBox.shrink());
    final gutter = AppSpacing.gutter(context);
    return SliverPadding(
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, 0),
      sliver: const SliverToBoxAdapter(child: PracticeAccountLink()),
    );
  }
}

/// حالة الشاشة لما ما في بيانات: بلا اتصال / مطفية / خطأ + "حاول مجددًا"
class PaperFailureView extends StatelessWidget {
  const PaperFailureView({super.key, required this.error, required this.onRetry});

  final Object error;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final failure = paperFailureFrom(error);
    final text = paperFailureText(l10n, failure);
    return switch (failure.kind) {
      PaperFailureKind.offline => EmptyState(
          illustrated: true,
          icon: Icons.cloud_off_outlined,
          title: l10n.offlineBannerTitle,
          message: text,
        ),
      PaperFailureKind.unavailable => EmptyState(
          icon: Icons.account_balance_wallet_outlined,
          title: l10n.paperUnavailableTitle,
          message: text,
          actionLabel: l10n.tryAgain,
          onAction: onRetry,
        ),
      _ => ErrorState(message: text, onRetry: failure.canRetry ? onRetry : null),
    };
  }
}

/// سطر "تسمية: قيمة" بالأوراق (القيمة رقم: خط الأرقام، LTR)
class PaperDetailLine extends StatelessWidget {
  const PaperDetailLine({super.key, required this.label, required this.value, this.valueColor, this.numeric = true});

  final String label;
  final String value;
  final Color? valueColor;

  /// false = القيمة كلمات (خط النص العادي)
  final bool numeric;

  @override
  Widget build(BuildContext context) {
    final style = numeric ? context.type.num : context.textTheme.bodyMedium!;
    return Semantics(
      container: true,
      label: '$label: ${stripBidiIsolates(value)}',
      excludeSemantics: true,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: AppSpacing.xxs),
        child: Wrap(
          alignment: WrapAlignment.spaceBetween,
          spacing: AppSpacing.sm,
          children: [
            Text(label, style: context.textTheme.bodyMedium!.copyWith(color: context.colors.fg2)),
            Text(value, style: style.copyWith(color: valueColor)),
          ],
        ),
      ),
    );
  }
}

/// صف بقائمة (صفقة / أمر / سجل): السطر الأول اتجاه + نوع + لوتات، وعلى الطرف
/// التاني قيمة (ربح أو سعر)؛ السطر التاني تفاصيل صغيرة. الصف كله زر واحد.
class PaperRow extends StatelessWidget {
  const PaperRow({
    super.key,
    required this.side,
    required this.title,
    required this.detail,
    required this.spoken,
    required this.onTap,
    this.trailing,
    this.trailingColor,
    this.trailingNumeric = true,
    this.highlight = false,
  });

  final PaperSide side;
  final String title;
  final String detail;
  final String spoken;
  final VoidCallback onTap;
  final String? trailing;
  final Color? trailingColor;
  final bool trailingNumeric;
  final bool highlight;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final buy = side == PaperSide.buy;
    return Semantics(
      container: true,
      button: true,
      label: spoken,
      onTap: onTap,
      excludeSemantics: true,
      child: AppCard(
        onTap: onTap,
        highlight: highlight,
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
        child: Row(
          children: [
            Icon(
              buy ? Icons.north_east_rounded : Icons.south_east_rounded,
              size: AppSizes.iconMd,
              color: buy ? c.up : c.down,
            ),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: context.textTheme.titleSmall),
                  Text(detail, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                ],
              ),
            ),
            if (trailing != null) ...[
              const SizedBox(width: AppSpacing.sm),
              Flexible(
                child: Text(
                  trailing!,
                  textAlign: TextAlign.end,
                  style: (trailingNumeric ? context.type.num : context.textTheme.labelMedium!).copyWith(color: trailingColor),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// رقم كبير بخط الأرقام + كلمته بخط النص (ولا كلمة عربية بخط الأرقام)
class PaperAmount extends StatelessWidget {
  const PaperAmount({super.key, required this.number, required this.word, this.style});

  final String number;
  final String word;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) => Wrap(
        crossAxisAlignment: WrapCrossAlignment.end,
        spacing: AppSpacing.xs,
        children: [
          Text(number, style: style ?? context.type.numLarge, textDirection: TextDirection.ltr),
          Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.xxs),
            child: Text(word, style: context.textTheme.bodyMedium!.copyWith(color: context.colors.fg2)),
          ),
        ],
      );
}

/// رقم مجمّع (فاصلة الآلاف) لمبلغ كبير
String paperGrouped(double value) => Formatters.grouped(value, decimals: 2);
