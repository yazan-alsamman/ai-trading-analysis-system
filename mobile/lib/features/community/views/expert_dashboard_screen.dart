import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/format/formatters.dart';
import '../../../core/links/external_link_launcher.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../../models/user_model.dart';
import '../../auth/auth_state.dart';
import '../../profile/widgets/profile_identity_card.dart';
import '../data/expert_studio_repository.dart';
import '../data/experts_repository.dart';
import '../models/chat_message.dart';
import '../models/expert.dart';
import '../models/expert_plan.dart';
import '../view_models/expert_conversations_view_model.dart';
import '../widgets/plan_card.dart';
import '../widgets/unread_badge.dart';

// ═══════════════════════════════════════════════════════════
// لوحة الخبير (R6c، قرار المستخدم 2026-12-11) - للخبير بس
// ═══════════════════════════════════════════════════════════
//
// من فوق لتحت: بطاقة الخبير، 3 أرقام (مشتركين، رسائل جديدة، خطط)، "Messages"
// (آخر 3 + View all)، "Your plans" (قراءة بس + رابط Expert Studio عالويب)،
// "See your page as traders see it". ما في قائمة مشتركين: العقد ما فيه مسار
// بيعرضهم (HANDOFF §8 سؤال للـ backend)، فالعدد بس. كل قسم إلو تحميل / خطأ /
// offline لحاله (قسم فاشل ما بيخبّي الباقي). السحب = الكل من جديد. حي: رسالة
// جديدة بتحدّث سطرها واللوحة مفتوحة.

/// "14:05" اليوم، وإلا تاريخ قصير
String conversationTime(BuildContext context, DateTime at, DateTime now) {
  final local = at.toLocal();
  final today = now.toLocal();
  if (local.year == today.year && local.month == today.month && local.day == today.day) {
    return Formatters.clock(local);
  }
  return MaterialLocalizations.of(context).formatShortDate(local);
}

bool _offline(Object? error) => error is ApiException && error.isOffline;

class ExpertDashboardScreen extends ConsumerStatefulWidget {
  const ExpertDashboardScreen({super.key});

  @override
  ConsumerState<ExpertDashboardScreen> createState() => _ExpertDashboardScreenState();
}

