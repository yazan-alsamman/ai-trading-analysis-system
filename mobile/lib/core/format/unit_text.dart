import '../../l10n/app_localizations.dart';
import 'formatters.dart';
import 'text_direction.dart';

// ═══════════════════════════════════════════════════════════
// R9b: "رقم + وحدة" من مكان واحد. القاعدة:
// - الجملة كلها من قالب مترجم واحد لكل وحدة ("{amount} USD" / "{amount} دولار")،
//   ولا مرة لزق رقم بوحدة لاتينية بالكود.
// - بالعربي كل رقم / نسبة / رمز (1%، 1:100، XAU/USD، USD) معزول LRI … PDI
//   فما بيتبدّل مكانه مع الكلمات حواليه. الإنجليزي بلا عزل (متل ما كان).
// - النسبة "1%" كلها جوّا العزل: "%" برّاته بتطلع "%1" بالـ RTL.
// - الدولار بالنص الجاري = "دولار"؛ الرمز "USD" بس بالمربعات الصغيرة
//   (قيمة LTR) وكله معزول.
// - عدة عبارات بتنضم بـ " · " وكل عبارة بتضل كاملة (الأرقام معزولة جوّاتها).
// - للقارئ الصوتي: [stripBidiIsolates] (العزل للعرض بس).
// ═══════════════════════════════════════════════════════════

/// الفاصل بين العبارات ("10,000 USD · 1% per trade")
const String kPhraseSeparator = ' · ';

// U+2066 … U+2069: LRI، RLI، FSI، PDI
final RegExp _isolateMarks = RegExp('[$kLri-$kPdi]');

/// النص بلا علامات العزل (للقارئ الصوتي والمقارنة)
String stripBidiIsolates(String text) => text.replaceAll(_isolateMarks, '');

/// صياغة الأرقام مع وحداتها حسب لغة [l10n]
class UnitText {
  const UnitText(this.l10n);

  final AppLocalizations l10n;

  bool get _rtl => l10n.isArabic;

  /// رقم / نسبة / رمز معزول LTR بالعربي (الإنجليزي كما هو)
  String iso(String text) => _rtl && text.isNotEmpty ? '$kLri$text$kPdi' : text;

  static bool _isUsd(String currency) => const {'USD', 'USDT', 'USDC'}.contains(currency.trim().toUpperCase());

  static String _amount(double v, int decimals, bool signed) =>
      '${signed && v > 0 ? '+' : ''}${Formatters.grouped(v, decimals: decimals)}';

  /// مبلغ بالنص الجاري: "10,000 USD" / "10,000 دولار"؛ عملة تانية: "1,200.5 EUR" / "1,200.5 EUR"
  String money(double amount, String currency, {int decimals = 2, bool signed = false}) =>
      moneyFormatted(_amount(amount, decimals, signed), currency);

  /// نفس [money] لرقم مصاغ جاهز (سعر خطة "9.99" / "1,200.50")
  String moneyFormatted(String number, String currency) {
    final n = iso(number);
    return _isUsd(currency) ? l10n.unitUsd(n) : l10n.unitMoney(n, iso(currency.trim().toUpperCase()));
  }

  /// سعر بفترة: "9.99 USD / month" / "9.99 دولار / شهر"
  String pricePer(String number, String currency, {required bool monthly}) {
    final amount = moneyFormatted(number, currency);
    return monthly ? l10n.unitPricePerMonth(amount) : l10n.unitPricePerYear(amount);
  }

  /// مبلغ برمز العملة لمربع صغير قيمته LTR: "−52.15 USD" / "−52.15 USD"
  String moneyCode(double amount, String currency, {int decimals = 2, bool signed = false}) =>
      iso(l10n.unitMoney(_amount(amount, decimals, signed), currencyCode(currency)));

  /// رمز العملة اللاتيني ("USD"؛ USDT / USDC = USD)
  static String currencyCode(String currency) => _isUsd(currency) ? 'USD' : currency.trim().toUpperCase();

  /// اسم العملة جوّا جملة ("in USD" / "بعملة الدولار")
  String currencyName(String currency) => _isUsd(currency) ? l10n.unitUsdName : iso(currency.trim().toUpperCase());

  /// "1%" / "1.5%" (نسبة مكتوبة بالمية)
  String percent(double pct) => iso(Formatters.plainPercent(pct));

  /// نسبة جاهزة ("45%") معزولة
  String percentText(String formatted) => iso(formatted);

  /// "+12.3%" / "−8.1%" (خانة وحدة)
  String signedPercent(double v) => iso('${v > 0 ? '+' : v < 0 ? '−' : ''}${v.abs().toStringAsFixed(1)}%');

  /// "1% per trade" / "1% لكل صفقة"
  String pctPerTrade(double pct) => l10n.unitPctPerTrade(percent(pct));

  /// "3% a day" / "3% يومياً"
  String pctPerDay(double pct) => l10n.unitPctPerDay(percent(pct));

  /// "10% below the peak" / "10% تحت القمة"
  String pctBelowPeak(double pct) => l10n.unitPctBelowPeak(percent(pct));

  /// "1:100" (النسبة كلها معزولة)
  String leverage(double n) => iso(l10n.unitLeverage(Formatters.grouped(n, decimals: 2)));

  /// R9c: "1:" لحاله قدّام خانة الرافعة (من نفس القالب، معزول بالعربي):
  /// بلا عزل الـ ":" المحايدة بتنقلب بالـ RTL وبيطلع ":1100" بدل "1:100"
  String get leverageLead => iso(l10n.unitLeverage(''));

  /// "0.03 lots" / "0.03 لوت"
  String lots(double v) => l10n.unitLots(iso(lotsNumber(v)));

  /// رقم اللوتات لحاله ("0.03")، معزول
  String lotsValue(double v) => iso(lotsNumber(v));

  static String lotsNumber(double v) => Formatters.trimZeros(v.toStringAsFixed(2));

  /// رقم بلا وحدة (سعر، رأس مال) بفواصل، معزول
  String number(double v, {int decimals = 2}) => iso(Formatters.grouped(v, decimals: decimals));

  /// رمز (XAU/USD) معزول
  String symbol(String s) => iso(s);

  /// Y2: "2 minutes" / "2 دقائق"
  String minutes(int n) => l10n.unitMinutes(iso(Formatters.grouped(n.toDouble(), decimals: 0)));

  /// Y2: "7 days" / "7 أيام"
  String days(int n) => l10n.unitDays(iso(Formatters.grouped(n.toDouble(), decimals: 0)));

  /// MOBILE-TRADER-REPORT: "1.2 MB" / "1.2 ميغابايت" (خانة عشرية وحدة بالأكتر)
  String megabytes(double mb) => l10n.unitMegabytes(iso(Formatters.trimZeros(mb.toStringAsFixed(1))));

  /// MOBILE-TRADER-REPORT: "10 seconds" / "10 ثانية"
  String seconds(int n) => l10n.unitSeconds(iso(Formatters.grouped(n.toDouble(), decimals: 0)));

  /// عبارات مكتملة بـ " · " (كل عبارة بتضل كاملة)
  static String join(Iterable<String> phrases) => phrases.where((p) => p.isNotEmpty).join(kPhraseSeparator);
}
