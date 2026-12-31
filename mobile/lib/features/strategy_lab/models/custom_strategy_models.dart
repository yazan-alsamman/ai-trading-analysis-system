import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_time.dart';
import 'strategy_lab_models.dart';

// ═══════════════════════════════════════════════════════════
// R7d: استراتيجيات المستخدم (USER DECISION 2026-12-13 = B: باني قواعد).
// الشكل من `docs/custom-strategies.md` + `libs/strategies/.../builder.py`:
// `{schema_version: 1, buy?: group, sell?: group, strength, category}`،
// group = `{"all": [...]}` (AND) أو `{"any": [...]}` (OR). الخادم بيتحقّق
// وبيقرّر؛ هون بس: القراءة، الكتابة، تحقّق أوّلي من الـ schema، والمسارات
// (`buy.all[2].right.params.length`) لنربط أخطاء 422 بالحقل الصح.
// ═══════════════════════════════════════════════════════════

/// `custom:<uuid>` = مفتاح استراتيجية المستخدم بكل مكان (preview، backtests)
const String kCustomKeyPrefix = 'custom:';

bool isCustomStrategyKey(String key) => key.startsWith(kCustomKeyPrefix);

/// نوع الطرف: مؤشر / سعر / رقم
enum OperandType { indicator, price, constant }

/// طرف بشرط (`IndicatorOperand` / `PriceOperand` / `ConstantOperand`)
@immutable
final class RuleOperand {
  const RuleOperand._({
    required this.type,
    this.name,
    this.params = const {},
    this.output,
    this.field,
    this.value,
    this.shift = 0,
    this.multiplier = 1,
  });

  const RuleOperand.indicator(String name, {Map<String, num> params = const {}, String? output, int shift = 0, double multiplier = 1})
      : this._(type: OperandType.indicator, name: name, params: params, output: output, shift: shift, multiplier: multiplier);

  const RuleOperand.price(String field, {int shift = 0, double multiplier = 1})
      : this._(type: OperandType.price, field: field, shift: shift, multiplier: multiplier);

  const RuleOperand.constant(double value, {int shift = 0}) : this._(type: OperandType.constant, value: value, shift: shift);

  final OperandType type;

  /// مؤشر: الاسم (`rsi`) + الإعدادات + المخرج (`lower`، null = الوحيد)
  final String? name;
  final Map<String, num> params;
  final String? output;

  /// سعر: `open|high|low|close|volume|hl2|hlc3|ohlc4`
  final String? field;

  /// رقم
  final double? value;

  /// القيمة قبل كم شمعة (0 = هلّق)
  final int shift;

  /// ضرب القيمة (مؤشر / سعر بس؛ 1 = متل ما هي)
  final double multiplier;

  RuleOperand copyWith({Map<String, num>? params, String? output, bool clearOutput = false, int? shift, double? multiplier}) =>
      RuleOperand._(
        type: type,
        name: name,
        params: params ?? this.params,
        output: clearOutput ? null : (output ?? this.output),
        field: field,
        value: value,
        shift: shift ?? this.shift,
        multiplier: multiplier ?? this.multiplier,
      );

  Map<String, Object?> toJson() => switch (type) {
        OperandType.indicator => {
            'type': 'indicator',
            'name': name,
            'params': {for (final e in params.entries) e.key: e.value},
            if (output != null) 'output': output,
            if (shift != 0) 'shift': shift,
            if (multiplier != 1) 'multiplier': multiplier,
          },
        OperandType.price => {
            'type': 'price',
            'field': field,
            if (shift != 0) 'shift': shift,
            if (multiplier != 1) 'multiplier': multiplier,
          },
        OperandType.constant => {
            'type': 'constant',
            'value': value,
            if (shift != 0) 'shift': shift,
          },
      };

  static RuleOperand? fromJson(Object? raw) {
    final j = Json.from(raw);
    if (j == null) return null;
    final shift = j.integer('shift') ?? 0;
    final multiplier = j.number('multiplier') ?? 1;
    switch (j.string('type')) {
      case 'indicator':
        final name = j.string('name');
        if (name == null || name.isEmpty) return null;
        final params = j.object('params');
        return RuleOperand.indicator(
          name,
          params: {
            if (params != null)
              for (final k in params.raw.keys)
                if (params.raw[k] case final num v) k: v,
          },
          output: j.string('output'),
          shift: shift,
          multiplier: multiplier,
        );
      case 'price':
        final field = j.string('field');
        if (field == null) return null;
        return RuleOperand.price(field, shift: shift, multiplier: multiplier);
      case 'constant':
        final value = j.number('value');
        if (value == null) return null;
        return RuleOperand.constant(value, shift: shift);
    }
    return null;
  }

