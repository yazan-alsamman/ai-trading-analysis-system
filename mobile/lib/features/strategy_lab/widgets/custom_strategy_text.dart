import '../../../l10n/app_localizations.dart';
import '../models/custom_strategy_models.dart';
import '../models/strategy_lab_models.dart';

// ═══════════════════════════════════════════════════════════
// R7d: نصوص الباني EN + AR. الخادم إنجليزي بس ((f) 35)، فالجدول هون مفتاحو اسم
// الخادم (`rsi`، `lower`، `length`...)؛ الاسم المش معروف بينعرض متل ما انبعت.
// الجمل: كل طرف (مؤشر + أرقام) معزول بـ FSI / PDI بالعربي حتى ترتيب RTL يضل صح
// (رقم سالب، فواصل، أسماء لاتينية جوّا جملة عربية).
// ═══════════════════════════════════════════════════════════

bool _isAr(AppLocalizations l10n) => l10n.locale.languageCode == 'ar';

/// عزل اتجاه (FSI … PDI) بالعربي بس
String _iso(AppLocalizations l10n, String s) => _isAr(l10n) ? '\u2068$s\u2069' : s;

/// بيشيل علامات العزل (الاختبارات / المقارنة)
String plainRuleText(String s) => s.replaceAll(RegExp('[\u2066-\u2069]'), '');

/// (قصير EN، قصير AR، كامل EN، كامل AR)
const Map<String, (String, String, String, String)> _kIndicators = {
  'sma': ('SMA', 'SMA', 'Simple moving average', 'المتوسط المتحرك البسيط'),
  'ema': ('EMA', 'EMA', 'Exponential moving average', 'المتوسط المتحرك الأسي'),
  'wma': ('WMA', 'WMA', 'Weighted moving average', 'المتوسط المتحرك الموزون'),
  'macd': ('MACD', 'MACD', 'MACD', 'MACD'),
  'adx': ('ADX', 'ADX', 'Average directional index', 'مؤشر الاتجاه المتوسط'),
  'supertrend': ('Supertrend', 'سوبرترند', 'Supertrend', 'سوبرترند'),
  'ichimoku': ('Ichimoku', 'إيشيموكو', 'Ichimoku cloud', 'سحابة إيشيموكو'),
  'rsi': ('RSI', 'RSI', 'Relative strength index', 'مؤشر القوة النسبية'),
  'stoch': ('Stochastic', 'ستوكاستيك', 'Stochastic', 'مؤشر ستوكاستيك'),
  'stochrsi': ('Stoch RSI', 'Stoch RSI', 'Stochastic RSI', 'ستوكاستيك RSI'),
  'cci': ('CCI', 'CCI', 'Commodity channel index', 'مؤشر قناة السلع'),
  'williams_r': ('Williams %R', 'ويليامز %R', 'Williams %R', 'ويليامز %R'),
  'roc': ('ROC', 'ROC', 'Rate of change', 'معدّل التغيّر'),
  'mfi': ('MFI', 'MFI', 'Money flow index', 'مؤشر تدفّق الأموال'),
  'bollinger': ('Bollinger', 'بولينجر', 'Bollinger bands', 'نطاقات بولينجر'),
  'atr': ('ATR', 'ATR', 'Average true range', 'متوسط المدى الحقيقي'),
  'keltner': ('Keltner', 'كيلتنر', 'Keltner channels', 'قنوات كيلتنر'),
  'donchian': ('Donchian', 'دونشيان', 'Donchian channels', 'قنوات دونشيان'),
  'obv': ('OBV', 'OBV', 'On-balance volume', 'حجم التوازن'),
  'vwap': ('VWAP', 'VWAP', 'VWAP (daily)', 'VWAP (يومي)'),
  'volume_sma': ('Volume SMA', 'متوسط الحجم', 'Volume moving average', 'متوسط الحجم المتحرك'),
};

