import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/strategy_lab/data/custom_strategies_repository.dart';
import 'package:trading_app/features/strategy_lab/models/custom_strategy_models.dart';

// R7d: استراتيجيات المستخدم بالذاكرة (ولا شبكة). الأشكال من العقد
// (`CustomStrategySummary` / `CustomStrategyRead` / `GET /custom-strategies/schema`).

Map<String, Object?> _param(String name, String type, num def, num min, num max, String title) =>
    {'name': name, 'type': type, 'default': def, 'min': min, 'max': max, 'title': title};

/// `GET /custom-strategies/schema` (جزء من الكتالوج الحقيقي، نفس الشكل)
Map<String, Object?> schemaJson() => {
      'schema_version': 1,
      'json_schema': {'builder': {}, 'composite': {}},
      'catalog': {
        'schema_version': 1,
        'kinds': ['builder', 'composite'],
        'builder': {
          'operand_types': ['indicator', 'price', 'constant'],
          'indicators': [
            {
              'name': 'ema',
              'title': 'Exponential Moving Average',
              'category': 'trend',
              'params': [_param('length', 'int', 20, 1, 1000, 'Length')],
              'outputs': ['ema'],
              'output_required': false,
              'levels': [],
            },
            {
              'name': 'macd',
              'title': 'MACD',
              'category': 'trend',
              'params': [
                _param('fast', 'int', 12, 1, 1000, 'Fast length'),
                _param('slow', 'int', 26, 1, 1000, 'Slow length'),
                _param('signal', 'int', 9, 1, 1000, 'Signal length'),
              ],
              'outputs': ['macd', 'signal', 'histogram'],
              'output_required': true,
              'levels': [0.0],
            },
            {
              'name': 'rsi',
              'title': 'Relative Strength Index',
              'category': 'momentum',
              'params': [_param('length', 'int', 14, 1, 1000, 'Length')],
              'outputs': ['rsi'],
              'output_required': false,
              'levels': [30.0, 70.0],
            },
            {
              'name': 'bollinger',
              'title': 'Bollinger Bands',
              'category': 'volatility',
              'params': [_param('length', 'int', 20, 1, 1000, 'Length'), _param('std', 'float', 2.0, 0.1, 10.0, 'Standard deviations')],
              'outputs': ['upper', 'middle', 'lower'],
              'output_required': true,
              'levels': [],
            },
            {
              'name': 'volume_sma',
              'title': 'Volume SMA',
              'category': 'volume',
              'params': [_param('length', 'int', 20, 1, 1000, 'Length')],
              'outputs': ['volume_sma'],
              'output_required': false,
              'levels': [],
            },
            {
              'name': 'obv',
              'title': 'On-Balance Volume',
              'category': 'volume',
              'params': [],
              'outputs': ['obv'],
              'output_required': false,
              'levels': [],
            },
          ],
          'price_fields': ['open', 'high', 'low', 'close', 'volume', 'hl2', 'hlc3', 'ohlc4'],
          'ops': [
            for (final op in ['>', '<', '>=', '<=', 'crosses_above', 'crosses_below'])
              {'op': op, 'title': op, 'operands': ['left', 'right']},
            {'op': 'between', 'title': 'is between (inclusive)', 'operands': ['value', 'lower', 'upper']},
            {'op': 'rising', 'title': 'is rising', 'operands': ['value'], 'bars': {'min': 1, 'max': 50}},
            {'op': 'falling', 'title': 'is falling', 'operands': ['value'], 'bars': {'min': 1, 'max': 50}},
          ],
          'groups': ['all', 'any'],
          'strengths': ['fixed', 'rule_ratio'],
          'categories': ['trend', 'mean_reversion', 'breakout', 'momentum'],
        },
        'composite': {'modes': ['all', 'any', 'majority', 'weighted'], 'strategies': [], 'custom_ref': 'custom:<uuid>'},
        'limits': {
          'max_depth': 3,
          'max_conditions': 50,
          'shift': {'min': 0, 'max': 100},
          'multiplier': {'min_exclusive': 0, 'max': 1000.0, 'default': 1},
          'bars': {'min': 1, 'max': 50},
          'members': {'min': 2, 'max': 5},
          'window': {'min': 1, 'max': 20},
          'threshold': {'min_exclusive': 0, 'max': 1},
          'max_nesting': 3,
        },
      },
    };

/// تعريف مخزّن (مطبّع متل الخادم): شراء RSI(14) < 30 و Close > EMA(200)، بيع RSI > 70
Map<String, Object?> rsiEmaDefinition() => {
      'schema_version': 1,
      'buy': {
        'all': [
          {
            'left': {'type': 'indicator', 'name': 'rsi', 'params': {'length': 14}, 'output': 'rsi', 'shift': 0, 'multiplier': 1.0},
            'op': '<',
            'right': {'type': 'constant', 'value': 30.0, 'shift': 0},
          },
          {
            'left': {'type': 'price', 'field': 'close', 'shift': 0, 'multiplier': 1.0},
            'op': '>',
            'right': {'type': 'indicator', 'name': 'ema', 'params': {'length': 200}, 'output': 'ema', 'shift': 0, 'multiplier': 1.0},
          },
        ],
      },
      'sell': {
        'any': [
          {
            'left': {'type': 'indicator', 'name': 'rsi', 'params': {'length': 14}, 'output': 'rsi', 'shift': 0, 'multiplier': 1.0},
            'op': '>',
            'right': {'type': 'constant', 'value': 70.0, 'shift': 0},
          },
        ],
      },
      'strength': 'fixed',
      'category': 'mean_reversion',
    };