  @override
  bool operator ==(Object other) =>
      other is RuleOperand &&
      other.type == type &&
      other.name == name &&
      mapEquals(other.params, params) &&
      other.output == output &&
      other.field == field &&
      other.value == value &&
      other.shift == shift &&
      other.multiplier == multiplier;

  @override
  int get hashCode => Object.hash(type, name, Object.hashAllUnordered(params.entries.map((e) => (e.key, e.value))), output, field, value, shift, multiplier);
}

/// العامل (نفس نصوص الخادم بـ [api])
enum RuleOp {
  gt('>'),
  lt('<'),
  gte('>='),
  lte('<='),
  crossesAbove('crosses_above'),
  crossesBelow('crosses_below'),
  between('between'),
  rising('rising'),
  falling('falling');

  const RuleOp(this.api);

  final String api;

  /// `{left, op, right}`
  bool get isCompare => index <= RuleOp.crossesBelow.index;

  /// `{op, value, bars}`
  bool get isTrend => this == rising || this == falling;

  static RuleOp? fromApi(String? v) {
    for (final op in values) {
      if (op.api == v) return op;
    }
    return null;
  }
}

/// عقدة بالقاعدة: شرط ([RuleCondition]) أو مجموعة ([RuleGroup])
sealed class RuleNode {
  const RuleNode();

  Map<String, Object?> toJson();

  static RuleNode? fromJson(Object? raw) {
    final j = Json.from(raw);
    if (j == null) return null;
    if (j.raw.containsKey('all') || j.raw.containsKey('any')) return RuleGroup.fromJson(raw);
    return RuleCondition.fromJson(raw);
  }
}

/// AND = `all`، OR = `any`
enum RuleJoin { all, any }

/// شرط واحد: [a] = `left` (مقارنة) أو `value` (between / rising / falling)
@immutable
final class RuleCondition extends RuleNode {
  const RuleCondition({required this.op, required this.a, this.b, this.lower, this.upper, this.bars = 3});

  final RuleOp op;
  final RuleOperand a;

  /// `right` (مقارنة بس)
  final RuleOperand? b;

  /// `lower` / `upper` (between بس)
  final RuleOperand? lower;
  final RuleOperand? upper;

  /// عدد الشموع (rising / falling بس، 1–50)
  final int bars;

  /// تغيير العامل: الطرف الأول بيضل، والباقي افتراضي إذا ناقص
  RuleCondition withOp(RuleOp next) => RuleCondition(
        op: next,
        a: a,
        b: next.isCompare ? (b ?? const RuleOperand.constant(0)) : null,
        lower: next == RuleOp.between ? (lower ?? const RuleOperand.constant(0)) : null,
        upper: next == RuleOp.between ? (upper ?? const RuleOperand.constant(100)) : null,
        bars: bars,
      );

  /// كل الأطراف مع اسم مفتاحها بالـ JSON
  List<(String, RuleOperand)> get operands => [
        (op.isCompare ? 'left' : 'value', a),
        if (op.isCompare && b != null) ('right', b!),
        if (op == RuleOp.between && lower != null) ('lower', lower!),
        if (op == RuleOp.between && upper != null) ('upper', upper!),
      ];

  @override
  Map<String, Object?> toJson() {
    if (op.isCompare) return {'left': a.toJson(), 'op': op.api, 'right': b?.toJson()};
    if (op == RuleOp.between) return {'op': op.api, 'value': a.toJson(), 'lower': lower?.toJson(), 'upper': upper?.toJson()};
    return {'op': op.api, 'value': a.toJson(), 'bars': bars};
  }

  static RuleCondition? fromJson(Object? raw) {
    final j = Json.from(raw);
    final op = RuleOp.fromApi(j?.string('op'));
    if (j == null || op == null) return null;
    if (op.isCompare) {
      final left = RuleOperand.fromJson(j.raw['left']), right = RuleOperand.fromJson(j.raw['right']);
      if (left == null || right == null) return null;
      return RuleCondition(op: op, a: left, b: right);
    }
    final value = RuleOperand.fromJson(j.raw['value']);
    if (value == null) return null;
    if (op == RuleOp.between) {
      final lower = RuleOperand.fromJson(j.raw['lower']), upper = RuleOperand.fromJson(j.raw['upper']);
      if (lower == null || upper == null) return null;
      return RuleCondition(op: op, a: value, lower: lower, upper: upper);
    }
    final bars = j.integer('bars');
    if (bars == null) return null;
    return RuleCondition(op: op, a: value, bars: bars);
  }

