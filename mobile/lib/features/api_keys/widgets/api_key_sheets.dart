import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../models/api_key_models.dart';
import '../view_models/api_keys_view_models.dart';
import 'api_key_text.dart';

// ═══════════════════════════════════════════════════════════
// Prompt 22: إنشاء مفتاح (الاسم، الصلاحيات من `/scopes`، المدة)، نافذة المفتاح
// الكامل (مرة وحدة، ما بتتسكّر إلا بـ «فهمت»)، وإعادة التسمية.
// ═══════════════════════════════════════════════════════════

/// الإنشاء ثم نافذة المفتاح. المفتاح الكامل بيمرّ من الطلب للنافذة بس.
Future<void> createApiKeyFlow(BuildContext context) async {
  final created = await showModalBottomSheet<ApiKeyCreated>(
    useRootNavigator: true,
    context: context,
    sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    builder: (_) => const CreateApiKeySheet(),
  );
  if (created == null || !context.mounted) return;
  await showApiKeySecretDialog(context, created.secret);
}

class CreateApiKeySheet extends ConsumerStatefulWidget {
  const CreateApiKeySheet({super.key});

  @override
  ConsumerState<CreateApiKeySheet> createState() => _CreateApiKeySheetState();
}

class _CreateApiKeySheetState extends ConsumerState<CreateApiKeySheet> {
  final TextEditingController _name = TextEditingController();
  final Set<String> _scopes = {};
  int? _expiry = kApiKeyExpiryChoices.first;
  bool _submitted = false;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  bool get _nameMissing => _name.text.trim().isEmpty;

  Future<void> _submit(List<ApiKeyScope> catalog) async {
    setState(() {
      _submitted = true;
      _error = null;
    });
    if (_nameMissing || _scopes.isEmpty || _busy) return;
    setState(() => _busy = true);
    final l10n = AppLocalizations.of(context)!;
    // ترتيب الكتالوج (الخادم بيرتّب كمان)
    final scopes = [for (final s in catalog) if (_scopes.contains(s.scope)) s.scope];
    try {
      final created = await ref.read(apiKeysProvider.notifier).create(name: _name.text, scopes: scopes, expiresInDays: _expiry);
      if (mounted) Navigator.of(context).pop(created);
    } catch (error) {
      if (mounted) setState(() => _error = apiKeyErrorText(l10n, error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);
    final scopes = ref.watch(apiKeyScopesProvider);
    final catalog = scopes.valueOrNull;

    final Widget scopeList;
    if (catalog != null) {
      scopeList = Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final s in catalog)
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              value: _scopes.contains(s.scope),
              title: Text(apiScopeLabel(l10n, s.scope, description: s.description)),
              subtitle: Text(
                s.adminOnly ? '${s.scope} · ${l10n.apiKeyScopeAdminOnly}' : s.scope,
                style: context.type.numSmall,
                textDirection: TextDirection.ltr,
                textAlign: TextAlign.start,
              ),
              onChanged: !s.grantable || _busy
                  ? null
                  : (on) => setState(() => on == true ? _scopes.add(s.scope) : _scopes.remove(s.scope)),
            ),
          if (_submitted && _scopes.isEmpty)
            Text(l10n.apiKeyScopesRequired, style: text.bodySmall!.copyWith(color: c.danger)),
        ],
      );
    } else if (scopes.hasError && !scopes.isLoading) {
      scopeList = ErrorState(message: apiKeyErrorText(l10n, scopes.error!), onRetry: () => ref.invalidate(apiKeyScopesProvider));
    } else {
      scopeList = const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card));
    }

    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.xl),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Semantics(header: true, child: Text(l10n.apiKeyCreateTitle, style: text.titleLarge)),
            const SizedBox(height: AppSpacing.md),
            TextField(
              controller: _name,
              enabled: !_busy,
              inputFormatters: [LengthLimitingTextInputFormatter(kApiKeyNameMax)],
              textInputAction: TextInputAction.done,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(
                labelText: l10n.apiKeyName,
                helperText: l10n.apiKeyNameHelp,
                helperMaxLines: 2,
                errorText: _submitted && _nameMissing ? l10n.apiKeyNameRequired : null,
              ),
            ),
            const SizedBox(height: AppSpacing.lg),
            Semantics(header: true, child: Text(l10n.apiKeyScopesTitle, style: text.titleSmall)),
            const SizedBox(height: AppSpacing.xxs),
            scopeList,
            const SizedBox(height: AppSpacing.lg),
            Semantics(header: true, child: Text(l10n.apiKeyExpiry, style: text.titleSmall)),
            const SizedBox(height: AppSpacing.xs),
            Semantics(
              container: true,
              label: l10n.apiKeyExpiry,
              child: Wrap(
                spacing: AppSpacing.xs,
                runSpacing: AppSpacing.xxs,
                children: [
                  for (final days in kApiKeyExpiryChoices)
                    ChoiceChip(
                      label: Text(days == null ? l10n.apiKeyExpiryNever : l10n.apiKeyExpiryDays('$days')),
                      selected: _expiry == days,
                      showCheckmark: false,
                      materialTapTargetSize: MaterialTapTargetSize.padded,
                      onSelected: _busy ? null : (_) => setState(() => _expiry = days),
                    ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.lg),
            if (_error case final message?)
              Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                child: Semantics(liveRegion: true, child: Text(message, style: text.bodyMedium!.copyWith(color: c.danger))),
              ),
            AppButton(
              label: l10n.apiKeysCreate,
              icon: Icons.key_rounded,
              expand: true,
              loading: _busy,
              onPressed: catalog == null || _busy ? null : () => _submit(catalog),
            ),
          ],
        ),
      ),
    );
  }
}

