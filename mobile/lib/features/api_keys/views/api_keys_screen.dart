import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/clock.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../models/api_key_models.dart';
import '../view_models/api_keys_view_models.dart';
import '../widgets/api_key_sheets.dart';
import '../widgets/api_key_text.dart';

/// Prompt 22: «مفاتيح API» (حسابي ← كلمة المرور والأمان): القائمة (الاسم،
/// البادئة، الصلاحيات، آخر استخدام، الانتهاء)، إنشاء، إعادة تسمية، إلغاء بتأكيد،
/// والاستخدام. للتحليل فقط: المفتاح بيقرأ وما بينفّذ أوامر.
class ApiKeysScreen extends ConsumerWidget {
  const ApiKeysScreen({super.key});

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    try {
      await ref.read(apiKeysProvider.notifier).refresh();
    } catch (error) {
      if (!context.mounted) return;
      _snack(context, apiKeyErrorText(AppLocalizations.of(context)!, error));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final keys = ref.watch(apiKeysProvider);
    final value = keys.hasError ? null : keys.valueOrNull;
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();

    final Widget content;
    if (keys.hasError) {
      content = _ApiKeysFailure(error: keys.error!, onRetry: () => ref.invalidate(apiKeysProvider));
    } else if (value == null) {
      content = LoadingRegion(
        child: Column(children: [
          for (var i = 0; i < 2; i++) ...[
            if (i > 0) const SizedBox(height: AppSpacing.sm),
            const Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
          ],
        ]),
      );
    } else if (value.isEmpty) {
      content = EmptyState(
        illustrated: true,
        icon: Icons.key_outlined,
        title: l10n.apiKeysEmptyTitle,
        message: l10n.apiKeysEmptyBody,
      );
    } else {
      content = Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final (i, key) in value.indexed)
            Padding(
              key: ValueKey<String>(key.id),
              padding: EdgeInsets.only(top: i == 0 ? 0 : AppSpacing.sm),
              child: ApiKeyCard(apiKey: key, now: now),
            ),
        ],
      );
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.apiKeys, back: const PageBackButton(), icon: Icons.key_outlined),
            Expanded(
              child: RefreshIndicator(
                color: context.colors.accent,
                onRefresh: () => _refresh(context, ref),
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
                  children: [
                    Text(l10n.apiKeysIntro, style: context.textTheme.bodyMedium),
                    const SizedBox(height: AppSpacing.md),
                    AppButton(
                      label: l10n.apiKeysCreate,
                      icon: Icons.add_rounded,
                      expand: true,
                      onPressed: value == null ? null : () => createApiKeyFlow(context),
                    ),
                    const SizedBox(height: AppSpacing.lg),
                    content,
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

void _snack(BuildContext context, String message) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));
}

/// فشل التحميل: بلا اتصال و503 هادية، الباقي النص مع «حاول مجددًا»
class _ApiKeysFailure extends StatelessWidget {
  const _ApiKeysFailure({required this.error, required this.onRetry});

  final Object error;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final e = error;
    if (e is ApiException && e.isOffline) {
      return EmptyState(
        icon: Icons.cloud_off_outlined,
        title: l10n.offlineBannerTitle,
        message: l10n.apiKeysOffline,
        actionLabel: l10n.tryAgain,
        onAction: onRetry,
      );
    }
    if (e is ApiException && e.statusCode == 503) {
      return EmptyState(
        icon: Icons.pause_circle_outline_rounded,
        title: l10n.apiKeysUnavailableTitle,
        message: l10n.apiKeysUnavailableBody,
        actionLabel: l10n.tryAgain,
        onAction: onRetry,
      );
    }
    final specific = e is ApiException && e.kind != ApiErrorKind.server && e.kind != ApiErrorKind.unknown;
    return ErrorState(message: specific ? apiKeyErrorText(l10n, e) : l10n.apiKeysLoadError, onRetry: onRetry);
  }
}

/// كرت مفتاح: عقدة وحدة للقارئ الصوتي + قائمة ⋮ (إعادة تسمية، استخدام، إلغاء)
class ApiKeyCard extends ConsumerWidget {
  const ApiKeyCard({super.key, required this.apiKey, required this.now});

  final ApiKeyInfo apiKey;
  final DateTime now;