class _ExpertDashboardScreenState extends ConsumerState<ExpertDashboardScreen> {
  @override
  void initState() {
    super.initState();
    // فتح اللوحة = القائمة من جديد (ولا polling)
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) ref.read(expertConversationsProvider.notifier).refresh();
    });
  }

  Future<void> _refresh() async {
    final id = ref.read(cacheOwnerProvider);
    ref.invalidate(expertDetailProvider(id));
    ref.invalidate(ownPlansProvider);
    await Future.wait<void>([
      ref.read(expertConversationsProvider.notifier).refresh(),
      ref.read(expertDetailProvider(id).future).then<void>((_) {}, onError: (Object _) {}),
      ref.read(ownPlansProvider.future).then<void>((_) {}, onError: (Object _) {}),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    // حي واللوحة مفتوحة بس
    ref.watch(expertConversationsLiveProvider);
    final id = ref.watch(cacheOwnerProvider);
    final detail = ref.watch(expertDetailProvider(id));
    final conversations = ref.watch(expertConversationsProvider);
    final plans = ref.watch(ownPlansProvider);
    final user = switch (ref.watch(authStateProvider)) {
      SignedIn(:final user) => user,
      _ => null,
    };
    final unread = ref.watch(expertUnreadCountProvider);
    final activePlans = plans.valueOrNull?.where((p) => p.isActive).length;

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.expertDashboard, back: const PageBackButton()),
            Expanded(
              child: RefreshIndicator(
                color: context.colors.accent,
                onRefresh: _refresh,
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
                  children: [
                    _HeaderCard(detail: detail, user: user, onRetry: () => ref.invalidate(expertDetailProvider(id))),
                    const SizedBox(height: AppSpacing.md),
                    _StatsRow(
                      subscribers: detail.valueOrNull?.subscribersCount,
                      unread: unread,
                      plans: activePlans,
                    ),
                    const SizedBox(height: AppSpacing.xl),
                    _SectionTitle(
                      title: l10n.dashMessages,
                      action: (conversations.valueOrNull?.length ?? 0) > 3
                          ? TextButton(
                              style: TextButton.styleFrom(minimumSize: const Size(AppSizes.minTap, AppSizes.minTap)),
                              onPressed: context.pushExpertDashboardMessages,
                              child: Text(l10n.dashViewAll),
                            )
                          : null,
                    ),
                    const SizedBox(height: AppSpacing.xs),
                    ..._messages(context, conversations),
                    const SizedBox(height: AppSpacing.xl),
                    _SectionTitle(title: l10n.dashYourPlans),
                    const SizedBox(height: AppSpacing.xs),
                    ..._plans(context, plans),
                    const SizedBox(height: AppSpacing.xl),
                    AppButton.secondary(
                      label: l10n.dashSeeAsTraders,
                      icon: Icons.visibility_outlined,
                      expand: true,
                      onPressed: context.pushOwnExpertPreview,
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  List<Widget> _messages(BuildContext context, AsyncValue<List<ChatConversation>> conversations) {
    final l10n = AppLocalizations.of(context)!;
    final list = conversations.valueOrNull;
    if (list == null) {
      if (conversations.hasError) {
        return [
          _SectionProblem(
            message: _offline(conversations.error) ? l10n.dashOfflineSection : l10n.dashMessagesError,
            offline: _offline(conversations.error),
            onRetry: () => ref.read(expertConversationsProvider.notifier).refresh(),
          ),
        ];
      }
      return const [_RowsSkeleton(count: 3)];
    }
    if (list.isEmpty) {
      return [
        EmptyState(
            icon: Icons.chat_bubble_outline_rounded, title: l10n.dashNoMessages, message: l10n.dashNoMessagesBody),
      ];
    }
    return [
      for (final (i, c) in list.take(3).indexed) ...[
        if (i > 0) const SizedBox(height: AppSpacing.sm),
        ConversationRow(conversation: c),
      ],
    ];
  }

  List<Widget> _plans(BuildContext context, AsyncValue<List<ExpertPlan>> plans) {
    final l10n = AppLocalizations.of(context)!;
    final list = plans.valueOrNull;
    final link = ref.watch(expertStudioWebUriProvider);
    final rows = <Widget>[];
    if (list == null) {
      rows.add(plans.hasError
          ? _SectionProblem(
              message: _offline(plans.error) ? l10n.dashOfflineSection : l10n.dashPlansError,
              offline: _offline(plans.error),
              onRetry: () => ref.invalidate(ownPlansProvider),
            )
          : const _RowsSkeleton(count: 2));
    } else if (list.isEmpty) {
      rows.add(Text(l10n.dashNoPlans, style: context.textTheme.bodyMedium));
    } else {
      for (final (i, p) in list.indexed) {
        if (i > 0) rows.add(const SizedBox(height: AppSpacing.sm));
        rows.add(_PlanRow(plan: p));
      }
    }
    if (link != null) {
      rows.add(const SizedBox(height: AppSpacing.xs));
      rows.add(Align(
        alignment: AlignmentDirectional.centerStart,
        child: Semantics(
          hint: l10n.dashEditOnWebHint,
          child: TextButton.icon(
            style: TextButton.styleFrom(
              minimumSize: const Size(AppSizes.minTap, AppSizes.minTap),
              padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs),
            ),
            onPressed: () async {
              final messenger = ScaffoldMessenger.of(context);
              final opened = await ref.read(externalLinkLauncherProvider).openExternal(link);
              if (!opened) {
                messenger
                  ..hideCurrentSnackBar()
                  ..showSnackBar(SnackBar(content: Text(l10n.dashLinkFailed)));
              }
            },
            icon: const Icon(Icons.open_in_new_rounded),
            label: Text(l10n.dashEditOnWeb),
          ),
        ),
      ));
    }
    return rows;
  }
}

/// "View all": كل المحادثات (القائمة كاملة من الخادم، العرض lazy)
class ExpertConversationsScreen extends ConsumerWidget {
  const ExpertConversationsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    ref.watch(expertConversationsLiveProvider);
    final conversations = ref.watch(expertConversationsProvider);
    final list = conversations.valueOrNull;
    final Widget body;
    if (list == null && conversations.hasError) {
      body = ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: EdgeInsets.symmetric(horizontal: gutter),
        children: [
          _SectionProblem(
            message: _offline(conversations.error) ? l10n.dashOfflineSection : l10n.dashMessagesError,
            offline: _offline(conversations.error),
            onRetry: () => ref.read(expertConversationsProvider.notifier).refresh(),
          ),
        ],
      );
    } else if (list == null) {
      body = Padding(padding: EdgeInsets.symmetric(horizontal: gutter), child: const _RowsSkeleton(count: 5));
    } else if (list.isEmpty) {
      body = ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          EmptyState(
            illustrated: true,
            icon: Icons.chat_bubble_outline_rounded,
            title: l10n.dashNoMessages,
            message: l10n.dashNoMessagesBody,
          ),
        ],
      );
    } else {
      body = ListView.separated(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
        itemCount: list.length,
        separatorBuilder: (_, __) => const SizedBox(height: AppSpacing.sm),
        itemBuilder: (_, i) => ConversationRow(conversation: list[i]),
      );
    }
    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.dashMessages, back: const PageBackButton()),
            Expanded(
              child: RefreshIndicator(
                color: context.colors.accent,
                onRefresh: () => ref.read(expertConversationsProvider.notifier).refresh(),
                child: body,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// سطر محادثة: المشترك، آخر رسالة، الوقت، غير المقروء. عقدة semantics وحدة.
/// الكبسة بتفتح المحادثة (الخبير بيقدر يرد دايمًا).
class ConversationRow extends ConsumerWidget {
  const ConversationRow({super.key, required this.conversation});

  final ChatConversation conversation;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final conv = conversation;
    final name = conv.otherName.isEmpty ? l10n.chatSubscriberFallback : conv.otherName;
    final excerpt = conv.lastMessageExcerpt;
    final last = switch (excerpt) {
      null when conv.lastMessageAt != null => l10n.chatDeleted,
      null => null,
      final e when conv.lastMessageIsMine => l10n.dashYou(e),
      final e => e,
    };
    final at = conv.lastMessageAt;
    final time = at == null ? null : conversationTime(context, at, DateTime.now());
    final label = [
      name,
      if (last != null) last,
      if (time != null) time,
      if (conv.unread > 0) l10n.dashUnread(conv.unread),
    ].join('. ');
    return AppCard(
      onTap: () => context.pushConversation(conv.id),
      semanticLabel: label,
      // عقدة وحدة: الجملة فوق بس (بدون تكرار النصوص)
      child: ExcludeSemantics(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ProfileAvatar(name: name, path: null, size: 40),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    spacing: AppSpacing.xs,
                    runSpacing: AppSpacing.xxs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text(name, style: text.titleSmall!.copyWith(color: c.fg)),
                      if (time != null) Text(time, style: text.bodySmall),
                    ],
                  ),
                  if (last != null) ...[
                    const SizedBox(height: AppSpacing.xxs),
                    Text(
                      last,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: text.bodyMedium!.copyWith(
                        color: conv.unread > 0 ? c.fg : c.fg2,
                        fontWeight: conv.unread > 0 ? FontWeight.w600 : null,
                      ),
                    ),
                  ],
                ],
              ),
            ),
            if (conv.unread > 0) ...[
              const SizedBox(width: AppSpacing.xs),
              UnreadBadge(count: conv.unread),
            ],
          ],
        ),
      ),
    );
  }
}

