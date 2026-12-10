import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/shell/widgets/back_to_home_button.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/segment_label.dart';
import '../../../l10n/app_localizations.dart';
import '../../news/widgets/news_section.dart';
import '../view_models/expert_subscriptions_view_model.dart';
import '../widgets/experts_section.dart';
import '../widgets/posts_section.dart';

enum CommunitySection { news, posts, experts }

/// تبويب Community: شريط News · Posts · Experts تحت الرأس.
///
/// News: مزاج السوق + الأخبار بنبرتها وتعليقاتها. Posts: منشورات كل
/// الأعضاء (زر "New post" عائم بهالقسم بس). Experts: الخبراء الحقيقيين
/// (R8: اشتراك بصفحة دفع الخادم؛ الحالة من `GET /me/subscriptions`، بتنقرا من
/// جديد كل ما ينفتح القسم). كل قسم بيحتفظ بالسكرول تبعو لما تبدّل بينهم.
class CommunityScreen extends ConsumerStatefulWidget {
  const CommunityScreen({super.key});

  @override
  ConsumerState<CommunityScreen> createState() => _CommunityScreenState();
}

class _CommunityScreenState extends ConsumerState<CommunityScreen> {
  CommunitySection _section = CommunitySection.news;

  /// Experts بينبنى (وبيطلب) بس بعد أول فتح
  bool _expertsOpened = false;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final c = context.colors;
    // بخط كبير جدًا الأيقونات بتطلع من الشريط وبتضل الكلمات (3 أقسام بعرض الهاتف)
    final icons = MediaQuery.textScalerOf(context).scale(1) <= 1.3;
    final posts = _section == CommunitySection.posts;

    ButtonSegment<CommunitySection> segment(CommunitySection value, IconData icon, String label) => ButtonSegment(
          value: value,
          icon: icons ? Icon(icon) : null,
          // سطر واحد دايمًا: بالخط الكبير الكلمة بتصغر لتساع (ما بتلتف ولا بتنقص)
          label: SegmentLabel(label),
        );

    return Scaffold(
      floatingActionButton: posts
          ? FloatingActionButton.extended(
              onPressed: () => composePost(context),
              backgroundColor: c.primaryAction,
              foregroundColor: c.onPrimaryAction,
              icon: const Icon(Icons.edit_outlined),
              label: Text(l10n.newPost),
            )
          : null,
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TabHeader(title: l10n.navCommunity),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.sm),
              child: SegmentedButton<CommunitySection>(
                showSelectedIcon: false,
                segments: [
                  segment(CommunitySection.news, Icons.newspaper_rounded, l10n.communityNews),
                  segment(CommunitySection.posts, Icons.forum_outlined, l10n.communityPosts),
                  segment(CommunitySection.experts, Icons.support_agent_rounded, l10n.toolExperts),
                ],
                selected: {_section},
                onSelectionChanged: (selection) {
                  AppHaptics.selection();
                  setState(() => _section = selection.first);
                  // فتح Experts = الحالة من جديد (ولا polling)
                  if (_section == CommunitySection.experts) {
                    _expertsOpened = true;
                    ref.read(expertSubscriptionsProvider.notifier).refresh();
                  }
                },
              ),
            ),
            Expanded(
              child: IndexedStack(
                index: _section.index,
                children: [
                  const NewsSection(),
                  const PostsSection(),
                  if (_expertsOpened)
                    ExpertsSection(active: _section == CommunitySection.experts)
                  else
                    const SizedBox.shrink(),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