/// `CustomStrategySummary`
Map<String, Object?> summaryJson({
  String id = 'cs-1',
  String name = 'RSI dip',
  String kind = 'builder',
  int version = 1,
  String updatedAt = '2026-12-13T10:05:00Z',
  String createdAt = '2026-12-10T08:00:00Z',
  String visibility = 'private',
}) =>
    {
      'id': id,
      'key': 'custom:$id',
      'name': name,
      'description': '',
      'kind': kind,
      'visibility': visibility,
      'version': version,
      'definition_hash': 'h$version',
      'cloned_from': null,
      'created_at': createdAt,
      'updated_at': updatedAt,
    };

/// `CustomStrategyRead`
Map<String, Object?> readJson({
  String id = 'cs-1',
  String name = 'RSI dip',
  int version = 1,
  Map<String, Object?>? definition,
  bool valid = true,
  String kind = 'builder',
  String createdAt = '2026-12-10T08:00:00Z',
  String visibility = 'private',
}) =>
    {
      ...summaryJson(id: id, name: name, version: version, kind: kind, createdAt: createdAt, visibility: visibility),
      'definition': definition ?? rsiEmaDefinition(),
      'valid': valid,
      'errors': [],
      'history': 1402,
      'usage': {'activations': 0, 'active_activations': 0, 'backtests': 0, 'composites': 0},
    };

/// Prompt 15: `PublicCustomStrategy` (بلا معرّف المستخدم)
Map<String, Object?> publicJson({
  String id = 'pub-1',
  String name = 'Gold dip',
  String author = 'Lina Haddad',
  String role = 'expert',
  String kind = 'builder',
  Map<String, Object?>? definition,
  String updatedAt = '2026-12-20T09:30:00Z',
}) =>
    {
      'id': id,
      'key': 'custom:$id',
      'name': name,
      'description': '',
      'kind': kind,
      'definition': definition ??
          (kind == 'builder'
              ? rsiEmaDefinition()
              : {
                  'schema_version': 1,
                  'mode': 'all',
                  'members': [
                    {'ref': 'rsi_reversal', 'weight': 1.0},
                    {'ref': 'ma_crossover', 'weight': 1.0},
                  ],
                }),
      'version': 1,
      'author': {'display_name': author, 'role': role},
      'created_at': '2026-12-01T08:00:00Z',
      'updated_at': updatedAt,
    };

/// `ValidateResponse`
Map<String, Object?> validateJson({List<(String, String)> errors = const [], int? history = 216}) => {
      'valid': errors.isEmpty,
      'errors': [
        for (final (path, message) in errors) {'path': path, 'loc': path.split('.'), 'message': message},
      ],
      'history': errors.isEmpty ? history : null,
      'definition': null,
      'definition_hash': errors.isEmpty ? 'hash' : null,
    };

class FakeCustomStrategiesRepository implements CustomStrategiesRepository {
  FakeCustomStrategiesRepository({
    List<Map<String, Object?>>? strategies,
    this.listError,
    this.schemaError,
    List<Map<String, Object?>>? public,
  })  : strategies = strategies ?? [],
        public = public ?? [];

  /// Prompt 15: المعرض العام (الأحدث أولًا)
  final List<Map<String, Object?>> public;
  Object? publicError;

  /// فشل الصفحات بعد الأولى بس
  Object? publicMoreError;
  Object? cloneError;

  /// رد `/validate` (null = صالح)، أو فشل الطلب
  Map<String, Object?>? validateReply;
  Object? validateError;
  Object? visibilityError;
  final List<({int limit, int offset})> publicPages = [];
  final List<Map<String, Object?>> validated = [];
  final List<({String id, String visibility})> visibilityChanges = [];

  /// `CustomStrategyRead` لكل استراتيجية (القائمة = ملخّصها)
  final List<Map<String, Object?>> strategies;
  Object? listError;
  Object? schemaError;
  Object? saveError;
  Object? deleteError;
  Object? getError;

  final List<String> calls = [];
  final List<Map<String, Object?>> created = [];
  final List<({String id, int version, String name, Map<String, Object?> definition})> replaced = [];
  final List<String> deleted = [];
  int _next = 100;

  Map<String, Object?>? _byId(String id) {
    for (final s in strategies) {
      if (s['id'] == id) return s;
    }
    return null;
  }

  @override
  Future<BuilderCatalog> schema() async {
    calls.add('schema');
    if (schemaError case final e?) throw e;
    return BuilderCatalog.fromJson(schemaJson())!;
  }