  @override
  bool operator ==(Object other) =>
      other is RuleCondition && other.op == op && other.a == a && other.b == b && other.lower == lower && other.upper == upper && other.bars == bars;

  @override
  int get hashCode => Object.hash(op, a, b, lower, upper, bars);
}

/// مجموعة AND / OR (فيها شروط أو مجموعات)
@immutable
final class RuleGroup extends RuleNode {
  const RuleGroup({required this.join, required this.children});

  final RuleJoin join;
  final List<RuleNode> children;

  /// كل أولادها شروط (مسطّحة) = فينا نعدّلها بالتطبيق
  bool get isFlat => children.every((c) => c is RuleCondition);

  List<RuleCondition> get conditions => [for (final c in children) if (c is RuleCondition) c];

  int get conditionCount => children.fold(0, (n, c) => n + (c is RuleGroup ? c.conditionCount : 1));

  @override
  Map<String, Object?> toJson() => {join.name: [for (final c in children) c.toJson()]};

  static RuleGroup? fromJson(Object? raw) {
    final j = Json.from(raw);
    if (j == null) return null;
    final join = j.raw.containsKey('all') ? RuleJoin.all : (j.raw.containsKey('any') ? RuleJoin.any : null);
    final list = join == null ? null : j.raw[join.name];
    if (join == null || list is! List) return null;
    final children = <RuleNode>[];
    for (final item in list) {
      final node = RuleNode.fromJson(item);
      if (node == null) return null;
      children.add(node);
    }
    return RuleGroup(join: join, children: children);
  }

  @override
  bool operator ==(Object other) => other is RuleGroup && other.join == join && listEquals(other.children, children);

  @override
  int get hashCode => Object.hash(join, Object.hashAll(children));
}

/// الإشارات يلي بتطلعها القاعدة: شراء / بيع / الاتنين
enum RuleSides {
  buy,
  sell,
  both;

  bool get hasBuy => this != sell;
  bool get hasSell => this != buy;
}

/// أنواع الاستراتيجية (`category`، مطلوب)
const List<String> kRuleCategories = ['trend', 'mean_reversion', 'breakout', 'momentum'];

/// تعريف Builder كامل
@immutable
final class BuilderDefinition {
  const BuilderDefinition({this.buy, this.sell, this.category, this.strength = 'fixed'});

  final RuleGroup? buy;
  final RuleGroup? sell;

  /// null = لسّا ما اختار (التحقّق بيطلب)
  final String? category;

  /// `fixed` (الافتراضي) | `rule_ratio` - بيضل متل ما انحفظ
  final String strength;

  RuleSides? get sides => switch ((buy != null, sell != null)) {
        (true, true) => RuleSides.both,
        (true, false) => RuleSides.buy,
        (false, true) => RuleSides.sell,
        _ => null,
      };

  /// كل الشروط مسطّحة (مجموعة وحدة لكل جهة) = بينعدّل بالتطبيق
  bool get editable => (buy?.isFlat ?? true) && (sell?.isFlat ?? true);

  int get conditionCount => (buy?.conditionCount ?? 0) + (sell?.conditionCount ?? 0);

  Map<String, Object?> toJson() => {
        'schema_version': 1,
        if (buy != null) 'buy': buy!.toJson(),
        if (sell != null) 'sell': sell!.toJson(),
        'strength': strength,
        'category': category,
      };

  static BuilderDefinition? fromJson(Object? raw) {
    final j = Json.from(raw);
    if (j == null) return null;
    final buy = j.raw['buy'] == null ? null : RuleGroup.fromJson(j.raw['buy']);
    final sell = j.raw['sell'] == null ? null : RuleGroup.fromJson(j.raw['sell']);
    if ((j.raw['buy'] != null && buy == null) || (j.raw['sell'] != null && sell == null)) return null;
    return BuilderDefinition(buy: buy, sell: sell, category: j.string('category'), strength: j.string('strength') ?? 'fixed');
  }

  @override
  bool operator ==(Object other) =>
      other is BuilderDefinition && other.buy == buy && other.sell == sell && other.category == category && other.strength == strength;

  @override
  int get hashCode => Object.hash(buy, sell, category, strength);
}

// ── القائمة والتفاصيل ──────────────────────────────────────────

/// `CustomStrategySummary` (القائمة بلا تعريف)
@immutable
final class CustomStrategySummary {
  const CustomStrategySummary({
    required this.id,
    required this.key,
    required this.name,
    required this.kind,
    required this.version,
    this.description = '',
    this.visibility = kVisibilityPrivate,
    this.updatedAt,
    this.createdAt,
  });

  final String id;

  /// `custom:<uuid>`
  final String key;
  final String name;