/// (EN، AR) لمخرجات المؤشرات
const Map<String, (String, String)> _kOutputs = {
  'upper': ('upper band', 'النطاق العلوي'),
  'middle': ('middle band', 'النطاق الأوسط'),
  'lower': ('lower band', 'النطاق السفلي'),
  'macd': ('MACD line', 'خط MACD'),
  'signal': ('signal line', 'خط الإشارة'),
  'histogram': ('histogram', 'الهيستوغرام'),
  'adx': ('ADX', 'ADX'),
  'plus_di': ('+DI', '+DI'),
  'minus_di': ('−DI', '−DI'),
  'supertrend': ('line', 'الخط'),
  'direction': ('direction', 'الاتجاه'),
  'tenkan': ('conversion line', 'خط التحويل'),
  'kijun': ('base line', 'خط الأساس'),
  'senkou_a': ('leading span A', 'الامتداد A'),
  'senkou_b': ('leading span B', 'الامتداد B'),
  'k': ('%K', '%K'),
  'd': ('%D', '%D'),
};

/// (EN، AR) لإعدادات المؤشرات
const Map<String, (String, String)> _kParams = {
  'length': ('Length', 'الطول'),
  'fast': ('Fast length', 'الطول السريع'),
  'slow': ('Slow length', 'الطول البطيء'),
  'signal': ('Signal length', 'طول الإشارة'),
  'std': ('Standard deviations', 'الانحرافات المعيارية'),
  'multiplier': ('ATR multiplier', 'مضاعف ATR'),
  'atr_length': ('ATR length', 'طول ATR'),
  'constant': ('Constant', 'الثابت'),
  'k_length': ('%K length', 'طول %K'),
  'k_smooth': ('%K smoothing', 'تنعيم %K'),
  'd_smooth': ('%D smoothing', 'تنعيم %D'),
  'rsi_length': ('RSI length', 'طول RSI'),
  'stoch_length': ('Stochastic length', 'طول ستوكاستيك'),
  'tenkan': ('Conversion line', 'خط التحويل'),
  'kijun': ('Base line', 'خط الأساس'),
  'senkou': ('Leading span B', 'الامتداد B'),
  'displacement': ('Displacement', 'الإزاحة'),
};

/// (EN، AR) لحقول السعر
const Map<String, (String, String)> _kPrices = {
  'open': ('Open', 'الافتتاح'),
  'high': ('High', 'القمة'),
  'low': ('Low', 'القاع'),
  'close': ('Close', 'الإغلاق'),
  'volume': ('Volume', 'الحجم'),
  'hl2': ('Mid price (H+L)/2', 'منتصف السعر (H+L)/2'),
  'hlc3': ('Typical price', 'السعر النموذجي'),
  'ohlc4': ('Average price', 'متوسط السعر'),
};

String _pick(AppLocalizations l10n, (String, String) pair) => _isAr(l10n) ? pair.$2 : pair.$1;

/// اسم قصير للجمل ("RSI"، "بولينجر")
String indicatorShortName(AppLocalizations l10n, String name) {
  final e = _kIndicators[name];
  if (e == null) return name;
  return _isAr(l10n) ? e.$2 : e.$1;
}

/// اسم كامل للاختيار ("Relative strength index (RSI)")
String indicatorLongName(AppLocalizations l10n, String name, {String serverTitle = ''}) {
  final e = _kIndicators[name];
  if (e == null) return serverTitle.isEmpty ? name : serverTitle;
  final long = _isAr(l10n) ? e.$4 : e.$3;
  final short = _isAr(l10n) ? e.$2 : e.$1;
  return long == short ? long : '$long ($short)';
}

String outputName(AppLocalizations l10n, String output) => _kOutputs[output] == null ? output : _pick(l10n, _kOutputs[output]!);

String priceFieldName(AppLocalizations l10n, String field) => _kPrices[field] == null ? field : _pick(l10n, _kPrices[field]!);