  @override
  Future<CustomStrategyPage> list({int limit = kCustomStrategiesPage, int offset = 0}) async {
    calls.add('list');
    if (listError case final e?) throw e;
    return CustomStrategyPage.fromJson({
      'items': [for (final s in strategies) {for (final e in s.entries) if (e.key != 'definition' && e.key != 'valid' && e.key != 'errors' && e.key != 'history' && e.key != 'usage') e.key: e.value}],
      'total': strategies.length,
      'limit': limit,
      'offset': offset,
    });
  }

  @override
  Future<CustomStrategyDetail> get(String id) async {
    calls.add('get:$id');
    if (getError case final e?) throw e;
    final s = _byId(id);
    if (s == null) throw const ApiException(ApiErrorKind.notFound, statusCode: 404);
    return CustomStrategyDetail.fromJson(s)!;
  }

  @override
  Future<CustomStrategyDetail> create({required String name, required BuilderDefinition definition, String? visibility}) async {
    calls.add('create');
    if (saveError case final e?) throw e;
    final body = {'name': name, 'kind': 'builder', 'definition': definition.toJson(), if (visibility != null) 'visibility': visibility};
    created.add(body);
    final id = 'cs-${_next++}';
    final read = readJson(
      id: id,
      name: name,
      definition: definition.toJson(),
      createdAt: '2026-12-13T12:00:00Z',
      visibility: visibility ?? 'private',
    );
    strategies.add(read);
    return CustomStrategyDetail.fromJson(read)!;
  }

  @override
  Future<CustomStrategyDetail> replace(String id, {required int version, required String name, required BuilderDefinition definition}) async {
    calls.add('replace:$id');
    if (saveError case final e?) throw e;
    replaced.add((id: id, version: version, name: name, definition: definition.toJson()));
    final i = strategies.indexWhere((s) => s['id'] == id);
    final read = readJson(
      id: id,
      name: name,
      version: version + 1,
      definition: definition.toJson(),
      visibility: i >= 0 ? (strategies[i]['visibility'] as String? ?? 'private') : 'private',
    );
    if (i >= 0) strategies[i] = read;
    return CustomStrategyDetail.fromJson(read)!;
  }

  @override
  Future<CustomStrategyDetail> rename(String id, String name) async {
    calls.add('rename:$id');
    if (saveError case final e?) throw e;
    final i = strategies.indexWhere((s) => s['id'] == id);
    strategies[i] = {...strategies[i], 'name': name};
    return CustomStrategyDetail.fromJson(strategies[i])!;
  }

  @override
  Future<void> delete(String id) async {
    calls.add('delete:$id');
    if (deleteError case final e?) throw e;
    deleted.add(id);
    strategies.removeWhere((s) => s['id'] == id);
  }

  @override
  Future<CustomStrategyDetail> duplicate(String id) async {
    calls.add('clone:$id');
    if (saveError case final e?) throw e;
    final source = _byId(id)!;
    final copyId = 'cs-${_next++}';
    final read = {...source, 'id': copyId, 'key': 'custom:$copyId', 'name': '${source['name']} (copy)', 'cloned_from': id};
    strategies.add(read);
    return CustomStrategyDetail.fromJson(read)!;
  }

  @override
  Future<CustomStrategyDetail> setVisibility(String id, String visibility) async {
    calls.add('visibility:$id');
    if (visibilityError case final e?) throw e;
    visibilityChanges.add((id: id, visibility: visibility));
    final i = strategies.indexWhere((s) => s['id'] == id);
    strategies[i] = {...strategies[i], 'visibility': visibility};
    return CustomStrategyDetail.fromJson(strategies[i])!;
  }

  @override
  Future<StrategyValidation> validate(BuilderDefinition definition, {String? id}) async {
    calls.add('validate');
    validated.add({'kind': 'builder', 'definition': definition.toJson(), if (id != null) 'id': id});
    if (validateError case final e?) throw e;
    return StrategyValidation.fromJson(validateReply ?? validateJson());
  }

  @override
  Future<PublicStrategyPage> publicList({int limit = kPublicStrategiesPage, int offset = 0}) async {
    calls.add('public:$offset');
    publicPages.add((limit: limit, offset: offset));
    if (publicError case final e?) throw e;
    if (offset > 0 && publicMoreError != null) throw publicMoreError!;
    final end = (offset + limit).clamp(0, public.length);
    return PublicStrategyPage.fromJson({
      'items': offset >= public.length ? [] : public.sublist(offset, end),
      'total': public.length,
      'limit': limit,
      'offset': offset,
    });
  }

  @override
  Future<CustomStrategyDetail> clonePublic(String id) async {
    calls.add('clonePublic:$id');
    if (cloneError case final e?) throw e;
    final source = public.firstWhere((p) => p['id'] == id);
    final copyId = 'cs-${_next++}';
    final read = readJson(
      id: copyId,
      name: source['name']! as String,
      definition: source['kind'] == 'builder' ? Map<String, Object?>.from(source['definition']! as Map) : null,
      kind: source['kind']! as String,
      createdAt: '2026-12-21T10:00:00Z',
    );
    strategies.add({...read, 'cloned_from': id});
    return CustomStrategyDetail.fromJson(read)!;
  }
}
