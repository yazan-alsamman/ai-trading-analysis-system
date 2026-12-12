import 'package:flutter/foundation.dart';

/// حالة ربط Telegram (من `GET /me/notifications/channels`): مش مربوط / مربوط
/// (مع الاسم إذا الخادم بعتو)
@immutable
sealed class TelegramLinkStatus {
  const TelegramLinkStatus();

  bool get isLinked => this is TelegramLinked;
}

final class TelegramNotLinked extends TelegramLinkStatus {
  const TelegramNotLinked();

  @override
  bool operator ==(Object other) => other is TelegramNotLinked;

  @override
  int get hashCode => 0;
}

final class TelegramLinked extends TelegramLinkStatus {
  const TelegramLinked({this.handle});

  /// اسم المستخدم بـ Telegram (`@name`) إذا معروف
  final String? handle;

  @override
  bool operator ==(Object other) => other is TelegramLinked && other.handle == handle;

  @override
  int get hashCode => handle.hashCode;
}

/// كود ربط لمرة وحدة (`POST /me/notifications/telegram/link`): `expires_in`
/// ثواني (10 دقايق اليوم)؛ الكود المنتهي ما بينعاد استعمالو أبدًا.
@immutable
final class TelegramLinkCode {
  const TelegramLinkCode({required this.code, required this.expiresAt, this.botUsername, this.deepLink});

  final String code;
  final DateTime expiresAt;

  /// اسم البوت بدون `@` (null = الخادم ما بيعرفه)
  final String? botUsername;

  /// `https://t.me/<bot>?start=<code>` بس (رابط تاني = null، والكود + Copy بيضلّوا)
  final Uri? deepLink;

  /// الرسالة يلي البوت بيستناها إذا انبعتت باليد (docs/notifications.md)
  String get startMessage => '/start $code';

  bool isExpiredAt(DateTime now) => !now.isBefore(expiresAt);

  Duration remaining(DateTime now) {
    final left = expiresAt.difference(now);
    return left.isNegative ? Duration.zero : left;
  }

  @override
  bool operator ==(Object other) =>
      other is TelegramLinkCode &&
      other.code == code &&
      other.expiresAt == expiresAt &&
      other.botUsername == botUsername &&
      other.deepLink == deepLink;

  @override
  int get hashCode => Object.hash(code, expiresAt, botUsername, deepLink);
}

/// رابط فتح Telegram المسموح: `https://t.me/...` بس (الرابط يلي الوثائق بتسمّيه)
Uri? safeTelegramDeepLink(String? raw) {
  final value = raw?.trim();
  if (value == null || value.isEmpty || value.contains(RegExp(r'\s'))) return null;
  final uri = Uri.tryParse(value);
  if (uri == null || uri.scheme.toLowerCase() != 'https' || uri.host.toLowerCase() != 't.me') return null;
  if (uri.hasPort && uri.port != 443) return null;
  if (uri.userInfo.isNotEmpty) return null;
  return uri;
}

/// بدون اتصال: ما انبعت شي
final class TelegramOfflineException implements Exception {
  const TelegramOfflineException();
}

/// الخادم ما عندو بوت (409): صف Telegram بيختفي بلا خطأ
final class TelegramUnavailableException implements Exception {
  const TelegramUnavailableException();
}