/// بطاقة الخبير: الصورة، الاسم، Expert، النبذة. ما في ملف خبير (404) = ملاحظة
/// "أنشئه على الويب".
class _HeaderCard extends StatelessWidget {
  const _HeaderCard({required this.detail, required this.user, required this.onRetry});

  final AsyncValue<Expert?> detail;
  final UserModel? user;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final expert = detail.valueOrNull;
    final name = expert?.name ?? user?.displayName ?? '';
    final headline = expert?.headline ?? '';
    final String? note;
    if (detail.hasError && expert == null) {
      note = _offline(detail.error) ? l10n.dashOfflineSection : l10n.dashProfileError;
    } else if (detail.hasValue && expert == null) {
      note = l10n.dashNoProfile;
    } else {
      note = null;
    }
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              ExcludeSemantics(child: ProfileAvatar(name: name, path: null, size: 56)),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (detail.isLoading && expert == null && name.isEmpty)
                      const Skeleton(width: 140, height: 20)
                    else
                      Text(name, style: text.titleLarge),
                    const SizedBox(height: AppSpacing.xxs),
                    const RoleBadge(role: UserRole.expert),
                  ],
                ),
              ),
            ],
          ),
          if (headline.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.sm),
            Text(headline, style: text.bodyLarge!.copyWith(color: c.fg)),
          ],
          if (note != null) ...[
            const SizedBox(height: AppSpacing.sm),
            Text(note, style: text.bodyMedium),
            if (detail.hasError)
              Align(
                alignment: AlignmentDirectional.centerStart,
                child: AppButton.ghost(
                    label: l10n.tryAgain, icon: Icons.refresh_rounded, compact: true, onPressed: onRetry),
              ),
          ],
        ],
      ),
    );
  }
}

/// لحد 3 مربعات (بس يلي انقرى رقمها). كل مربع عقدة وحدة ("12 subscribers")؛
/// بالخط الكبير بيلتفّوا.
class _StatsRow extends StatelessWidget {
  const _StatsRow({required this.subscribers, required this.unread, required this.plans});

