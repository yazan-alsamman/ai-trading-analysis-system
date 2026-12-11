import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/telegram_link.dart';

// ═══════════════════════════════════════════════════════════
// R6d: ربط Telegram الحقيقي (docs/notifications.md § Telegram، openapi)
// ═══════════════════════════════════════════════════════════
//
//   POST   /me/notifications/telegram/link → {code, deep_link, bot_username, expires_in}
//          (409 = الخادم ما عندو بوت)
//   DELETE /me/notifications/telegram      → 204 (فك الربط؛ ما في استرجاع)
//   الحالة: GET /me/notifications/channels → telegram.linked، username
// كان مخطط لـ R9؛ صار بـ R6d (حقيقي دايمًا، `telegramLink` ما عاد بينقرا).

abstract interface class TelegramLinkRepository {
  /// كود جديد لمرة وحدة. 409 → [TelegramUnavailableException].
  Future<TelegramLinkCode> requestCode();

  /// فك الربط (ما في Undo: الخادم ما عندو استرجاع)
  Future<void> unlink();
}

/// ساعة الربط (صلاحية الكود والعدّ التنازلي) - الاختبارات بتثبّتها
final telegramClockProvider = Provider<DateTime Function()>((ref) => DateTime.now);

class ApiTelegramLinkRepository implements TelegramLinkRepository {
  ApiTelegramLinkRepository(this._client, {DateTime Function()? clock}) : _clock = clock ?? DateTime.now;

  static const linkPath = '/me/notifications/telegram/link';
  static const unlinkPath = '/me/notifications/telegram';

  final ApiClient _client;
  final DateTime Function() _clock;

  @override
  Future<TelegramLinkCode> requestCode() async {
    try {
      return await _client.post(linkPath, decode: (raw) => parseTelegramLinkCode(raw, now: _clock().toUtc()));
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.conflict) throw const TelegramUnavailableException();
      rethrow;
    }
  }

  @override
  Future<void> unlink() async {
    try {
      await _client.delete<void>(unlinkPath, decode: (_) {});
    } on ApiException catch (e) {
      // مش مربوط أصلًا: نفس النتيجة
      if (e.kind != ApiErrorKind.notFound) rethrow;
    }
  }
}

/// `TelegramLinkRead` → كود. ما في كود أو مدة = [FormatException] (خطأ خادم).
TelegramLinkCode parseTelegramLinkCode(Object? raw, {required DateTime now}) {
  final json = Json.from(raw);
  final code = json?.string('code')?.trim();
  final seconds = json?.integer('expires_in');
  if (json == null || code == null || code.isEmpty || seconds == null || seconds <= 0) {
    throw const FormatException('telegram/link: no code');
  }
  final bot = json.string('bot_username')?.trim().replaceFirst(RegExp('^@'), '');
  return TelegramLinkCode(
    code: code,
    expiresAt: now.toUtc().add(Duration(seconds: seconds)),
    botUsername: bot == null || bot.isEmpty ? null : bot,
    deepLink: safeTelegramDeepLink(json.string('deep_link')),
  );
}

final telegramLinkRepositoryProvider = Provider<TelegramLinkRepository>(
  (ref) => ApiTelegramLinkRepository(ref.watch(apiClientProvider), clock: ref.watch(telegramClockProvider)),
);