/// عنوان إعداد المؤشر (غير معروف = عنوان الخادم / الاسم)
String indicatorParamLabel(AppLocalizations l10n, StrategyParamSpec p) =>
    _kParams[p.name] == null ? (p.title.isEmpty ? p.name : p.title) : _pick(l10n, _kParams[p.name]!);

/// اسم النوع (`category`)؛ غير معروف = متل ما هو
String ruleCategoryLabel(AppLocalizations l10n, String? category) => switch (category) {
      'trend' => l10n.stratCatTrend,
      'mean_reversion' => l10n.stratCatMeanReversion,
      'momentum' => l10n.stratCatMomentum,
      'breakout' => l10n.stratCatBreakout,
      _ => category ?? '',
    };

/// "3 شموع" / "11 شمعة" / "شمعتين"
String candlesPhrase(AppLocalizations l10n, int n) {
  if (n == 1) return l10n.ruleCandles1;
  if (n == 2) return l10n.ruleCandles2;
  if (_isAr(l10n) && n > 10) return l10n.ruleCandlesMany('$n');
  return l10n.ruleCandlesFew('$n');
}

/// أرقام إعدادات المؤشر بالترتيب ("14"، "12, 26, 9"؛ عربي "12، 26، 9")
String _paramValues(AppLocalizations l10n, RuleOperand o, IndicatorSpec? spec) {
  final sep = _isAr(l10n) ? '، ' : ', ';
  final names = spec != null ? [for (final p in spec.params) p.name] : o.params.keys.toList();
  final values = <String>[
    for (final n in names)
      if (o.params[n] ?? spec?.param(n)?.defaultValue case final num v) formatRuleNumber(v),
  ];
  return values.join(sep);
}

/// طرف بجملة: "RSI 14"، "lower band (Bollinger 20, 2)"، "Close"، "30"،
/// + "1.5 × …" و"… قبل شمعة واحدة"
String operandText(AppLocalizations l10n, RuleOperand o, {BuilderCatalog? catalog}) {
  String base;
  switch (o.type) {
    case OperandType.constant:
      base = formatRuleNumber(o.value ?? 0);
    case OperandType.price:
      base = priceFieldName(l10n, o.field ?? '');
    case OperandType.indicator:
      final spec = catalog?.indicator(o.name);
      final values = _paramValues(l10n, o, spec);
      final name = [indicatorShortName(l10n, o.name ?? ''), if (values.isNotEmpty) values].join(' ');
      final outputs = spec?.outputs;
      final showOutput = o.output != null && (outputs == null ? o.output != o.name : outputs.length > 1);
      base = showOutput ? '${outputName(l10n, o.output!)} ($name)' : name;
  }
  if (o.type != OperandType.constant && o.multiplier != 1) base = l10n.ruleTimes(formatRuleNumber(o.multiplier), base);
  if (o.shift > 0) base = l10n.ruleAgo(base, candlesPhrase(l10n, o.shift));
  return _iso(l10n, base);
}

/// اسم العامل للاختيار ("is above"، "crosses above")
String ruleOpName(AppLocalizations l10n, RuleOp op) => switch (op) {
      RuleOp.gt => l10n.ruleOpGt,
      RuleOp.lt => l10n.ruleOpLt,
      RuleOp.gte => l10n.ruleOpGte,
      RuleOp.lte => l10n.ruleOpLte,
      RuleOp.crossesAbove => l10n.ruleOpCrossAbove,
      RuleOp.crossesBelow => l10n.ruleOpCrossBelow,
      RuleOp.between => l10n.ruleOpBetween,
      RuleOp.rising => l10n.ruleOpRising,
      RuleOp.falling => l10n.ruleOpFalling,
    };

