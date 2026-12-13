import 'dart:convert';

import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import 'app_notification.dart';

// ═══════════════════════════════════════════════════════════
// R6d: تفضيلات الإشعارات على الخادم (docs/notifications.md + openapi)
// ═══════════════════════════════════════════════════════════
//
//   GET /me/notification-preferences → PreferencesRead
//     {matrix: {type: {telegram, email, push}}, min_signal_strength, only_valid_plans,
//      quiet_hours, language (ar|en), max_per_hour, updated_at}
//   PUT نفس الحقول (PreferencesIn، additionalProperties: false): حقل ناقص = الافتراضي،
//     فمنبعت المستند كلو (قراءة - تعديل - كتابة) وما منصفّر شي ما منعرضه.
//   GET /me/notifications/channels → {in_app, telegram, email, push}: ChannelInfo
//     {enabled_on_server, linked?, username?, mode?, address?, devices?}
// صندوق التطبيق بيستلم كل شي دايمًا (ما في عمود "داخل التطبيق").

/// قنوات برّا التطبيق (أسماء عمود الـ matrix). Push (FCM) من R10a.
enum NotificationChannel {
  email('email'),
  telegram('telegram'),

  /// R10a: بيطلع لما `push.enabled_on_server` (متل البريد و Telegram)
  push('push');

  const NotificationChannel(this.apiName);

  final String apiName;
}

/// مستند التفضيلات كما رجع من الخادم. الشاشة بتعدّل [matrix] و [language] بس؛
/// كل حقل تاني (quiet_hours، max_per_hour، min_signal_strength، only_valid_plans)
/// بيرجع للخادم متل ما هو بالضبط.
@immutable
final class NotificationPreferences {
  const NotificationPreferences(this.raw);

  /// حقول `PreferencesIn` (يلي الـ PUT بيقبلها). `updated_at` وأي حقل تاني
  /// بالرد ما بينبعت: الخادم بيرفض حقول زيادة (422).
  static const putFields = ['matrix', 'min_signal_strength', 'only_valid_plans', 'quiet_hours', 'language', 'max_per_hour'];

  /// اللغات يلي الخادم بيقبلها
  static const languages = {'ar', 'en'};

  /// الجسم كما وصل (نسخة)
  final Map<String, Object?> raw;

  static NotificationPreferences fromJson(Object? body) {
    final json = Json.from(body);
    if (json == null || json.raw['matrix'] is! Map) throw const FormatException('notification-preferences: no matrix');
    return NotificationPreferences(Map<String, Object?>.unmodifiable(_deepCopy(json.raw) as Map<String, Object?>));
  }

  Map<String, Map<String, Object?>> get _matrix {
    final m = raw['matrix'];
    if (m is! Map) return const {};
    return {
      for (final e in m.entries)
        if (e.value is Map) '${e.key}': {for (final c in (e.value as Map).entries) '${c.key}': c.value},
    };
  }

  /// أنواع الخادم (يلي بالـ matrix) تبع [kind]: نفس تقسيم الصندوق
  /// ([NotificationKind.fromApi]): price_alert / signal + ai_setup / الباقي = System.
  List<String> typesOf(NotificationKind kind) =>
      [for (final type in _matrix.keys) if (NotificationKind.fromApi(type) == kind) type];

  /// المفتاح شغّال إذا أي نوع من أنواعه شغّال على [channel] (المختلط = شغّال)
  bool isOn(NotificationKind kind, NotificationChannel channel) {
    final matrix = _matrix;
    return typesOf(kind).any((t) => matrix[t]?[channel.apiName] == true);
  }

  /// كل أنواع [kind] على [channel] بنفس القيمة؛ الباقي ما بيتغيّر
  NotificationPreferences withKind(NotificationKind kind, NotificationChannel channel, bool on) {
    final types = typesOf(kind).toSet();
    final m = raw['matrix'] as Map;
    final matrix = <String, Object?>{
      for (final e in m.entries)
        '${e.key}': types.contains('${e.key}') && e.value is Map
            ? {...(e.value as Map).map((k, v) => MapEntry('$k', v)), channel.apiName: on}
            : _deepCopy(e.value),
    };
    return NotificationPreferences(Map.unmodifiable({..._deepCopy(raw) as Map<String, Object?>, 'matrix': matrix}));
  }

