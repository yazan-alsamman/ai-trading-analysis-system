import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/clock.dart';
import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../l10n/app_localizations.dart';
import '../../../models/user_model.dart';
import '../data/experts_repository.dart';
import '../models/post.dart';
import 'author_role_badge.dart';

/// بطاقة منشور: الكاتب (صورة بالحرف الأول + الاسم + شارة Analyst / Expert، D6 3)
/// والوقت، العنوان (إذا مش أول سطر من النص) والنص كنص عادي (R6b: Markdown بدون
/// تنسيق ولا روابط بتنضغط؛ طويل → "Read more")، شارة الأداة (من الكاتالوج بس،
/// بتفتح شاشتها)، وتحت: إعجاب وتعليقات. قائمة "خيارات": الحذف لمنشورك، والبلاغ
/// لمنشورات غيرك.
///
/// مقفول (`locked`، منشور للمشتركين): قفل + "For subscribers"، العنوان والمقتطف
/// كما رجعوا، وبدل زر التعليقات سطر "Comments are for subscribers". R8: زر
/// "Subscribe" بس إذا الكاتب خبير إلو ملف حقيقي بخطة ([_LockedSubscribe]).
class PostCard extends ConsumerWidget {
  const PostCard({
    super.key,
    required this.post,
    required this.onLike,
    required this.onComments,
    this.onSymbol,
    this.onEdit,
    this.onDelete,
    this.onReport,
    this.onAuthor,
  });

  final Post post;
  final VoidCallback onLike;
  final VoidCallback onComments;
  final ValueChanged<String>? onSymbol;

  /// null = مش منشورك. "Edit" بيبيّن بس خلال أول 24 ساعة ([Post.canEditAt])
  final VoidCallback? onEdit;

  /// null = مش منشورك
  final VoidCallback? onDelete;

  /// null = منشورك (ما بتبلّغ عن حالك)
  final VoidCallback? onReport;

  /// Prompt 11: الصورة / الاسم → ملف الكاتب العام (null = مش قابل للضغط)
  final VoidCallback? onAuthor;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
    final author = post.isOwn ? l10n.commentAuthorYou : post.authorName;
    final edit = post.canEditAt(now) ? onEdit : null;