  Future<void> _rename(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final name = await showDialog<String>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (_) => RenameApiKeyDialog(initial: apiKey.name),
    );
    if (name == null || name == apiKey.name || !context.mounted) return;
    try {
      await ref.read(apiKeysProvider.notifier).rename(apiKey.id, name);
      if (context.mounted) _snack(context, l10n.apiKeyRenamed);
    } catch (error) {
      if (context.mounted) _snack(context, apiKeyErrorText(l10n, error));
    }
  }

  Future<void> _revoke(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final ok = await showDialog<bool>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (dialogContext) => AlertDialog(
        title: Text(l10n.apiKeyRevoke),
        content: Text(l10n.apiKeyRevokeBody),
        actions: [
          TextButton(onPressed: () => Navigator.of(dialogContext).pop(false), child: Text(l10n.apiKeyKeep)),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: c.danger),
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: Text(l10n.apiKeyRevoke),
          ),
        ],
      ),
    );
    if (ok != true || !context.mounted) return;
    try {
      await ref.read(apiKeysProvider.notifier).revoke(apiKey.id);
      if (context.mounted) _snack(context, l10n.apiKeyRevokedDone);
    } catch (error) {
      if (context.mounted) _snack(context, apiKeyErrorText(l10n, error));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final active = apiKey.isActive(now);
    final status = apiKeyStatus(l10n, apiKey, now);
    final scopes = [for (final s in apiKey.scopes) apiScopeLabel(l10n, s)].join(' · ');
    final lastUsed = apiKey.lastUsedAt == null ? l10n.apiKeyNeverUsed : l10n.apiKeyLastUsed(apiKeyDateTime(context, apiKey.lastUsedAt!));
    final expiry = apiKey.expiresAt == null
        ? l10n.apiKeyNoExpiry
        : (apiKey.isExpired(now) ? l10n.apiKeyExpired : l10n.apiKeyExpires(apiKeyDate(context, apiKey.expiresAt!)));

    void usage() => context.pushApiKeyUsage(apiKey.id);
    final actions = <(String, VoidCallback?)>[
      (l10n.apiKeyUsage, usage),
      (l10n.apiKeyRename, active ? () => _rename(context, ref) : null),
      (l10n.apiKeyRevoke, apiKey.revoked ? null : () => _revoke(context, ref)),
    ];

    return Semantics(
      container: true,
      button: true,
      label: [
        apiKey.name,
        status,
        '${l10n.apiKeyPrefix} ${apiKey.prefix}',
        scopes,
        lastUsed,
        expiry,
      ].join('. '),
      hint: l10n.apiKeyUsage,
      onTap: usage,
      customSemanticsActions: {
        for (final (label, action) in actions.skip(1))
          if (action != null) CustomSemanticsAction(label: label): action,
      },
      excludeSemantics: true,
      child: AppCard(
        onTap: usage,
        padding: const EdgeInsetsDirectional.fromSTEB(AppSpacing.md, AppSpacing.sm, AppSpacing.xxs, AppSpacing.sm),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    spacing: AppSpacing.xs,
                    runSpacing: AppSpacing.xxs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text(apiKey.name, style: text.titleSmall),
                      _StatusBadge(label: status, active: active),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.xxs),
                  Text('tk_${apiKey.prefix}_…', style: context.type.numSmall, textDirection: TextDirection.ltr),
                  const SizedBox(height: AppSpacing.xxs),
                  if (scopes.isNotEmpty) Text(scopes, style: text.bodySmall),
                  const SizedBox(height: AppSpacing.xxs),
                  Text(lastUsed, style: text.labelSmall!.copyWith(color: c.fg3)),
                  Text(expiry, style: text.labelSmall!.copyWith(color: apiKey.isExpired(now) && !apiKey.revoked ? c.danger : c.fg3)),
                ],
              ),
            ),
            PopupMenuButton<int>(
              tooltip: l10n.apiKeyMore,
              icon: Icon(Icons.more_vert_rounded, color: c.fg2),
              onSelected: (i) => actions[i].$2?.call(),
              itemBuilder: (_) => [
                for (final (i, (label, action)) in actions.indexed) PopupMenuItem(value: i, enabled: action != null, child: Text(label)),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _StatusBadge extends StatelessWidget {
  const _StatusBadge({required this.label, required this.active});

  final String label;
  final bool active;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return DecoratedBox(
      decoration: BoxDecoration(
        color: active ? c.accentSoft : c.inset,
        borderRadius: AppRadii.badge,
        border: Border.all(color: active ? c.accent.withValues(alpha: 0.35) : c.lineStrong),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs / 2),
        child: Text(label, style: context.textTheme.labelSmall!.copyWith(color: active ? c.accent : c.fg2)),
      ),
    );
  }
}
