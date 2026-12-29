import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';

/// على شو التعليقات: خبر (News) أو منشور (Posts)
enum CommentTarget { article, post }

/// سلسلة تعليقات وحدة - مفتاح الـ family (record، فالمساواة بالقيمة)
typedef CommentThread = ({CommentTarget target, String id});

/// تعليق واحد (immutable) - حقول `CommentRead` (المنشورات) و `NewsCommentRead`
/// (الأخبار، R6a-news: ردود على مستويين، تعديل، حذف بإذن الخادم، مخفي).
@immutable
final class Comment {
  const Comment({
    required this.id,
    required this.author,
    required this.body,
    required this.createdAt,
    required this.isOwn,
    bool? canDelete,
    this.canEdit = false,
    this.parentId,
    this.hidden = false,
    this.edited = false,
    this.authorId,
  }) : canDelete = canDelete ?? isOwn;

  final String id;
  final String author;

  /// Prompt 11: `author.id` (الضغط عالاسم بيفتح ملفه العام؛ null = مش قابل للضغط)
  final String? authorId;
  final String body;
  final DateTime createdAt;

  /// تعليق المستخدم نفسه (`is_own`، والمنشورات: `can_edit`)
  final bool isOwn;

  /// الخادم بيسمح بالحذف (`can_delete`؛ المنشورات: = [isOwn] متل قبل)
  final bool canDelete;

  /// الخادم بيسمح بالتعديل (`can_edit`) - بيتبيّن بس مع مصدر بيدعم التعديل
  final bool canEdit;

  /// رد على تعليق رئيسي (`parent_id`) - null = تعليق رئيسي
  final String? parentId;

  /// مخفي من الإشراف (`status: hidden`) - بيوصل لصاحبه بس، وبينعرض باهت
  final bool hidden;

  /// انعدّل (`edited_at`)
  final bool edited;

  Comment copyWith({String? body, bool? edited}) => Comment(
        id: id,
        author: author,
        body: body ?? this.body,
        createdAt: createdAt,
        isOwn: isOwn,
        canDelete: canDelete,
        canEdit: canEdit,
        parentId: parentId,
        hidden: hidden,
        edited: edited ?? this.edited,
        authorId: authorId,
      );

  /// R6b: رد أبوه انحذف (المنشورات) → بينعرض لحاله كتعليق رئيسي
  Comment asTopLevel() => Comment(
        id: id,
        author: author,
        body: body,
        createdAt: createdAt,
        isOwn: isOwn,
        canDelete: canDelete,
        canEdit: canEdit,
        hidden: hidden,
        edited: edited,
        authorId: authorId,
      );
}

/// `CommentRead` / `NewsCommentRead` → domain. المحذوف بينشال؛ المخفي بيضل
/// بس لصاحبه (`is_own`)؛ حالة ما منعرفها بتنشال. الاسم من `display_name` أو
/// `name` (محاكاة الأخبار).
Comment? commentFromJson(Json json) {
  final id = json.string('id');
  final body = json.string('body')?.trim();
  final createdAt = json.dateTime('created_at');
  final author = json.object('author');
  final name = (author?.string('display_name') ?? author?.string('name'))?.trim();
  if (id == null || body == null || body.isEmpty || createdAt == null || name == null || name.isEmpty) return null;
  final isOwn = json.boolean('is_own') ?? json.boolean('can_edit') ?? false;
  final status = json.string('status');
  final hidden = status == 'hidden';
  if (status != null && status != 'visible' && status != 'published' && !hidden) return null;
  if (hidden && !isOwn) return null;
  final parentId = json.string('parent_id');
  return Comment(
    id: id,
    author: name,
    body: body,
    createdAt: createdAt,
    isOwn: isOwn,
    canDelete: json.boolean('can_delete'),
    canEdit: json.boolean('can_edit') ?? false,
    parentId: parentId == null || parentId.isEmpty || parentId == id ? null : parentId,
    hidden: hidden,
    edited: json.dateTime('edited_at') != null,
    authorId: switch (author?.string('id')) { final id? when id.isNotEmpty => id, _ => null },
  );
}

/// تعليق مع عمقه للعرض: 0 = رئيسي، 1 = رد
typedef CommentRow = ({Comment comment, int depth});

/// ترتيب العرض (مستويين): الرئيسية بترتيبها (الأحدث أول)، وتحت كل واحد ردوده
/// (الأقدم أول). رد أبوه مش محمّل: بيستنّى صفحة أبوه، إلا إذا ما في صفحات
/// كمان ([complete]) → بينعرض لحاله كتعليق (أبوه انحذف).
List<CommentRow> threadComments(List<Comment> comments, {bool complete = true}) {
  final ids = {for (final c in comments) c.id};
  final replies = <String, List<Comment>>{};
  for (final c in comments) {
    final parent = c.parentId;
    if (parent != null && ids.contains(parent)) (replies[parent] ??= []).add(c);
  }
  final rows = <CommentRow>[];
  for (final c in comments) {
    final parent = c.parentId;
    if (parent != null && ids.contains(parent)) continue;
    if (parent != null && !complete) continue;
    rows.add((comment: c, depth: 0));
    final children = replies[c.id];
    if (children == null) continue;
    children.sort((a, b) => a.createdAt.compareTo(b.createdAt));
    for (final r in children) {
      rows.add((comment: r, depth: 1));
    }
  }
  return rows;
}
