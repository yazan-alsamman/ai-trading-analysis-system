import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:flutter/foundation.dart';

import 'auth_interceptor.dart' show RefreshResult;

// ═══════════════════════════════════════════════════════════
// RealtimeClient - الـ WebSocket الوحيد للتطبيق (R5، HANDOFF §6e)
// ═══════════════════════════════════════════════════════════
//
// العقد: docs/websocket.md + docs/api/asyncapi.yaml (بيربحوا على BACKEND_GUIDE).
// - العنوان: `ws://<host>/ws/market?token=<access JWT>` (wss مع https). الـ token
//   بالـ query: ولا مرة بالـ logs ولا الأخطاء ([redactToken]).
// - العميل: `{"op":"subscribe"|"unsubscribe","topic":"candles","instrument_id","timeframe"}`
//   و `{"op":"ping"}` كل ~30 ث (السيرفر بيسكّر بعد 75 ث بلا ولا frame، 1001).
// - السيرفر: `subscribed`، `snapshot` (آخر شمعة أو null)، `candle` (الشمعة الحالية
//   لسّا عم تتشكّل؛ `time` جديد = شمعة جديدة)، `pong`، `heartbeat` كل 25 ث، `error`.
//   كل topic بيوصل بحقل `topic` (مثلًا `candles:<uuid>:1m`). أي frame غلط بينرمى.
// - الإغلاق: 4401 = token غلط/منتهي (refresh ثم إعادة اتصال)، 4429 = اتصالات كتير
//   (انتظار ≥ 3 ث، السيرفر ما بيعطي مدة)، غيرهن = إعادة اتصال بـ backoff
//   1 → 2 → 4 … حتى 30 ث + jitter، بيرجع لـ 1 ث بعد اتصال سليم.
// - الاشتراكات بتنحسب لكل topic (ref-count): أول مستمع بيفتح الاتصال (lazy)،
//   وبعد آخر واحد بيتسكّر بعد [RealtimeClient.idleDisconnectAfter]. بعد كل إعادة
//   اتصال كل الـ topics بتنبعت من جديد (السيرفر ما بيتذكّرها).
// - [RealtimeClient.setActive]: false (خلفية / بلا نت) = سكّر وما في إعادة اتصال؛
//   true = اتصال جديد واشتراك من جديد. [RealtimeClient.dispose] (تسجيل خروج) = خلص.
// - R6c: topic `chat` لكل محادثة (`{"op":"subscribe","topic":"chat","conversation_id"}`،
//   الأحداث `chat_message` / `chat_message_updated` / `chat_read` / `chat_typing` على
//   `chat:<id>`) + `{"op":"typing","conversation_id"}` ([RealtimeClient.sendTyping]).
//   بعد كل إعادة اشتراك (اتصال جديد بعد انقطاع / خلفية) كل topic كان مشترك قبل
//   بياخد frame محلي `{"type": kRealtimeResubscribed}`: المستمع بيجيب يلي فاته مرة وحدة.
// - R6d: topic المستخدم ([RealtimeTopic.user]): السيرفر بيبعت `notification` و
//   `price_alert` على `user:<id>` لحالو (ما في subscribe، docs/websocket.md). الاستماع
//   عليه بيحسب متل أي topic، فطالما في مستمع (الـ shell: المستخدم داخل) الـ socket
//   مفتوح بالواجهة ومع نت، حتى بلا سوق ولا محادثة.
// - R7a: topic `ai_setups` لكل أداة حقيقية (`{"op":"subscribe","topic":"ai_setups",
//   "instrument_id"}`، الـ frames `ai_setup` على `ai:setups:<id>`) طول ما تبويب Signals أو
//   شاشة الأداة مفتوحين.

/// حالة الاتصال (الشارة: connecting / reconnecting / Live)
enum RealtimeState { idle, connecting, connected, reconnecting, closed }