  String? get language => raw['language'] is String ? raw['language'] as String : null;

  NotificationPreferences withLanguage(String code) =>
      NotificationPreferences(Map.unmodifiable({..._deepCopy(raw) as Map<String, Object?>, 'language': code}));

  /// جسم الـ PUT: كل حقول [putFields] الموجودة كما هي (ما في شي بيتصفّر)
  Map<String, Object?> toPutBody() => {
        for (final key in putFields)
          if (raw.containsKey(key)) key: _deepCopy(raw[key]),
      };

  @override
  bool operator ==(Object other) =>
      other is NotificationPreferences && jsonEncode(other.toPutBody()) == jsonEncode(toPutBody());

  @override
  int get hashCode => jsonEncode(toPutBody()).hashCode;
}

Object? _deepCopy(Object? value) => switch (value) {
      final Map<Object?, Object?> m => <String, Object?>{for (final e in m.entries) '${e.key}': _deepCopy(e.value)},
      final List<Object?> l => [for (final v in l) _deepCopy(v)],
      _ => value,
    };

/// قناة وحدة من `/me/notifications/channels`
@immutable
final class ChannelInfo {
  const ChannelInfo({required this.enabledOnServer, this.linked, this.username, this.address});

  static const unavailable = ChannelInfo(enabledOnServer: false);

  final bool enabledOnServer;
  final bool? linked;
  final String? username;
  final String? address;

  static ChannelInfo fromJson(Json? json) {
    if (json == null) return unavailable;
    String? text(String key) {
      final v = json.string(key)?.trim();
      return v == null || v.isEmpty ? null : v;
    }

    return ChannelInfo(
      enabledOnServer: json.boolean('enabled_on_server') ?? false,
      linked: json.boolean('linked'),
      username: text('username'),
      address: text('address'),
    );
  }

  @override
  bool operator ==(Object other) =>
      other is ChannelInfo &&
      other.enabledOnServer == enabledOnServer &&
      other.linked == linked &&
      other.username == username &&
      other.address == address;

  @override
  int get hashCode => Object.hash(enabledOnServer, linked, username, address);
}

/// `GET /me/notifications/channels`
@immutable
final class NotificationChannels {
  const NotificationChannels({required this.telegram, required this.email, required this.push});

  final ChannelInfo telegram;
  final ChannelInfo email;
  final ChannelInfo push;

  static NotificationChannels fromJson(Object? body) {
    final json = Json.from(body);
    if (json == null) throw const FormatException('channels: not an object');
    return NotificationChannels(
      telegram: ChannelInfo.fromJson(json.object('telegram')),
      email: ChannelInfo.fromJson(json.object('email')),
      push: ChannelInfo.fromJson(json.object('push')),
    );
  }

  /// Telegram مضبوط عالخادم (بوت موجود)؟ لأ = الصف مخفي
  bool get telegramConfigured => telegram.enabledOnServer;

  bool get telegramLinked => telegram.enabledOnServer && telegram.linked == true;

  NotificationChannels withTelegram(ChannelInfo next) => NotificationChannels(telegram: next, email: email, push: push);

  /// القناة بتنفع هلق؟ (مضبوطة عالخادم، و Telegram مربوط)
  bool usable(NotificationChannel channel) => switch (channel) {
        NotificationChannel.email => email.enabledOnServer,
        NotificationChannel.telegram => telegramLinked,
        NotificationChannel.push => push.enabledOnServer && (push.linked ?? true),
      };

  @override
  bool operator ==(Object other) =>
      other is NotificationChannels && other.telegram == telegram && other.email == email && other.push == push;

  @override
  int get hashCode => Object.hash(telegram, email, push);
}