  /// `builder` | `composite`
  final String kind;
  final int version;
  final String description;

  /// `private` | `public` (Prompt 15: المشاركة مع المجتمع)
  final String visibility;
  final DateTime? updatedAt;
  final DateTime? createdAt;

  bool get isBuilder => kind == 'builder';

  bool get isPublic => visibility == kVisibilityPublic;

  CustomStrategySummary copyWith({String? name, int? version, String? visibility, DateTime? updatedAt}) => CustomStrategySummary(
        id: id,
        key: key,
        name: name ?? this.name,
        kind: kind,
        version: version ?? this.version,
        description: description,
        visibility: visibility ?? this.visibility,
        updatedAt: updatedAt ?? this.updatedAt,
        createdAt: createdAt,
      );

  static CustomStrategySummary? fromJson(Object? raw) {
    final j = Json.from(raw);
    if (j == null) return null;
    final id = j.string('id'), name = j.string('name');
    if (id == null || id.isEmpty || name == null) return null;
    final key = j.string('key');
    return CustomStrategySummary(
      id: id,
      key: key != null && isCustomStrategyKey(key) ? key : '$kCustomKeyPrefix$id',
      name: name,
      kind: j.string('kind') ?? 'builder',
      version: j.integer('version') ?? 1,
      description: j.string('description') ?? '',
      visibility: j.string('visibility') == kVisibilityPublic ? kVisibilityPublic : kVisibilityPrivate,
      updatedAt: fromIsoUtc(j.raw['updated_at']),
      createdAt: fromIsoUtc(j.raw['created_at']),
    );
  }

  @override
  bool operator ==(Object other) =>
      other is CustomStrategySummary &&
      other.id == id &&
      other.key == key &&
      other.name == name &&
      other.kind == kind &&
      other.version == version &&
      other.visibility == visibility &&
      other.updatedAt == updatedAt;

  @override
  int get hashCode => Object.hash(id, key, name, kind, version, visibility, updatedAt);
}

/// `Visibility` بالخادم (`app.models.custom_strategy`)
const String kVisibilityPrivate = 'private';
const String kVisibilityPublic = 'public';

/// `CustomStrategyRead`: الملخّص + التعريف + بيشتغل؟
@immutable
final class CustomStrategyDetail {
  const CustomStrategyDetail({required this.summary, this.definition, this.valid = true, this.history});

  final CustomStrategySummary summary;

  /// null = composite أو شكل ما منفهمو (بينعرض بالاسم بس)
  final BuilderDefinition? definition;

  /// false = ما عاد يشتغل (عضو انحذف)
  final bool valid;
  final int? history;

  static CustomStrategyDetail? fromJson(Object? raw) {
    final summary = CustomStrategySummary.fromJson(raw);
    final j = Json.from(raw);
    if (summary == null || j == null) return null;
    return CustomStrategyDetail(
      summary: summary,
      definition: summary.isBuilder ? BuilderDefinition.fromJson(j.raw['definition']) : null,
      valid: j.boolean('valid') ?? true,
      history: j.integer('history'),
    );
  }
}

/// `GET /me/custom-strategies` (`Page[CustomStrategySummary]`)
@immutable
final class CustomStrategyPage {
  const CustomStrategyPage({required this.items, required this.total});

  final List<CustomStrategySummary> items;
  final int total;

  static CustomStrategyPage fromJson(Object? raw) {
    final j = Json.from(raw) ?? const Json({});
    final items = mapValid(j.objects('items').map((o) => o.raw), CustomStrategySummary.fromJson);
    return CustomStrategyPage(items: items, total: j.integer('total') ?? items.length);
  }
}

// ── كتالوج الباني (`GET /custom-strategies/schema` → catalog.builder) ──

/// مؤشر بالكتالوج: الإعدادات (نفس شكل [StrategyParamSpec]) + المخرجات
@immutable
final class IndicatorSpec {
  const IndicatorSpec({required this.name, required this.params, required this.outputs, this.title = '', this.category = '', this.levels = const []});

  final String name;
  final String title;
  final String category;
  final List<StrategyParamSpec> params;
  final List<String> outputs;

  /// مستويات معروفة (RSI 30 / 70) - اقتراح للرقم الافتراضي
  final List<double> levels;

  bool get outputRequired => outputs.length > 1;

  Map<String, num> get defaults => {for (final p in params) p.name: p.isInteger ? p.defaultValue.round() : p.defaultValue};

  StrategyParamSpec? param(String name) {
    for (final p in params) {
      if (p.name == name) return p;
    }
    return null;
  }

