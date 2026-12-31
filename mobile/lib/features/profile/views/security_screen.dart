import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/settings_group.dart';
import '../../../l10n/app_localizations.dart';
import '../../../providers/app_providers.dart';
import '../../../utils/validators.dart';
import '../../auth/auth_error_text.dart';

/// "Password & security" (من Profile), R3 على الخادم الحقيقي:
/// - تغيير كلمة المرور (`POST /users/me/password`، بعدها دخول من جديد بالكلمة
///   الجديدة لأنو الخادم بيسكّر كل الجلسات).
/// - رقم واتساب (D0 7): إضافة / تغيير (رمز على واتساب → شاشة التحقق) / إزالة.
class SecurityScreen extends ConsumerStatefulWidget {
  const SecurityScreen({super.key});

  @override
  ConsumerState<SecurityScreen> createState() => _SecurityScreenState();
}

class _SecurityScreenState extends ConsumerState<SecurityScreen> {
  final _formKey = GlobalKey<FormState>();
  final _current = TextEditingController();
  final _next = TextEditingController();
  final _confirm = TextEditingController();

  @override
  void dispose() {
    _current.dispose();
    _next.dispose();
    _confirm.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final l10n = AppLocalizations.of(context)!;
    FocusScope.of(context).unfocus();
    if (!(_formKey.currentState?.validate() ?? false)) return;

    final controller = ref.read(authControllerProvider);
    final ok = await controller.changePassword(currentPassword: _current.text, newPassword: _next.text);
    if (!mounted) return;
    final messenger = ScaffoldMessenger.of(context)..hideCurrentSnackBar();
    if (ok) {
      _formKey.currentState?.reset();
      _current.clear();
      _next.clear();
      _confirm.clear();
      // الدخول من جديد فشل = الجلسة خلصت (الـ router راح عـ Welcome)
      final signedOut = controller.currentUser == null;
      messenger.showSnackBar(
        SnackBar(content: Text(signedOut ? l10n.passwordChangedLogInAgain : l10n.passwordUpdatedSuccessfully)),
      );
    } else {
      messenger.showSnackBar(
        SnackBar(content: Text(authErrorText(l10n, controller.passwordFailure, AuthAction.password))),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final busy = ref.watch(authControllerProvider.select((c) => c.isChangingPassword));
    final gutter = AppSpacing.gutter(context);

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: ListView(
          padding: const EdgeInsets.only(bottom: AppSpacing.xxl),
          children: [
            PageHeader(title: l10n.passwordAndSecurity, back: const PageBackButton()),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, 0),
              child: AutofillGroup(
                child: Form(
                  key: _formKey,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(l10n.changePasswordIntro, style: context.textTheme.bodyMedium),
                      const SizedBox(height: AppSpacing.lg),
                      AppTextField(
                        label: l10n.currentPassword,
                        controller: _current,
                        enabled: !busy,
                        obscure: true,
                        textInputAction: TextInputAction.next,
                        autofillHints: const [AutofillHints.password],
                        validator: (v) => Validators.required(v, l10n, fieldName: l10n.currentPassword),
                      ),
                      const SizedBox(height: AppSpacing.md),
                      AppTextField(
                        label: l10n.newPassword,
                        controller: _next,
                        enabled: !busy,
                        obscure: true,
                        helper: l10n.passwordRequirementsHint,
                        textInputAction: TextInputAction.next,
                        autofillHints: const [AutofillHints.newPassword],
                        validator: (v) => Validators.password(v, l10n),
                      ),
                      const SizedBox(height: AppSpacing.md),
                      AppTextField(
                        label: l10n.confirmNewPassword,
                        controller: _confirm,
                        enabled: !busy,
                        obscure: true,
                        textInputAction: TextInputAction.done,
                        autofillHints: const [AutofillHints.newPassword],
                        validator: (v) => Validators.confirmPassword(v, _next.text, l10n),
                        onSubmitted: (_) => _submit(),
                      ),
                      const SizedBox(height: AppSpacing.xl),
                      AppButton(
                        label: l10n.updatePassword,
                        expand: true,
                        loading: busy,
                        onPressed: _submit,
                      ),
                    ],
                  ),
                ),
              ),
            ),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xxl, gutter, 0),
              child: const _WhatsAppSection(),
            ),
            // Prompt 22: مفاتيح API (تحت واتساب، بلا تحريك الباقي)
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xl, gutter, 0),
              child: SettingsGroup(
                children: [
                  SettingsTile(
                    icon: Icons.key_outlined,
                    title: l10n.apiKeys,
                    subtitle: l10n.apiKeysEntrySubtitle,
                    onTap: context.pushApiKeys,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// رقم واتساب: الحالة (موثّق / غير مضاف)، إضافة أو تغيير (رمز → شاشة التحقق)،
/// وإزالة بتأكيد
class _WhatsAppSection extends ConsumerStatefulWidget {
  const _WhatsAppSection();

  @override
  ConsumerState<_WhatsAppSection> createState() => _WhatsAppSectionState();
}

class _WhatsAppSectionState extends ConsumerState<_WhatsAppSection> {
  final _formKey = GlobalKey<FormState>();
  final _phone = TextEditingController();
  bool _editing = false;
  bool _removing = false;

  @override
  void dispose() {
    _phone.dispose();
    super.dispose();
  }

  void _sendCode() {
    FocusScope.of(context).unfocus();
    if (!(_formKey.currentState?.validate() ?? false)) return;
    final phone = Validators.normalizePhone(_phone.text);
    if (phone == null) return;
    setState(() => _editing = false);
    _phone.clear();
    // شاشة التحقق بتطلب الرمز أول ما تنفتح، وبترجع لهون بعد التحقق أو التخطي
    context.pushOtpVerification(phone: phone, fromSettings: true);
  }

  Future<void> _remove() async {
    final l10n = AppLocalizations.of(context)!;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(l10n.whatsappRemoveTitle),
        content: Text(l10n.whatsappRemoveBody),
        actions: [
          TextButton(onPressed: () => Navigator.of(context).pop(false), child: Text(l10n.cancel)),
          TextButton(onPressed: () => Navigator.of(context).pop(true), child: Text(l10n.whatsappRemove)),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() => _removing = true);
    String message;
    try {
      await ref.read(authControllerProvider).removePhone();
      message = l10n.whatsappRemoved;
    } catch (error) {
      message = authErrorText(l10n, error, AuthAction.phone);
    }
    if (!mounted) return;
    setState(() => _removing = false);
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final user = ref.watch(authControllerProvider.select((a) => a.currentUser));
    final phone = user?.hasVerifiedPhone == true ? user!.phoneE164 : null;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(header: true, child: Text(l10n.whatsappTitle, style: text.titleMedium)),
        const SizedBox(height: AppSpacing.xs),
        Text(l10n.whatsappIntro, style: text.bodyMedium),
        const SizedBox(height: AppSpacing.md),
        MergeSemantics(
          child: Row(
            children: [
              Icon(phone == null ? Icons.chat_outlined : Icons.verified_outlined,
                  color: phone == null ? c.fg2 : c.accent, size: AppSizes.iconLg),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      phone ?? l10n.whatsappNotAdded,
                      style: text.titleSmall,
                      textDirection: phone == null ? null : TextDirection.ltr,
                    ),
                    if (phone != null) Text(l10n.whatsappVerified, style: text.bodySmall!.copyWith(color: c.fg2)),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        if (_editing)
          Form(
            key: _formKey,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                AppTextField(
                  label: l10n.whatsappTitle,
                  controller: _phone,
                  prefixIcon: Icons.chat_outlined,
                  helper: l10n.phoneHelper,
                  keyboardType: TextInputType.phone,
                  textInputAction: TextInputAction.done,
                  autofillHints: const [AutofillHints.telephoneNumber],
                  validator: (v) => (v == null || v.trim().isEmpty) ? l10n.phoneInvalid : Validators.optionalPhone(v, l10n),
                  onSubmitted: (_) => _sendCode(),
                ),
                const SizedBox(height: AppSpacing.md),
                AppButton(label: l10n.whatsappSendCode, expand: true, onPressed: _sendCode),
                TextButton(
                  onPressed: () => setState(() => _editing = false),
                  style: TextButton.styleFrom(minimumSize: const Size(AppSizes.minTap, AppSizes.minTap)),
                  child: Text(l10n.cancel),
                ),
              ],
            ),
          )
        else
          Wrap(
            spacing: AppSpacing.sm,
            runSpacing: AppSpacing.xs,
            children: [
              OutlinedButton(
                onPressed: _removing ? null : () => setState(() => _editing = true),
                style: OutlinedButton.styleFrom(minimumSize: const Size(AppSizes.minTap, AppSizes.minTap)),
                child: Text(phone == null ? l10n.whatsappAdd : l10n.whatsappChange),
              ),
              if (phone != null)
                TextButton(
                  onPressed: _removing ? null : _remove,
                  style: TextButton.styleFrom(
                    foregroundColor: c.danger,
                    minimumSize: const Size(AppSizes.minTap, AppSizes.minTap),
                  ),
                  child: Text(l10n.whatsappRemove),
                ),
            ],
          ),
      ],
    );
  }
}
