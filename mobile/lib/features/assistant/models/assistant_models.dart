import 'package:flutter/foundation.dart';

import 'chart_analysis.dart';
import 'usage_quota.dart';

// ═══════════════════════════════════════════════════════════
// R7b: شات المساعد - حقيقي دايمًا (`POST /ai/chat`، docs/ai-chat.md).
// الخادم ما بيحفظ المحادثة (stateless): التطبيق بيبعت المحادثة كلها كل مرة
// (آخر 20 دور)، والمحادثة بتعيش بس طول جلسة التطبيق (لكل حساب). ما في
// endpoint لقائمة المحادثات أو تحميلها أو حذفها.
// ═══════════════════════════════════════════════════════════

/// دور واحد من المحادثة (`ChatTurn`: `{role: user|assistant, content ≤ 2000}`)
@immutable
final class ChatTurn {
  const ChatTurn.user(this.content) : role = 'user';

  const ChatTurn.assistant(this.content) : role = 'assistant';

  final String role;
  final String content;

  Map<String, Object?> toJson() => {'role': role, 'content': content};

  @override
  bool operator ==(Object other) => other is ChatTurn && other.role == role && other.content == content;

  @override
  int get hashCode => Object.hash(role, content);
}

/// جواب الخادم (`AIChatResponse`): [reply] Markdown بسيط كما رجع (R7b2)
@immutable
final class ChatAnswer {
  const ChatAnswer({required this.reply, this.disclaimer, this.quota});

  final String reply;

  /// يضيفه الخادم لكل جواب، بلغة الجواب
  final String? disclaimer;

  /// الحصة بعد هالسؤال (null = ما انقرت)
  final UsageQuota? quota;
}

/// كل خطأ موثّق بـ docs/ai-chat.md + حالات الجهاز
enum ChatFailureKind {
  /// 429 `quota_exceeded`
  quota,

  /// 422 `empty_answer` / `could_not_answer`
  rephrase,

  /// 422 `blocked`
  blocked,

  /// 422 بلا رمز (المحادثة مرفوضة)
  invalid,

  /// 503 `not_configured`
  unavailable,

  /// 503 `model_busy` / `model_unavailable` / `timeout` (+ Retry-After)
  busy,

  /// 429 بلا رمز (حد الطلبات بالدقيقة)
  rateLimited,

  /// 404: الأداة مش معروفة للخادم
  unknownInstrument,

  /// الطلب طوّل على الجهاز
  timeout,

  /// ما في اتصال
  offline,

  /// المستخدم ضغط Stop
  stopped,
  generic,
}

final class ChatFailure implements Exception {
  const ChatFailure(this.kind, {this.resetAt, this.retryAfter});

  final ChatFailureKind kind;
  final DateTime? resetAt;
  final Duration? retryAfter;

  @override
  String toString() => 'ChatFailure(${kind.name})';
}

/// حالة سؤال المستخدم
enum ChatSendStatus { sending, sent, failed }

/// رسالة بالمحادثة (الأقدم أول)
@immutable
sealed class ChatMessage {
  const ChatMessage({required this.id, required this.createdAt});

  final String id;
  final DateTime createdAt;
}

/// سؤال المستخدم. فشل = بيضل مع سبب + "Try again".
final class UserText extends ChatMessage {
  const UserText({
    required super.id,
    required super.createdAt,
    required this.text,
    this.status = ChatSendStatus.sending,
    this.failure,
  });

  final String text;
  final ChatSendStatus status;
  final ChatFailure? failure;

  UserText withStatus(ChatSendStatus status, {ChatFailure? failure}) =>
      UserText(id: id, createdAt: createdAt, text: text, status: status, failure: failure);
}

/// جواب المساعد (نص الخادم كما هو، Markdown بسيط بينعرض بـ `MarkdownText`)
final class AssistantReply extends ChatMessage {
  const AssistantReply({required super.id, required super.createdAt, required this.text, this.disclaimer, this.symbol});

  final String text;
  final String? disclaimer;

  /// الأداة يلي كانت بالسياق وقت السؤال
  final String? symbol;
}

/// صورة شارت بعتها المستخدم للتحليل (مسار الـ picker، ما بننسخها)
final class UserImage extends ChatMessage {
  const UserImage({required super.id, required super.createdAt, required this.path});

  final String path;
}

/// نتيجة تحليل صورة (كرت مختصر بالمحادثة، والتفاصيل بشاشة النتيجة).
/// ما بتنبعت للشات أبدًا (ميزتين منفصلتين، D0 5).
final class ChartResultMessage extends ChatMessage {
  const ChartResultMessage({required super.id, required super.createdAt, required this.result});

  final ChartAnalysisResult result;
}