  static IndicatorSpec? fromJson(Json j) {
    final name = j.string('name');
    if (name == null || name.isEmpty) return null;
    final outputs = [
      for (final o in (j.raw['outputs'] is List ? j.raw['outputs'] as List : const []))
        if (o is String) o,
    ];
    if (outputs.isEmpty) return null;
    return IndicatorSpec(
      name: name,
      title: j.string('title') ?? '',
      category: j.string('category') ?? '',
      params: mapValid(j.objects('params'), StrategyParamSpec.fromJson),
      outputs: outputs,
      levels: [
        for (final l in (j.raw['levels'] is List ? j.raw['levels'] as List : const []))
          if (l is num) l.toDouble(),
      ],
    );
  }
}

/// كل شي بيلزم المحرّر + الحدود (`catalog.builder` + `catalog.limits`)
@immutable
final class BuilderCatalog {
  const BuilderCatalog({
    required this.indicators,
    this.priceFields = const ['open', 'high', 'low', 'close', 'volume', 'hl2', 'hlc3', 'ohlc4'],
    this.ops = RuleOp.values,
    this.categories = kRuleCategories,
    this.maxConditions = 50,
    this.shiftMax = 100,
    this.multiplierMax = 1000,
    this.barsMin = 1,
    this.barsMax = 50,
  });

  final List<IndicatorSpec> indicators;
  final List<String> priceFields;
  final List<RuleOp> ops;
  final List<String> categories;
  final int maxConditions;
  final int shiftMax;
  final double multiplierMax;
  final int barsMin;
  final int barsMax;

  IndicatorSpec? indicator(String? name) {
    for (final i in indicators) {
      if (i.name == name) return i;
    }
    return null;
  }

  static BuilderCatalog? fromJson(Object? raw) {
    final root = Json.from(raw);
    final catalog = root?.object('catalog');
    final builder = catalog?.object('builder');
    if (builder == null) return null;
    final indicators = mapValid(builder.objects('indicators'), IndicatorSpec.fromJson);
    if (indicators.isEmpty) return null;
    final limits = catalog!.object('limits');
    List<String> strings(Object? v) => [for (final s in (v is List ? v : const [])) if (s is String) s];
    final ops = [
      for (final o in builder.objects('ops'))
        if (RuleOp.fromApi(o.string('op')) case final op?) op,
    ];
    final prices = strings(builder.raw['price_fields']);
    final categories = strings(builder.raw['categories']);
    return BuilderCatalog(
      indicators: indicators,
      priceFields: prices.isEmpty ? const ['open', 'high', 'low', 'close', 'volume', 'hl2', 'hlc3', 'ohlc4'] : prices,
      ops: ops.isEmpty ? RuleOp.values : ops,
      categories: categories.isEmpty ? kRuleCategories : categories,
      maxConditions: limits?.integer('max_conditions') ?? 50,
      shiftMax: limits?.object('shift')?.integer('max') ?? 100,
      multiplierMax: limits?.object('multiplier')?.number('max') ?? 1000,
      barsMin: limits?.object('bars')?.integer('min') ?? 1,
      barsMax: limits?.object('bars')?.integer('max') ?? 50,
    );
  }
}

// ── التحقّق ومسارات الأخطاء ────────────────────────────────────

/// أنواع أخطاء الحقول (الخادم = [server] مع نصّه)
enum RuleErrorKind {
  required,
  notNumber,
  notInteger,
  outOfRange,
  tooLong,
  nameTaken,
  noConditions,
  tooManyConditions,
  unknownIndicator,
  outputRequired,
  fastNotBelowSlow,
  lowerAboveUpper,
  server,
}

@immutable
final class RuleFieldError {
  const RuleFieldError(this.kind, {this.min, this.max, this.message});

  final RuleErrorKind kind;
  final String? min;
  final String? max;

  /// نص الخادم (إنجليزي، [RuleErrorKind.server])
  final String? message;

  @override
  bool operator ==(Object other) => other is RuleFieldError && other.kind == kind && other.min == min && other.max == max && other.message == message;

  @override
  int get hashCode => Object.hash(kind, min, max, message);
}

/// مسار شرط: `buy.all[2]`
String conditionPath(String side, RuleJoin join, int index) => '$side.${join.name}[$index]';

/// رقم بلا أصفار زايدة
String formatRuleNumber(num v) {
  if (v == v.roundToDouble() && v.abs() < 1e15) return v.round().toString();
  return v.toString();
}