/// كود الإغلاق: الـ token مرفوض أو منتهي (docs/websocket.md)
const int kRealtimeUnauthorized = 4401;

/// كود الإغلاق: اتصالات كتير أو بسرعة (انتظار ≥ 3 ث)
const int kRealtimeRateLimited = 4429;

/// R6c: frame محلي (مش من السيرفر) بيوصل لمستمعي topic بعد ما ينبعت اشتراكه من
/// جديد على اتصال جديد: يلي انبعت وقت الانقطاع ضاع، فالمستمع بيجيبه بالـ REST.
const String kRealtimeResubscribed = 'realtime_resubscribed';

final RegExp _secretParam = RegExp(r'''((?:access_|refresh_)?token|api_key)=[^&#\s"']*''', caseSensitive: false);

/// بيشيل أي token من نص (عنوان، خطأ، log): `token=…` → `token=<redacted>`،
/// وكمان [secret] نفسه إذا موجود بأي مكان.
String redactToken(String text, [String? secret]) {
  var out = text.replaceAllMapped(_secretParam, (m) => '${m[1]}=<redacted>');
  if (secret != null && secret.isNotEmpty) out = out.replaceAll(secret, '<redacted>');
  return out;
}

/// topic واحد على الـ socket (المفتاح = نفس `topic` يلي السيرفر بيرجّعه)
@immutable
final class RealtimeTopic {
  const RealtimeTopic._(this.key, this._fields);

  /// R6d: topic المستخدم نفسه (`user:<id>`، تلقائي): `notification`، `price_alert`.
  /// ما بينبعتلو subscribe ولا unsubscribe؛ الاستماع بس بيخلّي الـ socket مفتوح.
  static const RealtimeTopic user = RealtimeTopic._(userKey, null);

  /// مفتاح [user] (المحلي؛ السيرفر بيكتب `user:<uuid>`)
  static const String userKey = 'user';

  /// أنواع الـ frames يلي بتوصل على topic المستخدم وبتهمّ التطبيق
  static const Set<String> userFrameTypes = {'notification', 'price_alert'};

  /// `candles:<instrument_id>:<timeframe>` - الـ id من الخادم بس، ولا مرة بالكود
  factory RealtimeTopic.candles(String instrumentId, String timeframe) => RealtimeTopic._(
        'candles:$instrumentId:$timeframe',
        {'topic': 'candles', 'instrument_id': instrumentId, 'timeframe': timeframe},
      );

  /// R7a: تغييرات حالة الـ AI setups لأداة: السيرفر بيكتبها `ai:setups:<instrument_id>`
  /// (docs/notifications.md "Live view")؛ الـ id من الخادم بس
  factory RealtimeTopic.aiSetups(String instrumentId) => RealtimeTopic._(
        '$aiSetupsPrefix$instrumentId',
        {'topic': 'ai_setups', 'instrument_id': instrumentId},
      );

  /// بادئة مفتاح [RealtimeTopic.aiSetups]
  static const String aiSetupsPrefix = 'ai:setups:';

  /// R6c: محادثة خبير `chat:<conversation_id>` (المشاركين والأدمن بس، غير هيك
  /// السيرفر بيرجع `error` `forbidden`)
  factory RealtimeTopic.chat(String conversationId) => RealtimeTopic._(
        'chat:$conversationId',
        {'topic': 'chat', 'conversation_id': conversationId},
      );

  final String key;
  final Map<String, Object?>? _fields;

  /// null = topic تلقائي ([user]): ما في شي ينبعت
  String? get subscribeFrame => _fields == null ? null : jsonEncode({'op': 'subscribe', ..._fields});
  String? get unsubscribeFrame => _fields == null ? null : jsonEncode({'op': 'unsubscribe', ..._fields});

  @override
  bool operator ==(Object other) => other is RealtimeTopic && other.key == key;

  @override
  int get hashCode => key.hashCode;

