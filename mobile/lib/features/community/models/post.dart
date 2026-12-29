import 'package:flutter/foundation.dart';

import '../../../models/user_model.dart';

/// منشور بالمجتمع (immutable) - حقول `PostRead` (docs/api/openapi.json) يلي
/// بيحتاجها الموبايل. R6b: المنشورات من الخادم دايمًا.
///
/// [title] (1-140) و[body] (Markdown عالخادم) بينعرضوا نص عادي ([plainPostText]).
/// منشور من التطبيق: العنوان = أول سطر من النص، فما بيتكرّر ([showsTitle]).
@immutable
final class Post {
  const Post({
    required this.id,
    required this.authorName,
    required this.body,
    required this.createdAt,
    required this.likesCount,
    required this.likedByMe,
    required this.commentsCount,
    required this.isOwn,
    this.authorId,
    this.authorRole = UserRole.trader,
    this.title = '',
    this.symbol,
    this.locked = false,
    this.reportedByMe = false,
  });

  final String id;

  /// `author.id` - منقارنه بالحساب الحالي ([isOwn])
  final String? authorId;
  final String authorName;

  /// `author.role` - شارة Analyst / Expert بس (D6 3)
  final UserRole authorRole;

  /// `title` (سطر واحد)
  final String title;

  /// `body` كما رجع (Markdown)؛ مقفول = أول 200 حرف (teaser)
  final String body;
  final DateTime createdAt;

  /// الأداة المرتبطة (`instrument.symbol`) - من الكاتالوج بس، غير هيك ما في شارة
  final String? symbol;
  final int likesCount;
  final bool likedByMe;
  final int commentsCount;

  /// منشور الحساب الحالي (`author.id` = المستخدم) - بيقدر يحذفه
  final bool isOwn;

  /// منشور "للمشتركين" وانت مش مشترك (`locked: true`): عنوان + مقتطف، بدون تعليقات
  final bool locked;

  /// بلّغت عنه بهالجلسة (محلي - `PostRead` ما فيه هالحقل)
  final bool reportedByMe;

  /// العنوان بينعرض لحاله إلا إذا النص بيبلّش فيه (منشور من التطبيق)
  bool get showsTitle {
    final t = title.trim();
    if (t.isEmpty) return false;
    final firstLine = plainPostText(body).split('\n').first.trim();
    return !(firstLine == t || (t.endsWith('…') && firstLine.startsWith(t.substring(0, t.length - 1))));
  }

  Post copyWith({int? likesCount, bool? likedByMe, int? commentsCount, bool? reportedByMe}) => Post(
        id: id,
        authorId: authorId,
        authorName: authorName,
        authorRole: authorRole,
        title: title,
        body: body,
        createdAt: createdAt,
        symbol: symbol,
        likesCount: likesCount ?? this.likesCount,
        likedByMe: likedByMe ?? this.likedByMe,
        commentsCount: commentsCount ?? this.commentsCount,
        isOwn: isOwn,
        locked: locked,
        reportedByMe: reportedByMe ?? this.reportedByMe,
      );
}

/// Markdown → نص عادي (بدون حزمة، بدون HTML، والروابط ما بتنضغط): الصورة →
/// نصها البديل، الرابط → نصه، علامات العناوين / الاقتباس / الكود / الخط العريض
/// بتنشال، والقوائم بتصير "•". الباقي كما هو.
String plainPostText(String markdown) {
  final lines = <String>[];
  for (var line in markdown.replaceAll('\r\n', '\n').split('\n')) {
    if (RegExp(r'^\s*(```|~~~)').hasMatch(line)) continue;
    line = line
        .replaceFirst(RegExp(r'^\s{0,3}#{1,6}\s+'), '')
        .replaceFirst(RegExp(r'^\s{0,3}>\s?'), '')
        .replaceFirstMapped(RegExp(r'^(\s*)[-*+]\s+'), (m) => '${m[1]}• ');
    lines.add(line);
  }
  return lines
      .join('\n')
      .replaceAllMapped(RegExp(r'!\[([^\]]*)\]\([^)]*\)'), (m) => m[1]!)
      .replaceAllMapped(RegExp(r'\[([^\]]+)\]\([^)]*\)'), (m) => m[1]!)
      .replaceAllMapped(RegExp(r'(\*\*|__|~~)(.+?)\1'), (m) => m[2]!)
      .replaceAllMapped(RegExp(r'`([^`]+)`'), (m) => m[1]!)
      .trim();
}

/// نطاق الـ feed (`GET /posts?scope=`): الكل، أو يلي بتتابعهم بس (المتابعة مجانية،
/// مش اشتراك الخبراء)
enum PostsScope {
  all('all'),
  following('following');

  const PostsScope(this.api);

  final String api;
}

/// شو بينشر: كل الناس (`public`)، أو مشتركي الخبير بس (`subscribers`، D6 4: الخبير بس)
enum PostVisibility {
  public('public'),
  subscribers('subscribers');

  const PostVisibility(this.api);

  final String api;
}

/// سبب البلاغ - بينبعت كـ `reason` بـ `ReportCreate` (نص حر 3-500 حرف بالـ
/// openapi، ما في قائمة قيم): نص إنجليزي ثابت للمشرف، مش بلغة الواجهة.
enum ReportReason {
  spam,
  misleading,
  abusive,
  other;

  String get apiReason => switch (this) {
        spam => 'spam or advertising',
        misleading => 'misleading or promises profits',
        abusive => 'abusive or hateful',
        other => 'other',
      };
}

/// نتيجة like / unlike - `LikeState` بالخادم
typedef LikeState = ({bool liked, int likesCount});

/// أطول منشور بالموبايل (الخادم بيقبل لحد 20000 - الموبايل للأفكار القصيرة)
const int kPostMaxLength = 500;

/// أطول عنوان (`PostCreate.title`: 1-140، سطر واحد)
const int kPostTitleMaxLength = 140;

/// نص البطاقة قبل "Read more" (منشورات الويب ممكن تكون طويلة)
const int kPostCardBodyChars = 600;