/// المفتاح الكامل مرة وحدة: ما بتتسكّر بالضغط برّا ولا بالرجوع، بس بـ «فهمت».
/// المفتاح بيضل بحالة النافذة لحد ما تتسكّر وبعدها بينمسح (ولا مرة log / تخزين).
Future<void> showApiKeySecretDialog(BuildContext context, String secret) => showDialog<void>(
      context: context,
      useRootNavigator: true,
      barrierDismissible: false,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (_) => ApiKeySecretDialog(secret: secret),
    );

class ApiKeySecretDialog extends StatefulWidget {
  const ApiKeySecretDialog({super.key, required this.secret});

  final String secret;

  @override
  State<ApiKeySecretDialog> createState() => _ApiKeySecretDialogState();
}

class _ApiKeySecretDialogState extends State<ApiKeySecretDialog> {
  late String? _secret = widget.secret;
  bool _copied = false;

  @override
  void dispose() {
    _secret = null;
    super.dispose();
  }

  Future<void> _copy() async {
    final secret = _secret;
    if (secret == null) return;
    await Clipboard.setData(ClipboardData(text: secret));
    if (!mounted) return;
    setState(() => _copied = true);
    final l10n = AppLocalizations.of(context)!;
    SemanticsService.sendAnnouncement(View.of(context), l10n.apiKeySecretCopied, Directionality.of(context));
  }

  void _close() {
    setState(() => _secret = null);
    Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final secret = _secret ?? '';
    return PopScope(
      canPop: false,
      child: AlertDialog(
        title: Text(l10n.apiKeySecretTitle),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  ExcludeSemantics(child: Icon(Icons.warning_amber_rounded, color: c.warning, size: AppSizes.iconLg)),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(child: Text(l10n.apiKeySecretWarning, style: text.bodyMedium)),
                ],
              ),
              const SizedBox(height: AppSpacing.md),
              DecoratedBox(
                decoration: BoxDecoration(
                  color: c.inset,
                  borderRadius: AppRadii.card,
                  border: Border.all(color: c.lineStrong),
                ),
                child: Padding(
                  padding: const EdgeInsets.all(AppSpacing.sm),
                  child: SelectableText(
                    secret,
                    key: const ValueKey('api-key-secret'),
                    style: context.type.num,
                    textDirection: TextDirection.ltr,
                  ),
                ),
              ),
              const SizedBox(height: AppSpacing.sm),
              AppButton.secondary(
                label: _copied ? l10n.apiKeySecretCopied : l10n.apiKeySecretCopy,
                icon: _copied ? Icons.check_rounded : Icons.copy_rounded,
                expand: true,
                onPressed: _copy,
              ),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: _close, child: Text(l10n.apiKeySecretDone)),
        ],
      ),
    );
  }
}

/// إعادة التسمية: 1–100 حرف
class RenameApiKeyDialog extends StatefulWidget {
  const RenameApiKeyDialog({super.key, required this.initial});

  final String initial;

  @override
  State<RenameApiKeyDialog> createState() => _RenameApiKeyDialogState();
}

class _RenameApiKeyDialogState extends State<RenameApiKeyDialog> {
  late final TextEditingController _controller = TextEditingController(text: widget.initial);
  bool _missing = false;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _submit() {
    final name = _controller.text.trim();
    if (name.isEmpty) {
      setState(() => _missing = true);
      return;
    }
    Navigator.of(context).pop(name);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return AlertDialog(
      title: Text(l10n.apiKeyRenameTitle),
      content: TextField(
        controller: _controller,
        autofocus: true,
        inputFormatters: [LengthLimitingTextInputFormatter(kApiKeyNameMax)],
        decoration: InputDecoration(
          labelText: l10n.apiKeyName,
          errorText: _missing ? l10n.apiKeyNameRequired : null,
        ),
        onSubmitted: (_) => _submit(),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.of(context).pop(), child: Text(l10n.cancel)),
        TextButton(onPressed: _submit, child: Text(l10n.save)),
      ],
    );
  }
}