  @override
  String toString() => 'RealtimeTopic($key)';
}

/// socket مفتوح (الحقيقي [connectIoWebSocket]، والاختبارات fake)
abstract interface class RealtimeChannel {
  /// الـ text frames من السيرفر؛ done = الـ socket تسكّر
  Stream<String> get frames;

  /// كود الإغلاق بعد ما يتسكّر (null = لسّا مفتوح أو ما في كود)
  int? get closeCode;

  void send(String frame);

  Future<void> close([int code]);
}

/// بيفتح socket على [uri] (فيه الـ token: ما بينطبع أبدًا)
typedef RealtimeConnector = Future<RealtimeChannel> Function(Uri uri);

/// فشل فتح الاتصال - الرسالة بلا token
final class RealtimeConnectException implements Exception {
  const RealtimeConnectException(this.message);

  final String message;

  @override
  String toString() => 'RealtimeConnectException: $message';
}

/// الاتصال الحقيقي (dart:io). الخطأ الأصلي ممكن يكون فيه العنوان مع الـ token،
/// فبيرجع [RealtimeConnectException] منظّف.
Future<RealtimeChannel> connectIoWebSocket(Uri uri, {Duration timeout = const Duration(seconds: 10)}) async {
  final pending = WebSocket.connect(uri.toString());
  try {
    final socket = await pending.timeout(timeout);
    return _IoChannel(socket);
  } on TimeoutException {
    // اتصل بعد المهلة: منسكّره
    unawaited(pending.then<void>((s) => s.close(1000)).catchError((Object _) {}));
    throw const RealtimeConnectException('connection timed out');
  } catch (error) {
    throw RealtimeConnectException(redactToken(error.toString(), uri.queryParameters['token']));
  }
}

final class _IoChannel implements RealtimeChannel {
  _IoChannel(this._socket);

  final WebSocket _socket;

  // binary frames مش من العقد: بتنرمى
  @override
  Stream<String> get frames => _socket.where((e) => e is String).cast<String>();

  @override
  int? get closeCode => _socket.closeCode;

  @override
  void send(String frame) {
    if (_socket.readyState == WebSocket.open) _socket.add(frame);
  }

  @override
  Future<void> close([int code = 1000]) => _socket.close(code);
}

/// المؤقّتات (الاختبارات بتستعمل ساعة وهمية، بلا انتظار حقيقي)
abstract interface class RealtimeTimers {
  Timer after(Duration delay, void Function() callback);

  Timer every(Duration period, void Function() callback);
}

final class SystemRealtimeTimers implements RealtimeTimers {
  const SystemRealtimeTimers();

  @override
  Timer after(Duration delay, void Function() callback) => Timer(delay, callback);

  @override
  Timer every(Duration period, void Function() callback) => Timer.periodic(period, (_) => callback());
}

final class _TopicEntry {
  _TopicEntry(this.topic);

  final RealtimeTopic topic;
  final List<StreamController<Map<String, Object?>>> sinks = [];

  /// اشتراكه انبعت على اتصال قبل (الاشتراك الجاي = إعادة → [kRealtimeResubscribed])
  bool subscribedBefore = false;
}

/// الـ socket الوحيد (شوف الشرح فوق)
class RealtimeClient {
  RealtimeClient({
    required String url,
    required RealtimeConnector connector,
    required Future<String?> Function() accessToken,
    required Future<RefreshResult> Function(String? rejectedAccessToken) refreshTokens,
    RealtimeTimers timers = const SystemRealtimeTimers(),
    Random? random,
    void Function(String message)? log,
    this.pingInterval = const Duration(seconds: 30),
    this.silenceTimeout = const Duration(seconds: 70),
    this.idleDisconnectAfter = const Duration(seconds: 5),
  })  : _url = url,
        _connector = connector,
        _accessToken = accessToken,
        _refreshTokens = refreshTokens,
        _timers = timers,
        _random = random ?? Random(),
        _log = log ?? debugPrint;