/// تحقّق طرف (نفس قواعد الخادم): أخطاء بمساراتها تحت [path]
Map<String, RuleFieldError> validateOperand(RuleOperand o, String path, BuilderCatalog catalog) {
  final errors = <String, RuleFieldError>{};
  if (o.shift < 0 || o.shift > catalog.shiftMax) {
    errors['$path.shift'] = RuleFieldError(RuleErrorKind.outOfRange, min: '0', max: '${catalog.shiftMax}');
  }
  if (o.type != OperandType.constant && (o.multiplier <= 0 || o.multiplier > catalog.multiplierMax)) {
    errors['$path.multiplier'] = RuleFieldError(RuleErrorKind.outOfRange, min: '0', max: formatRuleNumber(catalog.multiplierMax));
  }
  switch (o.type) {
    case OperandType.constant:
      if (o.value == null || !o.value!.isFinite) errors['$path.value'] = const RuleFieldError(RuleErrorKind.notNumber);
    case OperandType.price:
      if (!catalog.priceFields.contains(o.field)) errors['$path.field'] = const RuleFieldError(RuleErrorKind.required);
    case OperandType.indicator:
      final spec = catalog.indicator(o.name);
      if (spec == null) {
        errors['$path.name'] = const RuleFieldError(RuleErrorKind.unknownIndicator);
        return errors;
      }
      for (final p in spec.params) {
        final v = o.params[p.name];
        if (v == null) continue; // ناقص = الافتراضي
        if (p.isInteger && v != v.roundToDouble()) {
          errors['$path.params.${p.name}'] = const RuleFieldError(RuleErrorKind.notInteger);
        } else if (v < p.min || v > p.max) {
          errors['$path.params.${p.name}'] = RuleFieldError(RuleErrorKind.outOfRange, min: p.format(p.min), max: p.format(p.max));
        }
      }
      // macd: fast < slow (`registry.resolve`)
      if (spec.name == 'macd') {
        final fast = o.params['fast'] ?? spec.param('fast')?.defaultValue;
        final slow = o.params['slow'] ?? spec.param('slow')?.defaultValue;
        if (fast != null && slow != null && fast >= slow && !errors.containsKey('$path.params.fast')) {
          errors['$path.params.fast'] = const RuleFieldError(RuleErrorKind.fastNotBelowSlow);
        }
      }
      if (o.output == null && spec.outputRequired) {
        errors['$path.output'] = const RuleFieldError(RuleErrorKind.outputRequired);
      } else if (o.output != null && !spec.outputs.contains(o.output)) {
        errors['$path.output'] = const RuleFieldError(RuleErrorKind.outputRequired);
      }
  }
  return errors;
}

/// تحقّق شرط تحت [path] (`buy.all[0]`)
Map<String, RuleFieldError> validateCondition(RuleCondition c, String path, BuilderCatalog catalog) {
  final errors = <String, RuleFieldError>{};
  for (final (key, o) in c.operands) {
    errors.addAll(validateOperand(o, '$path.$key', catalog));
  }
  if (c.op.isTrend && (c.bars < catalog.barsMin || c.bars > catalog.barsMax)) {
    errors['$path.bars'] = RuleFieldError(RuleErrorKind.outOfRange, min: '${catalog.barsMin}', max: '${catalog.barsMax}');
  }
  if (c.op == RuleOp.between &&
      c.lower?.type == OperandType.constant &&
      c.upper?.type == OperandType.constant &&
      (c.lower!.value ?? 0) > (c.upper!.value ?? 0)) {
    errors['$path.lower'] = const RuleFieldError(RuleErrorKind.lowerAboveUpper);
  }
  return errors;
}

/// أطول اسم (`Name` بالـ schema)
const int kCustomNameMax = 60;

/// تحقّق الاستراتيجية كلها قبل الحفظ: الاسم (1–60، مش مكرّر)، النوع، كل جهة
/// فيها شرط، العدد ≤ الحد، وكل شرط
Map<String, RuleFieldError> validateCustomStrategy({
  required String name,
  required BuilderDefinition definition,
  required BuilderCatalog catalog,
  Iterable<String> takenNames = const [],
}) {
  final errors = <String, RuleFieldError>{};
  final trimmed = name.trim();
  if (trimmed.isEmpty) {
    errors['name'] = const RuleFieldError(RuleErrorKind.required);
  } else if (trimmed.length > kCustomNameMax) {
    errors['name'] = const RuleFieldError(RuleErrorKind.tooLong, max: '$kCustomNameMax');
  } else if (takenNames.any((n) => n.trim().toLowerCase() == trimmed.toLowerCase())) {
    errors['name'] = const RuleFieldError(RuleErrorKind.nameTaken);
  }
  if (definition.category == null || !catalog.categories.contains(definition.category)) {
    errors['category'] = const RuleFieldError(RuleErrorKind.required);
  }
  for (final (side, group) in [('buy', definition.buy), ('sell', definition.sell)]) {
    if (group == null) continue;
    if (group.children.isEmpty) {
      errors[side] = const RuleFieldError(RuleErrorKind.noConditions);
      continue;
    }
    for (var i = 0; i < group.children.length; i++) {
      if (group.children[i] case final RuleCondition c) {
        errors.addAll(validateCondition(c, conditionPath(side, group.join, i), catalog));
      }
    }
  }
  if (definition.buy == null && definition.sell == null) errors['buy'] = const RuleFieldError(RuleErrorKind.noConditions);
  if (definition.conditionCount > catalog.maxConditions) {
    errors[''] = RuleFieldError(RuleErrorKind.tooManyConditions, max: '${catalog.maxConditions}');
  }
  return errors;
}