    return Semantics(
      container: true,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: c.card,
          borderRadius: AppRadii.card,
          border: Border.all(color: c.hairline),
        ),
        child: Padding(
          // البداية xxs: أزرار الإعجاب والتعليق إلها padding داخلي sm، فأيقوناتها
          // بتصفّ مع الصورة (xxs + sm = md)
          padding: const EdgeInsetsDirectional.fromSTEB(AppSpacing.xxs, AppSpacing.md, AppSpacing.xs, AppSpacing.xxs),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsetsDirectional.only(start: AppSpacing.sm),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(
                          // Prompt 11: الصورة والاسم بيفتحوا ملف الكاتب العام
                          child: _AuthorTap(
                            onTap: onAuthor,
                            semanticLabel: l10n.followOpenProfile(post.authorName),
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                _Avatar(name: author, own: post.isOwn),
                                const SizedBox(width: AppSpacing.sm),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      // عقدة وحدة: "Lina, Expert" (الاسم والشارة سوا)
                                      Semantics(
                                        container: true,
                                        label: authorSemanticsLabel(l10n, author, post.authorRole),
                                        excludeSemantics: true,
                                        child: Wrap(
                                          spacing: AppSpacing.xs,
                                          runSpacing: AppSpacing.xxs,
                                          crossAxisAlignment: WrapCrossAlignment.center,
                                          children: [
                                            Text(author, style: text.titleSmall),
                                            if (AuthorRoleBadge.shows(post.authorRole))
                                              AuthorRoleBadge(role: post.authorRole),
                                          ],
                                        ),
                                      ),
                                      const SizedBox(height: AppSpacing.xxs / 2),
                                      Text(
                                        post.isEdited
                                            ? '${relativeTime(l10n, post.createdAt, now)} ${l10n.postEdited}'
                                            : relativeTime(l10n, post.createdAt, now),
                                        style: text.bodySmall,
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                        if (edit != null || onDelete != null || onReport != null)
                          PopupMenuButton<VoidCallback>(
                            useRootNavigator: true,
                            tooltip: l10n.postOptions,
                            icon: Icon(Icons.more_vert_rounded, color: c.fg3),
                            onSelected: (action) => action(),
                            itemBuilder: (context) => [
                              if (edit != null)
                                PopupMenuItem(
                                  value: edit,
                                  child: Row(
                                    children: [
                                      Icon(Icons.edit_outlined, size: AppSizes.iconMd, color: c.fg2),
                                      const SizedBox(width: AppSpacing.sm),
                                      Flexible(child: Text(l10n.postEdit)),
                                    ],
                                  ),
                                ),
                              if (onDelete case final delete?)
                                PopupMenuItem(
                                  value: delete,
                                  child: Row(
                                    children: [
                                      Icon(Icons.delete_outline_rounded, size: AppSizes.iconMd, color: c.danger),
                                      const SizedBox(width: AppSpacing.sm),
                                      Flexible(child: Text(l10n.postDelete)),
                                    ],
                                  ),
                                ),
                              if (onReport case final report?)
                                PopupMenuItem(
                                  value: report,
                                  // بلّغت قبل: البند بيضل ظاهر بس معطّل ("Reported")
                                  enabled: !post.reportedByMe,
                                  child: Row(
                                    children: [
                                      Icon(
                                        post.reportedByMe ? Icons.flag_rounded : Icons.flag_outlined,
                                        size: AppSizes.iconMd,
                                        color: c.fg2,
                                      ),
                                      const SizedBox(width: AppSpacing.sm),
                                      Flexible(child: Text(post.reportedByMe ? l10n.postReported : l10n.postReport)),
                                    ],
                                  ),
                                ),
                            ],
                          )
                        else
                          const SizedBox(width: AppSpacing.xs),
                      ],
                    ),
                    if (post.locked)
                      Padding(
                        padding: const EdgeInsets.only(top: AppSpacing.sm),
                        child: _LockedNote(label: l10n.postLockedNote),
                      ),
                    if (post.showsTitle || post.locked)
                      Padding(
                        padding: const EdgeInsetsDirectional.only(top: AppSpacing.sm, end: AppSpacing.xs),
                        child: Text(post.title, style: text.titleSmall!.copyWith(color: c.fg)),
                      ),
                    Padding(
                      padding: const EdgeInsetsDirectional.only(top: AppSpacing.xs, end: AppSpacing.xs),
                      child: _PostBody(body: post.body, collapsible: !post.locked),
                    ),
                    if (post.symbol case final symbol?)
                      Padding(
                        padding: const EdgeInsets.only(top: AppSpacing.xxs),
                        child: _SymbolChip(symbol: symbol, onTap: onSymbol == null ? null : () => onSymbol!(symbol)),
                      ),
                    if (post.locked) _LockedSubscribe(post: post),
                  ],
                ),
              ),
              Row(
                children: [
                  _LikeButton(liked: post.likedByMe, count: post.likesCount, onPressed: onLike),
                  if (post.locked)
                    Expanded(child: _LockedNote(label: l10n.postCommentsLocked, small: true))
                  else
                    _ActionButton(
                      icon: Icons.mode_comment_outlined,
                      count: post.commentsCount,
                      semanticLabel: l10n.commentsTitle('${post.commentsCount}'),
                      onPressed: onComments,
                    ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// R8: منشور مقفول → "Subscribe" (بيفتح ملف الكاتب) بس لما الكاتب ينطابق
/// بملف خبير حقيقي: الدور `expert` + `GET /experts/{author.id}` موجود (معرّف
/// الخبير = معرّف حسابه، نفس `author.id`) + فيه خطة. غير هيك ولا زر (متل R6b).
class _LockedSubscribe extends ConsumerWidget {
  const _LockedSubscribe({required this.post});

  final Post post;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final id = post.authorId;
    if (!post.locked || post.isOwn || id == null || post.authorRole != UserRole.expert) {
      return const SizedBox.shrink();
    }
    final expert = ref.watch(expertDetailProvider(id)).valueOrNull;
    if (expert == null || expert.id != id || expert.plans.isEmpty) return const SizedBox.shrink();
    final l10n = AppLocalizations.of(context)!;
    return Padding(
      padding: const EdgeInsetsDirectional.only(top: AppSpacing.sm, end: AppSpacing.xs),
      child: Align(
        alignment: AlignmentDirectional.centerStart,
        child: MergeSemantics(
          child: Semantics(
            hint: l10n.postSubscribeHint(expert.name),
            child: AppButton.secondary(
              label: l10n.expertSubscribe,
              icon: Icons.lock_open_rounded,
              compact: true,
              onPressed: () => context.pushExpertDetail(id),
            ),
          ),
        ),
      ),
    );
  }
}

/// قفل + نص (مش لون بس): "For subscribers" فوق، "Comments are for subscribers" تحت
class _LockedNote extends StatelessWidget {
  const _LockedNote({required this.label, this.small = false});

  final String label;
  final bool small;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Padding(
      padding: EdgeInsetsDirectional.only(start: small ? AppSpacing.xs : 0, end: AppSpacing.xs),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 1),
            child: Icon(Icons.lock_outline_rounded, size: AppSizes.iconSm, color: small ? c.fg3 : c.accent),
          ),
          const SizedBox(width: AppSpacing.xxs),
          Flexible(
            child: Text(
              label,
              style: (small ? context.textTheme.bodySmall : context.textTheme.labelMedium)!
                  .copyWith(color: small ? c.fg2 : c.accent),
            ),
          ),
        ],
      ),
    );
  }
}

/// النص كنص عادي ([plainPostText]). أطول من [kPostCardBodyChars] → مقصوص + "Read more"
/// (48dp) بيفتحه بمكانه، و"Show less" بيرجّعه.
class _PostBody extends StatefulWidget {
  const _PostBody({required this.body, required this.collapsible});

  final String body;
  final bool collapsible;

  @override
  State<_PostBody> createState() => _PostBodyState();
}