  static const Duration backoffBase = Duration(seconds: 1);
  static const Duration backoffCap = Duration(seconds: 30);

  /// 4429: أقل انتظار (docs/websocket.md: "at least 3 s")
  static const Duration rateLimitWait = Duration(seconds: 3);
  static const int maxJitterMs = 250;
  static const String _pingFrame = '{"op":"ping"}';

  /// تأخير المحاولة رقم [attempt] (0 = الأولى) بلا jitter: 1، 2، 4 … حتى 30 ث
  static Duration backoffDelay(int attempt) {
    final ms = backoffBase.inMilliseconds * (1 << min(max(attempt, 0), 15));
    return Duration(milliseconds: min(ms, backoffCap.inMilliseconds));
  }

  final String _url;
  final RealtimeConnector _connector;
  final Future<String?> Function() _accessToken;
  final Future<RefreshResult> Function(String?) _refreshTokens;
  final RealtimeTimers _timers;
  final Random _random;
  final void Function(String) _log;

  /// `{"op":"ping"}` كل هالمدة (السيرفر: 75 ث بلا frame = إغلاق)
  final Duration pingInterval;

  /// ولا frame من السيرفر هالمدة (heartbeat كل 25 ث) = الاتصال ميّت → إعادة اتصال
  final Duration silenceTimeout;

  /// بعد آخر اشتراك، الـ socket بيتسكّر بعد هالمدة (إذا ما رجع حدا اشترك)
  final Duration idleDisconnectAfter;

  final ValueNotifier<RealtimeState> _state = ValueNotifier(RealtimeState.idle);
  final Map<String, _TopicEntry> _topics = {};

  RealtimeChannel? _channel;
  StreamSubscription<String>? _frames;
  String? _sentToken;
  Timer? _reconnectTimer;
  Timer? _pingTimer;
  Timer? _silenceTimer;
  Timer? _idleTimer;

  /// بيزيد مع كل محاولة اتصال وكل إيقاف: نتيجة async قديمة ما بتلمس شي
  int _generation = 0;
  int _attempt = 0;
  int _unauthorizedInARow = 0;
  bool _healthy = false;
  bool _everConnected = false;
  bool _connecting = false;
  bool _refreshing = false;
  bool _active = true;
  bool _sessionEnded = false;
  bool _disposed = false;

  ValueListenable<RealtimeState> get state => _state;

  /// الـ topics يلي إلها مستمع هلق
  @visibleForTesting
  Set<String> get activeTopics => _topics.keys.toSet();

  /// كم مستمع على [topic]
  @visibleForTesting
  int listenerCount(RealtimeTopic topic) => _topics[topic.key]?.sinks.length ?? 0;

  /// المحاولة الجاية (0 = ما في فشل)
  @visibleForTesting
  int get attempt => _attempt;

  /// الـ frames تبع [topic] (Map من الـ JSON كما هو). الاستماع = اشتراك
  /// (ref-count)، الإلغاء = إلغاء الاشتراك.
  Stream<Map<String, Object?>> topic(RealtimeTopic topic) {
    late final StreamController<Map<String, Object?>> sink;
    sink = StreamController<Map<String, Object?>>(
      onListen: () => _addListener(topic, sink),
      onCancel: () => _removeListener(topic, sink),
    );
    return sink.stream;
  }

  /// R6c: "عم يكتب" بمحادثة (`{"op":"typing","conversation_id"}`). بينبعت بس إذا
  /// الـ socket مفتوح والـ topic `chat:<id>` مشترك (السيرفر بيطلبه). التقنين (مرة
  /// كل 3 ث) عند المتصل. true = انبعت.
  bool sendTyping(String conversationId) {
    if (_disposed || _channel == null) return false;
    if (!_topics.containsKey(RealtimeTopic.chat(conversationId).key)) return false;
    _send(jsonEncode({'op': 'typing', 'conversation_id': conversationId}));
    return true;
  }