  final int? subscribers;
  final int? unread;
  final int? plans;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final tiles = [
      if (subscribers case final n?) (Icons.group_outlined, n, l10n.dashSubscribers, l10n.expertSubscribers(n)),
      if (unread case final n?) (Icons.mark_chat_unread_outlined, n, l10n.dashNewMessages, l10n.expertDashboardNew(n)),
      if (plans case final n?) (Icons.workspace_premium_outlined, n, l10n.dashPlans, l10n.dashPlansCount(n)),
    ];
    if (tiles.isEmpty) return const SizedBox.shrink();
    return LayoutBuilder(builder: (context, constraints) {
      const gap = AppSpacing.sm;
      final large = MediaQuery.textScalerOf(context).scale(1) > 1.3;
      final perRow = large ? 1 : 3;
      final width = (constraints.maxWidth - gap * (perRow - 1)) / perRow;
      Widget tile((IconData, int, String, String) entry) {
        final (icon, value, label, spoken) = entry;
        return SizedBox(
          width: width,
          child: Semantics(
            container: true,
            label: spoken,
            excludeSemantics: true,
            child: AppCard(
              padding: const EdgeInsets.all(AppSpacing.sm),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(icon, size: AppSizes.iconMd, color: context.colors.fg2),
                  const SizedBox(height: AppSpacing.xxs),
                  Text('$value', style: context.textTheme.titleLarge),
                  Text(label, style: context.textTheme.bodySmall),
                ],
              ),
            ),
          ),
        );
      }

      // R6d: كل صف بنفس الطول (عنوان التفّ لسطرين = كل مربعات الصف أطول معه)
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (var start = 0; start < tiles.length; start += perRow) ...[
            if (start > 0) const SizedBox(height: gap),
            IntrinsicHeight(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  for (final (i, entry) in tiles.skip(start).take(perRow).indexed) ...[
                    if (i > 0) const SizedBox(width: gap),
                    tile(entry),
                  ],
                ],
              ),
            ),
          ],
        ],
      );
    });
  }
}

/// خطة (قراءة بس): الاسم، "9.99 USD / month"، "7 days free"، مفعّلة / متوقفة
class _PlanRow extends StatelessWidget {
  const _PlanRow({required this.plan});

  final ExpertPlan plan;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final price = planPriceLine(context, plan);
    final trial = plan.trialDays > 0 ? l10n.dashPlanTrial(plan.trialDays) : null;
    final status = plan.isActive ? l10n.dashPlanActive : l10n.dashPlanPaused;
    return Semantics(
      container: true,
      label: [plan.name, planPriceSpoken(context, plan), if (trial != null) trial, status].join('. '),
      excludeSemantics: true,
      child: AppCard(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(plan.name, style: text.titleSmall!.copyWith(color: c.fg)),
                  const SizedBox(height: AppSpacing.xxs),
                  Text(price, style: text.bodyMedium),
                  if (trial != null) Text(trial, style: text.bodySmall),
                ],
              ),
            ),
            const SizedBox(width: AppSpacing.xs),
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  plan.isActive ? Icons.check_circle_outline_rounded : Icons.pause_circle_outline_rounded,
                  size: AppSizes.iconSm,
                  color: plan.isActive ? c.accent : c.fg3,
                ),
                const SizedBox(width: AppSpacing.xxs),
                Text(status, style: text.labelMedium!.copyWith(color: plan.isActive ? c.fg : c.fg2)),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _SectionTitle extends StatelessWidget {
  const _SectionTitle({required this.title, this.action});

  final String title;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Row(
        children: [
          Expanded(child: Semantics(header: true, child: Text(title, style: context.textTheme.titleMedium))),
          if (action != null) action!,
        ],
      );
}

/// قسم ما انقرى: السبب + Try again (الأقسام التانية بتضل)
class _SectionProblem extends StatelessWidget {
  const _SectionProblem({required this.message, required this.offline, required this.onRetry});

  final String message;
  final bool offline;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(offline ? Icons.cloud_off_outlined : Icons.error_outline_rounded, size: AppSizes.iconMd, color: c.fg2),
            const SizedBox(width: AppSpacing.xs),
            Expanded(child: Text(message, style: context.textTheme.bodyMedium!.copyWith(color: c.fg))),
          ],
        ),
        AppButton.ghost(label: l10n.tryAgain, icon: Icons.refresh_rounded, compact: true, onPressed: onRetry),
      ],
    );
  }
}

class _RowsSkeleton extends StatelessWidget {
  const _RowsSkeleton({required this.count});

  final int count;

  @override
  Widget build(BuildContext context) => LoadingRegion(
        child: Column(
          children: [
            for (var i = 0; i < count; i++) ...[
              if (i > 0) const SizedBox(height: AppSpacing.sm),
              const Skeleton(height: AppSpacing.huge + AppSpacing.md, radius: AppRadii.card),
            ],
          ],
        ),
      );
}