class _PostBodyState extends State<_PostBody> {
  late String _plain = plainPostText(widget.body);
  bool _expanded = false;

  @override
  void didUpdateWidget(_PostBody old) {
    super.didUpdateWidget(old);
    if (old.body != widget.body) _plain = plainPostText(widget.body);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final style = context.textTheme.bodyMedium!.copyWith(color: c.fg);
    final long = widget.collapsible && _plain.length > kPostCardBodyChars;
    if (!long) return Text(_plain, style: style);
    final shown = _expanded ? _plain : '${_plain.substring(0, kPostCardBodyChars).trimRight()}…';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(shown, style: style),
        TextButton(
          style: TextButton.styleFrom(
            minimumSize: const Size(AppSizes.minTap, AppSizes.minTap),
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs),
          ),
          onPressed: () => setState(() => _expanded = !_expanded),
          child: Text(_expanded ? l10n.postShowLess : l10n.postReadMore),
        ),
      ],
    );
  }
}

/// منطقة الكاتب (الصورة + الاسم): ضغطة بتفتح ملفه العام (≥ 48)، وزر للقارئ
class _AuthorTap extends StatelessWidget {
  const _AuthorTap({required this.onTap, required this.semanticLabel, required this.child});

  final VoidCallback? onTap;
  final String semanticLabel;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    if (onTap == null) return child;
    return Semantics(
      button: true,
      hint: semanticLabel,
      child: InkWell(
        borderRadius: AppRadii.card,
        onTap: onTap,
        child: ConstrainedBox(constraints: const BoxConstraints(minHeight: AppSizes.minTap), child: child),
      ),
    );
  }
}

class _Avatar extends StatelessWidget {
  const _Avatar({required this.name, required this.own});

  final String name;
  final bool own;

  static const double size = 40;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return ExcludeSemantics(
      child: Container(
        width: size,
        height: size,
        alignment: Alignment.center,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          color: own ? c.accentSoft : c.inset,
          border: Border.all(color: c.hairline),
        ),
        child: Text(
          name.characters.first.toUpperCase(),
          style: context.textTheme.labelLarge!.copyWith(color: own ? c.accent : c.fg2),
        ),
      ),
    );
  }
}

/// شارة الأداة: بتفتح شاشة الأداة (منطقة لمس 48)
class _SymbolChip extends StatelessWidget {
  const _SymbolChip({required this.symbol, this.onTap});

  final String symbol;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return Semantics(
      button: onTap != null,
      label: l10n.postOpenInstrument(symbol),
      onTap: onTap,
      excludeSemantics: true,
      child: InkWell(
        onTap: onTap,
        borderRadius: AppRadii.card,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: AppSizes.minTap),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              DecoratedBox(
                decoration: BoxDecoration(
                  color: c.inset,
                  borderRadius: AppRadii.badge,
                  border: Border.all(color: c.lineStrong),
                ),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(Icons.candlestick_chart_outlined, size: AppSizes.iconSm, color: c.accent),
                      const SizedBox(width: AppSpacing.xxs),
                      Text(symbol,
                          style: context.type.numSmall.copyWith(color: c.fg), textDirection: TextDirection.ltr),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// إعجاب: قلب (ذهبي لما معجب) + العدد. القارئ الصوتي بيسمع "إعجاب، 24" مع
/// حالة التبديل. تأكيد خفيف بالتكبير (spring) - بدون حركة مع "تقليل الحركة".
class _LikeButton extends StatelessWidget {
  const _LikeButton({required this.liked, required this.count, required this.onPressed});

  final bool liked;
  final int count;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final icon = AnimatedSwitcher(
      duration: context.motion(AppMotion.fast),
      switchInCurve: AppMotion.spring,
      transitionBuilder: (child, animation) => ScaleTransition(scale: animation, child: child),
      child: Icon(
        liked ? Icons.favorite_rounded : Icons.favorite_border_rounded,
        key: ValueKey(liked),
        size: AppSizes.iconMd,
        color: liked ? c.accent : c.fg2,
      ),
    );
    return _ActionButton(
      iconWidget: icon,
      count: count,
      semanticLabel: l10n.postLikes('$count'),
      toggled: liked,
      onPressed: () {
        AppHaptics.selection();
        onPressed();
      },
    );
  }
}

class _ActionButton extends StatelessWidget {
  const _ActionButton({
    this.icon,
    this.iconWidget,
    required this.count,
    required this.semanticLabel,
    required this.onPressed,
    this.toggled,
  });

  final IconData? icon;
  final Widget? iconWidget;
  final int count;
  final String semanticLabel;
  final VoidCallback onPressed;
  final bool? toggled;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Semantics(
      button: true,
      toggled: toggled,
      label: semanticLabel,
      onTap: onPressed,
      excludeSemantics: true,
      child: InkWell(
        onTap: onPressed,
        borderRadius: AppRadii.pillAll,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: AppSizes.minTap, minWidth: AppSizes.minTap),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.sm),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                iconWidget ?? Icon(icon, size: AppSizes.iconMd, color: c.fg2),
                const SizedBox(width: AppSpacing.xs),
                Text('$count', style: context.type.numSmall.copyWith(color: c.fg2)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