  /// التطبيق بالواجهة ومتّصل؟ false = سكّر الـ socket (الاشتراكات بتضل)،
  /// true = اتصال جديد واشتراك من جديد
  void setActive(bool active) {
    if (_disposed || _active == active) return;
    _active = active;
    if (!active) {
      if (!_sessionEnded) _stop(RealtimeState.idle);
      return;
    }
    _ensureConnecting();
  }

  /// تسجيل الخروج / الحساب تغيّر: كل شي بيوقف، وأي frame بعدها بينرمى
  void dispose() {
    if (_disposed) return;
    _stop(RealtimeState.closed);
    _disposed = true;
    for (final entry in _topics.values) {
      for (final sink in entry.sinks.toList()) {
        unawaited(sink.close());
      }
    }
    _topics.clear();
  }

  @override
  String toString() => 'RealtimeClient(${_state.value.name}, ${_topics.length} topics)';

  // ── الاشتراكات ─────────────────────────────────────────────

  void _addListener(RealtimeTopic topic, StreamController<Map<String, Object?>> sink) {
    if (_disposed) {
      unawaited(sink.close());
      return;
    }
    final existing = _topics[topic.key];
    if (existing != null) {
      existing.sinks.add(sink);
      return;
    }
    _topics[topic.key] = _TopicEntry(topic)..sinks.add(sink);
    _idleTimer?.cancel();
    _idleTimer = null;
    if (_channel != null) {
      _send(topic.subscribeFrame);
      _topics[topic.key]!.subscribedBefore = true;
    } else {
      _ensureConnecting();
    }
  }

  void _removeListener(RealtimeTopic topic, StreamController<Map<String, Object?>> sink) {
    final entry = _topics[topic.key];
    if (entry == null || !entry.sinks.remove(sink)) return;
    if (entry.sinks.isNotEmpty) return;
    _topics.remove(topic.key);
    if (_channel != null) _send(topic.unsubscribeFrame);
    if (_topics.isEmpty) {
      _idleTimer?.cancel();
      _idleTimer = _timers.after(idleDisconnectAfter, () {
        _idleTimer = null;
        if (_topics.isEmpty && !_disposed && !_sessionEnded) _stop(RealtimeState.idle);
      });
    }
  }

  // ── الاتصال ────────────────────────────────────────────────

  void _ensureConnecting() {
    if (_disposed || _sessionEnded || !_active || _topics.isEmpty) return;
    if (_channel != null || _connecting || _refreshing || _reconnectTimer != null) return;
    unawaited(_connect());
  }

  Uri _uriWith(String token) {
    final base = Uri.parse(_url);
    return base.replace(queryParameters: {...base.queryParameters, 'token': token});
  }

  Future<void> _connect() async {
    final gen = ++_generation;
    _connecting = true;
    _setState(_everConnected ? RealtimeState.reconnecting : RealtimeState.connecting);
    String? token;
    try {
      token = await _accessToken();
    } catch (_) {
      token = null;
    }
    if (gen != _generation) return;
    if (token == null || token.isEmpty) {
      // ما في access token: متل 4401 (refresh، أو نهاية الجلسة)
      _connecting = false;
      await _onUnauthorized(gen);
      return;
    }
    final RealtimeChannel channel;
    try {
      channel = await _connector(_uriWith(token));
    } catch (error) {
      if (gen != _generation) return;
      _connecting = false;
      _log('RealtimeClient: connect failed: ${redactToken(error.toString(), token)}');
      _scheduleReconnect();
      return;
    }
    if (gen != _generation) {
      _closeQuietly(channel);
      return;
    }
    _connecting = false;
    _channel = channel;
    _sentToken = token;
    _healthy = false;
    _everConnected = true;
    _frames = channel.frames.listen(
      (frame) => _onFrame(gen, frame),
      onError: (Object _) => _onClosed(gen, channel),
      onDone: () => _onClosed(gen, channel),
      cancelOnError: true,
    );
    _setState(RealtimeState.connected);
    for (final entry in _topics.values.toList()) {
      _send(entry.topic.subscribeFrame);
      if (entry.subscribedBefore) {
        // R6c: يلي انبعت وقت الانقطاع ضاع: المستمع بيجيبه بالـ REST (مرة وحدة)
        const frame = <String, Object?>{'type': kRealtimeResubscribed};
        final view = Map<String, Object?>.unmodifiable({...frame, 'topic': entry.topic.key});
        for (final sink in entry.sinks.toList()) {
          if (!sink.isClosed) sink.add(view);
        }
      }
      entry.subscribedBefore = true;
    }
    _pingTimer = _timers.every(pingInterval, () => _send(_pingFrame));
    _armSilence(gen);
  }