/// أخطاء 422 من `POST` / `PUT` بمساراتها: [ApiException.fieldPaths]
/// (`definition.buy.all[2].right` → `buy.all[2].right`؛ `name` بيضل)
Map<String, RuleFieldError> serverFieldErrors(Object error) {
  if (error is! ApiException || error.statusCode != 422) return const {};
  const prefix = 'definition.';
  return {
    for (final e in error.fieldPaths.entries)
      (e.key.startsWith(prefix) ? e.key.substring(prefix.length) : (e.key == 'definition' ? '' : e.key)):
          RuleFieldError(RuleErrorKind.server, message: e.value),
  };
}

/// أخطاء مسارها تحت شرط ([prefix] = `buy.all[2]`)
Map<String, RuleFieldError> errorsUnder(Map<String, RuleFieldError> errors, String prefix) => {
      for (final e in errors.entries)
        if (e.key == prefix || e.key.startsWith('$prefix.') || e.key.startsWith('$prefix[')) e.key: e.value,
    };

/// حد عدد الاستراتيجيات من 400 ("At most N custom strategies for your role")
int? customLimitFrom(Object error) {
  if (error is! ApiException || error.statusCode != 400) return null;
  final m = RegExp(r'At most (\d+) custom strateg', caseSensitive: false).firstMatch(error.message ?? '');
  return int.tryParse(m?.group(1) ?? '');
}

/// 409 الاسم مستعمل
bool isNameTakenError(Object error) =>
    error is ApiException && error.statusCode == 409 && (error.message ?? '').toLowerCase().contains('with this name');

/// 409 نسخة قديمة (حدا عدّل من جهاز تاني)
bool isVersionConflict(Object error) =>
    error is ApiException && error.statusCode == 409 && (error.message ?? '').toLowerCase().contains('another client');

/// 409 مستعملة بتركيبة (composite)
bool isUsedByCompositeError(Object error) =>
    error is ApiException && error.statusCode == 409 && (error.message ?? '').toLowerCase().contains('composite');


// ── Prompt 15: معرض المجتمع (`GET /custom-strategies/public`) ──────────

/// `Author`: الاسم المعروض والدور (بلا معرّف مستخدم)
@immutable
final class StrategyAuthor {
  const StrategyAuthor({required this.displayName, required this.role});

  final String displayName;

  /// `trader` | `analyst` | `expert` | `admin` (كما يرسله الخادم)
  final String role;
}

/// `PublicCustomStrategy`: استراتيجية عامة كما يراها الآخرون
@immutable
final class PublicStrategy {
  const PublicStrategy({
    required this.id,
    required this.key,
    required this.name,
    required this.kind,
    required this.author,
    this.description = '',
    this.version = 1,
    this.definition,
    this.memberCount = 0,
    this.updatedAt,
  });

  final String id;
  final String key;
  final String name;
  final String kind;
  final String description;
  final int version;
  final StrategyAuthor author;

  /// Builder فقط (composite = null)
  final BuilderDefinition? definition;

  /// composite: عدد الأعضاء (للملخّص)
  final int memberCount;
  final DateTime? updatedAt;

  bool get isBuilder => kind == 'builder';

  static PublicStrategy? fromJson(Object? raw) {
    final j = Json.from(raw);
    if (j == null) return null;
    final id = j.string('id'), name = j.string('name');
    if (id == null || id.isEmpty || name == null) return null;
    final author = j.object('author');
    final kind = j.string('kind') ?? 'builder';
    final def = Json.from(j.raw['definition']);
    final key = j.string('key');
    return PublicStrategy(
      id: id,
      key: key != null && isCustomStrategyKey(key) ? key : '$kCustomKeyPrefix$id',
      name: name,
      kind: kind,
      description: j.string('description') ?? '',
      version: j.integer('version') ?? 1,
      author: StrategyAuthor(displayName: author?.string('display_name') ?? '', role: author?.string('role') ?? 'trader'),
      definition: kind == 'builder' ? BuilderDefinition.fromJson(j.raw['definition']) : null,
      memberCount: kind == 'composite' ? (def?.raw['members'] is List ? (def!.raw['members'] as List).length : 0) : 0,
      updatedAt: fromIsoUtc(j.raw['updated_at']),
    );
  }
}

