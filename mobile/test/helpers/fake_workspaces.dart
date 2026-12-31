import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/workspaces/data/workspaces_repository.dart';
import 'package:trading_app/features/workspaces/models/workspace.dart';

/// خادم مساحات عمل بالذاكرة (`/me/workspaces`): نسخة متفائلة متل الخادم
/// (PUT بنسخة قديمة = 409). [off] = كل طلب 503 (المزامنة مش شغّالة).
final class FakeWorkspacesServer implements WorkspacesRepository {
  FakeWorkspacesServer([List<Workspace>? workspaces]) : _items = [...?workspaces];

  FakeWorkspacesServer.off()
      : _items = [],
        failWith = const ApiException(ApiErrorKind.server, statusCode: 503);

  final List<Workspace> _items;

  /// كل طلب بيفشل بهالخطأ (null = شغّال)
  ApiException? failWith;

  /// كم PUT جايين لازم يرجعوا 409 (جهاز تاني غيّر بالنص)
  int conflictsAhead = 0;

  /// بيصير قبل الـ 409 (متل جهاز تاني حفظ): بيغيّر المساحة عالخادم
  void Function(FakeWorkspacesServer server, String id)? onConflict;

  final List<({String id, Map<String, Object?> state, int version})> puts = [];
  int gets = 0;

  Workspace byId(String id) => _items.firstWhere((w) => w.id == id);

  /// تغيير عالخادم من "جهاز تاني" (النسخة + 1)
  void serverEdit(String id, Map<String, Object?> state) {
    final i = _items.indexWhere((w) => w.id == id);
    final w = _items[i];
    _items[i] = Workspace(id: w.id, name: w.name, isDefault: w.isDefault, version: w.version + 1, state: state);
  }

  void _check() {
    if (failWith case final error?) throw error;
  }

  @override
  Future<List<WorkspaceSummary>> list() async {
    _check();
    return [for (final w in _items) w.summary];
  }

  @override
  Future<Workspace> get(String id) async {
    _check();
    gets++;
    final i = _items.indexWhere((w) => w.id == id);
    if (i < 0) throw const ApiException(ApiErrorKind.notFound, statusCode: 404);
    return _items[i];
  }

  @override
  Future<Workspace> put(String id, {required Map<String, Object?> state, required int version}) async {
    _check();
    puts.add((id: id, state: state, version: version));
    if (conflictsAhead > 0) {
      conflictsAhead--;
      onConflict?.call(this, id);
      throw const ApiException(ApiErrorKind.conflict, statusCode: 409);
    }
    final i = _items.indexWhere((w) => w.id == id);
    final w = _items[i];
    if (w.version != version) throw const ApiException(ApiErrorKind.conflict, statusCode: 409);
    final next = Workspace(id: w.id, name: w.name, isDefault: w.isDefault, version: w.version + 1, state: state);
    _items[i] = next;
    return next;
  }
}

/// state كامل متل الويب: لوحتين، رسومات، قائمة متابعة، حقول للقراءة بس
Map<String, Object?> webState({String timeframe = '1h', String chartType = 'candles', List<Object?>? indicators}) => {
      'layout': {'type': '1x2', 'sizes': [0.6, 0.4]},
      'sync': {'crosshair': true, 'timeframe': false, 'instrument': false},
      'panels': [
        {
          'id': 'p1',
          'instrument_id': '76aa70d6-069f-42a3-8500-ff324f4da1d1',
          'timeframe': timeframe,
          'chart_type': chartType,
          'indicators': indicators ??
              [
                {'id': 'i1', 'name': 'ema', 'params': {'length': 20}, 'visible': true, 'color': '#2962FF'},
                {'id': 'i2', 'name': 'rsi', 'params': {'length': 14}, 'visible': true, 'color': '#7E57C2'},
                {'id': 'i3', 'name': 'stoch', 'params': {'k': 14, 'd': 3, 'smooth_k': 3}, 'visible': true, 'color': null},
              ],
          'strategies': [
            {'id': 's1', 'strategy_key': 'ma_crossover', 'params': {'fast': 9, 'slow': 21}, 'visible': true},
          ],
          'drawings': [
            {
              'id': 'd1',
              'type': 'trendline',
              'points': [
                {'time': 1760000000, 'price': 65000.5},
                {'time': 1760086400, 'price': 67250.0},
              ],
              'style': {'color': '#2196F3', 'width': 1},
              'text': null,
            },
          ],
          'instrument': {'id': '76aa70d6-069f-42a3-8500-ff324f4da1d1', 'symbol': 'XAU/USD', 'source': 'x', 'is_active': true},
          'unavailable': false,
        },
        {
          'id': 'p2',
          'instrument_id': '0b9d0000-0000-0000-0000-000000000000',
          'timeframe': '15m',
          'chart_type': 'line',
          'indicators': [],
          'strategies': [],
          'drawings': [],
        },
      ],
      'watchlist': ['76aa70d6-069f-42a3-8500-ff324f4da1d1'],
      'active_panel': 'p1',
      'future_field': {'kept': true},
    };

Workspace fakeWorkspace({
  String id = 'w1',
  String name = 'Main',
  bool isDefault = true,
  int version = 3,
  Map<String, Object?>? state,
}) =>
    Workspace(id: id, name: name, isDefault: isDefault, version: version, state: state ?? webState());