  void _onFrame(int gen, String text) {
    if (_disposed || gen != _generation || _channel == null) return;
    _armSilence(gen);
    final Object? decoded;
    try {
      decoded = jsonDecode(text);
    } catch (_) {
      return; // مش JSON: بينرمى
    }
    if (decoded is! Map) return;
    final type = decoded['type'];
    if (type is! String) return;
    if (type == 'error') {
      final code = decoded['code'];
      _log('RealtimeClient: server error ${code is String ? code : 'unknown'}');
      return;
    }
    if (!_healthy) {
      // أول رد سليم: الاتصال تمام، الـ backoff بيرجع من الأول
      _healthy = true;
      _attempt = 0;
      _unauthorizedInARow = 0;
    }
    final frame = <String, Object?>{for (final e in decoded.entries) '${e.key}': e.value};
    var key = frame['topic'];
    // R6d: topic المستخدم (`user:<uuid>`) → [RealtimeTopic.user]
    if ((key is String && key.startsWith('user:')) || RealtimeTopic.userFrameTypes.contains(type)) {
      key = RealtimeTopic.userKey;
    }
    if (key is! String || !_topics.containsKey(key)) {
      final id = frame['instrument_id'];
      final tf = frame['timeframe'];
      final conversation = frame['conversation_id'];
      key = type == 'candle' && id is String && tf is String
          ? 'candles:$id:$tf'
          // R6c: أحداث المحادثة بلا `topic` (متل مثال `chat_message_updated` بـ chat.md)
          : type.startsWith('chat_') && conversation is String
              ? 'chat:$conversation'
              // R7a: `ai_setup` بلا topic معروف: لـ topic الـ setups الوحيد المشترك
              : type == 'ai_setup'
                  ? _onlyAiSetupsTopic()
                  : null;
    }
    final entry = _topics[key];
    if (entry == null) return; // topic ما حدا مشترك فيه (أو pong / heartbeat / subscribed)
    final view = Map<String, Object?>.unmodifiable(frame);
    for (final sink in entry.sinks.toList()) {
      if (!sink.isClosed) sink.add(view);
    }
  }

  /// R7a: إذا في topic ‏AI setups واحد مشترك = هو؛ غير هيك (ولا واحد / أكتر) null
  String? _onlyAiSetupsTopic() {
    final keys = [for (final k in _topics.keys) if (k.startsWith(RealtimeTopic.aiSetupsPrefix)) k];
    return keys.length == 1 ? keys.single : null;
  }

  void _onClosed(int gen, RealtimeChannel channel) {
    if (_disposed || gen != _generation || !identical(channel, _channel)) return;
    final code = channel.closeCode;
    _dropChannel();
    if (code == kRealtimeUnauthorized) {
      unawaited(_onUnauthorized(gen));
      return;
    }
    _scheduleReconnect(minimum: code == kRealtimeRateLimited ? rateLimitWait : Duration.zero);
  }