/// شرط بجملة: "RSI 14 is below 30"، "Close crosses above EMA 200"
String conditionSentence(AppLocalizations l10n, RuleCondition c, {BuilderCatalog? catalog}) {
  String t(RuleOperand? o) => o == null ? '?' : operandText(l10n, o, catalog: catalog);
  final a = t(c.a);
  return switch (c.op) {
    RuleOp.gt => l10n.ruleSentGt(a, t(c.b)),
    RuleOp.lt => l10n.ruleSentLt(a, t(c.b)),
    RuleOp.gte => l10n.ruleSentGte(a, t(c.b)),
    RuleOp.lte => l10n.ruleSentLte(a, t(c.b)),
    RuleOp.crossesAbove => l10n.ruleSentCrossAbove(a, t(c.b)),
    RuleOp.crossesBelow => l10n.ruleSentCrossBelow(a, t(c.b)),
    RuleOp.between => l10n.ruleSentBetween(a, t(c.lower), t(c.upper)),
    RuleOp.rising => l10n.ruleSentRising(a, candlesPhrase(l10n, c.bars)),
    RuleOp.falling => l10n.ruleSentFalling(a, candlesPhrase(l10n, c.bars)),
  };
}

/// مجموعة: الشروط موصولة بـ "and" / "or"؛ مجموعة جوّا مجموعة بين قوسين
String groupSentence(AppLocalizations l10n, RuleGroup g, {BuilderCatalog? catalog, bool nested = false}) {
  final joiner = ' ${g.join == RuleJoin.all ? l10n.ruleAnd : l10n.ruleOr} ';
  final text = [
    for (final child in g.children)
      switch (child) {
        RuleCondition c => conditionSentence(l10n, c, catalog: catalog),
        RuleGroup inner => groupSentence(l10n, inner, catalog: catalog, nested: true),
      },
  ].join(joiner);
  return nested && g.children.length > 1 ? '($text)' : text;
}

/// "Buy when …" / "Sell when …"
String sideSentence(AppLocalizations l10n, {required bool buy, required RuleGroup group, BuilderCatalog? catalog}) {
  final rules = groupSentence(l10n, group, catalog: catalog);
  return buy ? l10n.ruleSentBuy(rules) : l10n.ruleSentSell(rules);
}

/// القاعدة كلها: جملة لكل جهة فيها شروط
List<String> definitionSentences(AppLocalizations l10n, BuilderDefinition d, {BuilderCatalog? catalog}) => [
      if (d.buy case final g? when g.children.isNotEmpty) sideSentence(l10n, buy: true, group: g, catalog: catalog),
      if (d.sell case final g? when g.children.isNotEmpty) sideSentence(l10n, buy: false, group: g, catalog: catalog),
    ];

/// نص خطأ حقل (محلي، أو نص الخادم متل ما هو)
String ruleErrorText(AppLocalizations l10n, RuleFieldError e) => switch (e.kind) {
      RuleErrorKind.required => l10n.ruleErrRequired,
      RuleErrorKind.notNumber => l10n.labParamErrNumber,
      RuleErrorKind.notInteger => l10n.labParamErrInteger,
      RuleErrorKind.outOfRange => l10n.labParamErrRange(e.min ?? '', e.max ?? ''),
      RuleErrorKind.tooLong => l10n.ruleErrTooLong(e.max ?? '$kCustomNameMax'),
      RuleErrorKind.nameTaken => l10n.ruleErrNameTaken,
      RuleErrorKind.noConditions => l10n.ruleNoConditions,
      RuleErrorKind.tooManyConditions => l10n.ruleErrTooMany(e.max ?? ''),
      RuleErrorKind.unknownIndicator => l10n.ruleErrUnknownIndicator,
      RuleErrorKind.outputRequired => l10n.ruleErrOutput,
      RuleErrorKind.fastNotBelowSlow => l10n.labParamErrFastSlow,
      RuleErrorKind.lowerAboveUpper => l10n.ruleErrLowerUpper,
      RuleErrorKind.server => (e.message == null || e.message!.isEmpty) ? l10n.ruleErrRow : e.message!,
    };