/// `Page[PublicCustomStrategy]`
@immutable
final class PublicStrategyPage {
  const PublicStrategyPage({required this.items, required this.total, required this.offset, required this.received});

  final List<PublicStrategy> items;
  final int total;
  final int offset;

  /// عدد العناصر المستلمة (حتى غير المقروءة) لحساب الصفحة التالية
  final int received;

  int get nextOffset => offset + received;
  bool get hasMore => received > 0 && nextOffset < total;

  static PublicStrategyPage fromJson(Object? raw) {
    final j = Json.from(raw) ?? const Json({});
    final rawItems = j.objects('items');
    final items = mapValid(rawItems.map((o) => o.raw), PublicStrategy.fromJson);
    return PublicStrategyPage(
      items: items,
      total: j.integer('total') ?? items.length,
      offset: j.integer('offset') ?? 0,
      received: rawItems.length,
    );
  }
}

/// `ValidateResponse`: `{valid, errors[], history, ...}` (دائمًا 200)
@immutable
final class StrategyValidation {
  const StrategyValidation({required this.valid, this.errors = const {}, this.history});

  final bool valid;

  /// المسار (`buy.all[2].right.params.length`) → خطأ الخادم بنصّه
  final Map<String, RuleFieldError> errors;
  final int? history;

  static StrategyValidation fromJson(Object? raw) {
    final j = Json.from(raw);
    if (j == null) throw const ApiException(ApiErrorKind.server, message: 'bad validation');
    final errors = <String, RuleFieldError>{};
    for (final e in j.objects('errors')) {
      final path = e.string('path') ?? '';
      // أول خطأ لكل مسار (الخادم يرتّبها: البنية أولًا)
      errors.putIfAbsent(path, () => RuleFieldError(RuleErrorKind.server, message: e.string('message')));
    }
    final valid = j.boolean('valid') ?? errors.isEmpty;
    return StrategyValidation(valid: valid && errors.isEmpty, errors: errors, history: j.integer('history'));
  }
}

/// تعذّر الوصول إلى `/validate` (بلا اتصال، مهلة، 5xx، 429): الحفظ بالفحص المحلي
bool isValidationUnreachable(Object error) =>
    error is! ApiException ||
    error.isOffline ||
    error.kind == ApiErrorKind.server ||
    error.kind == ApiErrorKind.rateLimited ||
    error.kind == ApiErrorKind.unknown;

/// أخطاء `/validate` بالمكان يلي بينعرض: مسار تحت شرط موجود (`buy.all[2]…`)
/// بيضل متل ما هو (الصف + الحقل بالورقة)؛ `name` / `category` / `buy` / `sell` /
/// `''` متل ما هي؛ مسار تاني تحت جهة (`buy.all`، شرط مش موجود) = خطأ الجهة؛
/// والباقي (`strength`، `schema_version`…) = الخطأ العام (`''`). أكتر من خطأ
/// بنفس المكان = النصوص مع بعض.
Map<String, RuleFieldError> placeValidationErrors(Map<String, RuleFieldError> errors, BuilderDefinition definition) {
  final placed = <String, RuleFieldError>{};
  void add(String key, RuleFieldError e) {
    final prev = placed[key];
    placed[key] = prev == null || prev.message == null || e.message == null || prev.message == e.message
        ? (prev ?? e)
        : RuleFieldError(RuleErrorKind.server, message: '${prev.message}\n${e.message}');
  }

  final condition = RegExp(r'^(buy|sell)\.(all|any)\[(\d+)\]');
  for (final MapEntry(key: path, value: e) in errors.entries) {
    if (const {'', 'name', 'category', 'buy', 'sell'}.contains(path)) {
      add(path, e);
      continue;
    }
    if (condition.firstMatch(path) case final m?) {
      final group = m.group(1) == 'buy' ? definition.buy : definition.sell;
      final index = int.parse(m.group(3)!);
      if (group != null && group.join.name == m.group(2) && index < group.children.length) {
        add(path, e);
        continue;
      }
    }
    if (path.startsWith('buy.') || path.startsWith('buy[')) {
      add('buy', e);
    } else if (path.startsWith('sell.') || path.startsWith('sell[')) {
      add('sell', e);
    } else {
      add('', e);
    }
  }
  return placed;
}
