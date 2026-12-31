import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../paper/view_models/paper_view_models.dart';
import '../../../app/router/app_navigator.dart';
import '../../../app/shell/widgets/back_to_home_button.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/motion.dart';
import '../../../core/widgets/settings_group.dart';
import '../../../l10n/app_localizations.dart';
import '../../../models/user_model.dart';
import '../../auth/auth_state.dart';
import '../../community/view_models/expert_conversations_view_model.dart';
import '../../community/widgets/unread_badge.dart';
import '../../follows/models/follow_models.dart';
import '../../follows/view_models/follows_view_models.dart';
import '../../follows/widgets/follow_counts.dart';
import '../../risk/models/risk_profile.dart';
import '../../risk/view_models/risk_profile_providers.dart';
import '../../risk/views/risk_limits_screen.dart';
import '../view_models/profile_view_model.dart';
import '../widgets/profile_identity_card.dart';

/// تبويب Profile: بطاقة الهوية + مجموعة "Trading" (حدود المخاطرة وتفضيلات
/// الإشعارات، R9 USER DECISION 2026-12-13) + تلات وجهات (كلمة المرور والأمان،
/// الإعدادات، المساعدة وحول) + تسجيل الخروج. كل التفاصيل بشاشاتها الفرعية.
/// (Y2: صف "Plan" انحذف مع شاشته: ما في خطط للتطبيق، بس خطط الخبراء.)
///
/// الدور المعماري: **View** - بترسم [ProfileState] بس، وكل فعل بيروح
/// لـ [ProfileViewModel] أو لشاشة فرعية.
class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  Future<void> _logout(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final confirmed = await showDialog<bool>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (dialogContext) => AlertDialog(
        title: Text(l10n.logOut),
        content: Text(l10n.confirmLogOut),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: Text(l10n.cancel),
          ),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: c.danger),
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: Text(l10n.logOut),
          ),
        ],
      ),
    );
    if (confirmed != true || !context.mounted) return;

    // الرجوع لـ Welcome بيصير تلقائيًا لما الجلسة تنتهي (TradingApp)
    await ref.read(profileViewModelProvider.notifier).logout();
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(profileViewModelProvider);
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);

    final sections = <Widget>[
      Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          ProfileIdentityCard(
            name: state.displayName ?? l10n.trader,
            email: state.email ?? l10n.guestEmail,
            avatarPath: state.avatarPath,
            role: state.role,
            onTap: context.pushEditProfile,
          ),
          // Prompt 11: "أتابعهم N" · "يتابعونني N" تحت الاسم مباشرة (بيفتحوا القائمتين)
          const SizedBox(height: AppSpacing.sm),
          const _FollowCountsRow(),
        ],
      ),
      // R6c: لوحة الخبير (للخبير بس) مع عدد الرسائل غير المقروءة
      // (نفس مصدر حارس المسار: authStateProvider)
      if (ref.watch(authStateProvider) case SignedIn(:final user) when user.role == UserRole.expert)
        const _ExpertDashboardGroup(),
      const _TradingGroup(),
      SettingsGroup(
        children: [
          SettingsTile(
            icon: Icons.lock_outline_rounded,
            title: l10n.passwordAndSecurity,
            subtitle: l10n.passwordAndSecuritySubtitle,
            onTap: context.pushSecurity,
          ),
          SettingsTile(
            icon: Icons.settings_outlined,
            title: l10n.settings,
            subtitle: l10n.settingsSubtitle,
            onTap: context.pushSettings,
          ),
          SettingsTile(
            icon: Icons.help_outline_rounded,
            title: l10n.helpAndAbout,
            subtitle: l10n.helpAndAboutSubtitle,
            onTap: context.pushHelpAbout,
          ),
        ],
      ),
      SettingsGroup(
        children: [
          SettingsTile(
            // نفس Icons.logout_rounded بس بتنعكس بالعربي (السهم طالع من الباب)
            icon: const IconData(0xf88b, fontFamily: 'MaterialIcons', matchTextDirection: true),
            iconColor: c.danger,
            titleColor: c.danger,
            title: state.isLoggingOut ? l10n.loggingOut : l10n.logOut,
            onTap: state.isLoggingOut ? null : () => _logout(context, ref),
            trailing: state.isLoggingOut
                ? SizedBox.square(
                    dimension: AppSizes.iconMd,
                    child: CircularProgressIndicator(strokeWidth: 2, color: c.danger),
                  )
                : const SizedBox.shrink(),
          ),
        ],
      ),
    ];

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: CustomScrollView(
          slivers: [
            SliverToBoxAdapter(child: TabHeader(title: l10n.navProfile)),
            SliverPadding(
              padding: EdgeInsets.fromLTRB(gutter, AppSpacing.lg, gutter, AppSpacing.xxl),
              sliver: SliverList.separated(
                itemCount: sections.length,
                separatorBuilder: (_, __) => const SizedBox(height: AppSpacing.xl),
                itemBuilder: (_, i) => FadeRise(index: i, child: sections[i]),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Prompt 11: عدّادات المتابعة (من ملفك العام). لسّا ما انقرت / فشلت = "—"،
/// والضغط بيفتح القائمة بكل الحالات (فيها حالاتها هي).
class _FollowCountsRow extends ConsumerWidget {
  const _FollowCountsRow();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final counts = ref.watch(myFollowCountsProvider).valueOrNull;
    return FollowCounts(items: [
      FollowCountData(
        label: l10n.followListFollowing,
        count: counts?.following,
        onTap: () => context.pushFollowList(FollowListKind.following.path),
      ),
      FollowCountData(
        label: l10n.followListFollowers,
        count: counts?.followers,
        onTap: () => context.pushFollowList(FollowListKind.followers.path),
      ),
    ]);
  }
}

/// R9: "Trading" = حدود المخاطرة (ملخّص من الخادم) + تفضيلات الإشعارات
class _TradingGroup extends ConsumerWidget {
  const _TradingGroup();

  static String _riskSubtitle(AppLocalizations l10n, AsyncValue<RiskProfile> state) {
    final profile = state.valueOrNull;
    if (profile == null) return l10n.riskLimitsRowHint;
    if (!profile.isSet) return l10n.riskLimitsNotSet;
    return riskLimitsSummary(l10n, profile);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    return SettingsGroup(
      title: l10n.tradingGroup,
      children: [
        SettingsTile(
          icon: Icons.shield_outlined,
          title: l10n.riskLimits,
          subtitle: _riskSubtitle(l10n, ref.watch(riskProfileProvider)),
          onTap: context.pushRiskLimits,
        ),
        // MOBILE-AI-TRADES: سجل فرص الذكاء الاصطناعي يلي أخدها المستخدم
        SettingsTile(
          icon: Icons.menu_book_outlined,
          title: l10n.aiTrTitle,
          subtitle: l10n.aiTrProfileHint,
          onTap: context.pushAiTrades,
        ),
        SettingsTile(
          icon: Icons.notifications_none_rounded,
          title: l10n.notificationPreferences,
          subtitle: l10n.chooseAlerts,
          onTap: context.pushNotificationPreferences,
        ),
        // MOBILE-PAPER: حساب التدريب (مخفي بس لما الخادم يقول مطفي)
        if (ref.watch(paperAvailableProvider).valueOrNull ?? false)
          SettingsTile(
            icon: Icons.account_balance_wallet_outlined,
            title: l10n.paperTitle,
            subtitle: l10n.paperLinkHint,
            onTap: context.pushPaper,
          ),
      ],
    );
  }
}

/// R6c: "Expert dashboard" + شارة غير المقروء (من `GET /conversations`، ما في
/// مصدر عدد تاني بالعقد). الصف كله عقدة وحدة (العدد بينضم لها).
class _ExpertDashboardGroup extends ConsumerWidget {
  const _ExpertDashboardGroup();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final unread = ref.watch(expertUnreadCountProvider) ?? 0;
    return SettingsGroup(
      children: [
        SettingsTile(
          icon: Icons.space_dashboard_outlined,
          title: l10n.expertDashboard,
          subtitle: l10n.expertDashboardSubtitle,
          onTap: context.pushExpertDashboard,
          trailing: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              UnreadBadge(count: unread, semanticLabel: l10n.expertDashboardNew(unread)),
              const SizedBox(width: AppSpacing.xxs),
              ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, color: c.fg3, size: AppSizes.iconLg)),
            ],
          ),
        ),
        // MOBILE-EXPERT-STUDIO: الملف والخطط والأرباح جوّا التطبيق (كان رابط ويب)
        SettingsTile(
          icon: Icons.design_services_outlined,
          title: l10n.studioTitle,
          subtitle: l10n.studioSubtitle,
          onTap: context.pushExpertStudio,
          trailing: ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, color: c.fg3, size: AppSizes.iconLg)),
        ),
      ],
    );
  }
}