  /// 4401 (أو ما في token): refresh واحد مشترك مع الـ REST، بعدين اتصال مرة
  /// وحدة فورًا. 4401 تاني ورا بعض = refresh بعد انتظار الـ backoff (ولا ضغط).
  Future<void> _onUnauthorized(int gen) async {
    _unauthorizedInARow++;
    if (_unauthorizedInARow > 1) {
      _scheduleReconnect(refreshFirst: true);
      return;
    }
    _setState(_everConnected ? RealtimeState.reconnecting : RealtimeState.connecting);
    await _refreshThenConnect(gen);
  }

  Future<void> _refreshThenConnect(int gen) async {
    _refreshing = true;
    RefreshResult result;
    try {
      result = await _refreshTokens(_sentToken);
    } catch (_) {
      result = RefreshResult.unavailable;
    }
    if (_disposed || gen != _generation) return;
    _refreshing = false;
    switch (result) {
      case RefreshResult.refreshed:
        unawaited(_connect());
      case RefreshResult.sessionEnded:
        // طبقة الـ auth سجّلت الخروج (400/401 على الـ refresh): ولا محاولة تانية
        _sessionEnded = true;
        _stop(RealtimeState.closed);
      case RefreshResult.unavailable:
        // ما وصلنا للسيرفر / 5xx / 429: الجلسة بتضل، منجرّب بعدين
        _scheduleReconnect();
    }
  }

  void _scheduleReconnect({Duration minimum = Duration.zero, bool refreshFirst = false}) {
    if (_disposed || _sessionEnded) return;
    if (!_active || _topics.isEmpty) {
      _setState(RealtimeState.idle);
      return;
    }
    final base = backoffDelay(_attempt);
    final delay = (base < minimum ? minimum : base) + Duration(milliseconds: _random.nextInt(maxJitterMs + 1));
    _attempt++;
    _setState(_everConnected ? RealtimeState.reconnecting : RealtimeState.connecting);
    final gen = _generation;
    _reconnectTimer?.cancel();
    _reconnectTimer = _timers.after(delay, () {
      _reconnectTimer = null;
      if (_disposed || gen != _generation) return;
      if (refreshFirst) {
        unawaited(_refreshThenConnect(gen));
      } else {
        unawaited(_connect());
      }
    });
  }

  void _armSilence(int gen) {
    _silenceTimer?.cancel();
    _silenceTimer = _timers.after(silenceTimeout, () {
      final channel = _channel;
      if (_disposed || gen != _generation || channel == null) return;
      _dropChannel();
      _closeQuietly(channel);
      _scheduleReconnect();
    });
  }

  void _send(String? frame) {
    if (frame == null) return;
    try {
      _channel?.send(frame);
    } catch (_) {
      // الـ socket عم يتسكّر: الـ onDone بيتولّى
    }
  }

  void _dropChannel() {
    _pingTimer?.cancel();
    _pingTimer = null;
    _silenceTimer?.cancel();
    _silenceTimer = null;
    unawaited(_frames?.cancel());
    _frames = null;
    _channel = null;
  }

  void _stop(RealtimeState next) {
    _generation++;
    _reconnectTimer?.cancel();
    _reconnectTimer = null;
    _idleTimer?.cancel();
    _idleTimer = null;
    final channel = _channel;
    _dropChannel();
    if (channel != null) _closeQuietly(channel);
    _connecting = false;
    _refreshing = false;
    _attempt = 0;
    _unauthorizedInARow = 0;
    _healthy = false;
    _everConnected = false;
    _setState(next);
  }

  void _closeQuietly(RealtimeChannel channel) {
    try {
      unawaited(channel.close(1000).catchError((Object _) {}));
    } catch (_) {}
  }

  void _setState(RealtimeState next) {
    if (_state.value == RealtimeState.closed && (_disposed || _sessionEnded)) return;
    if (_state.value != next) _state.value = next;
  }
}
