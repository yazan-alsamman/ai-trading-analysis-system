import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../community/models/post.dart' show plainPostText;
import '../models/assistant_models.dart';
import '../models/usage_quota.dart';

/// R7b: شات المساعد - حقيقي دايمًا (ما في `USE_REAL_API` ولا أجوبة قواعد).
/// docs/ai-chat.md: `POST /ai/chat` (مش streaming: جواب واحد كامل)،
/// `GET /ai/chat/quota`. الخادم stateless: المحادثة كلها بكل سؤال.
/// ما منسجّل السؤال ولا الجواب ولا العنوان الكامل.
abstract interface class AssistantRepository {
  /// الحصة اليومية (يوم UTC). بيرمي [ChatFailure] لما ما بتنقرا.
  Future<UsageQuota> quota();

  /// [turns] الأقدم أول، وآخر واحد سؤال المستخدم. بيرمي [ChatFailure].
  Future<ChatAnswer> ask({required List<ChatTurn> turns, required String language, String? instrumentId});
}

final class ApiAssistantRepository implements AssistantRepository {
  ApiAssistantRepository(this._client);

  final ApiClient _client;

  /// openapi `AIChatRequest.messages`: 1..20 دور
  static const int maxTurns = 20;

  /// openapi `ChatTurn.content`: 1..2000 حرف
  static const int maxChars = 2000;

  /// الخادم: 40 ثانية + محاولة وحدة (`AI_CHAT_TIMEOUT_SECONDS`)
  static const Duration receiveTimeout = Duration(seconds: 90);

  /// جسم الطلب (openapi `AIChatRequest`، `additionalProperties: false`): آخر
  /// [maxTurns] دور، كل نص مقصوص لـ [maxChars]، و`instrument_id` بس لأداة
  /// حقيقية (بدونه الخادم بيستعمل الذهب).
  static Map<String, Object?> requestBody({
    required List<ChatTurn> turns,
    required String language,
    String? instrumentId,
  }) {
    final kept = turns.length > maxTurns ? turns.sublist(turns.length - maxTurns) : turns;
    return {
      'messages': [
        for (final t in kept)
          {'role': t.role, 'content': t.content.length > maxChars ? t.content.substring(0, maxChars) : t.content},
      ],
      'language': language == 'ar' ? 'ar' : 'en',
      if (instrumentId != null) 'instrument_id': instrumentId,
    };
  }

  /// `AIChatResponse` → [ChatAnswer] (الجواب فيه Markdown بسيط → نص عادي)
  static ChatAnswer answerFromJson(Object? raw) {
    final json = Json.from(raw);
    final reply = json?.string('reply')?.trim();
    if (json == null || reply == null || reply.isEmpty) {
      throw const ApiException(ApiErrorKind.server, message: 'Chat response without a reply');
    }
    final disclaimer = json.string('disclaimer')?.trim();
    return ChatAnswer(
      reply: plainPostText(reply),
      disclaimer: disclaimer == null || disclaimer.isEmpty ? null : disclaimer,
      quota: UsageQuota.fromJson(json.object('quota')),
    );
  }

  @override
  Future<UsageQuota> quota() async {
    try {
      return await _client.get<UsageQuota>(
        '/ai/chat/quota',
        decode: (raw) =>
            UsageQuota.fromJson(Json.from(raw)) ??
            (throw const ApiException(ApiErrorKind.server, message: 'Chat quota response not readable')),
      );
    } catch (e) {
      throw chatFailureFrom(e);
    }
  }

  @override
  Future<ChatAnswer> ask({required List<ChatTurn> turns, required String language, String? instrumentId}) async {
    try {
      return await _client.post<ChatAnswer>(
        '/ai/chat',
        body: requestBody(turns: turns, language: language, instrumentId: instrumentId),
        options: Options(receiveTimeout: receiveTimeout),
        decode: answerFromJson,
      );
    } catch (e) {
      throw chatFailureFrom(e);
    }
  }
}

/// خطأ الـ API → خطأ الشات (docs/ai-chat.md "Errors")
ChatFailure chatFailureFrom(Object error) {
  if (error is ChatFailure) return error;
  if (error is! ApiException) return const ChatFailure(ChatFailureKind.generic);
  if (error.kind == ApiErrorKind.network) return const ChatFailure(ChatFailureKind.offline);
  if (error.kind == ApiErrorKind.timeout) return const ChatFailure(ChatFailureKind.timeout);
  final kind = switch (error.code) {
    'quota_exceeded' => ChatFailureKind.quota,
    'empty_answer' || 'could_not_answer' => ChatFailureKind.rephrase,
    'blocked' => ChatFailureKind.blocked,
    'not_configured' => ChatFailureKind.unavailable,
    'model_busy' || 'model_unavailable' || 'timeout' => ChatFailureKind.busy,
    _ => switch (error.statusCode) {
        404 => ChatFailureKind.unknownInstrument,
        422 || 400 => ChatFailureKind.invalid,
        429 => ChatFailureKind.rateLimited,
        503 => ChatFailureKind.busy,
        _ => ChatFailureKind.generic,
      },
  };
  return ChatFailure(kind, resetAt: error.resetAt?.toUtc(), retryAfter: error.retryAfter);
}

/// العميل نفسه بيحمل جلسة الحساب الحالي
final assistantRepositoryProvider = Provider<AssistantRepository>(
  (ref) => ApiAssistantRepository(ref.watch(apiClientProvider)),
);
