import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../l10n/app_localizations.dart';
import '../../../utils/validators.dart';
import '../auth_error_text.dart';
import '../view_models/auth_view_models.dart';
import '../widgets/auth_scaffold.dart';

/// الدخول بكود واتساب، خطوة الرقم: نفس حقل الرقم وقاعدته تبع التحقق من الرقم
/// (Validators.normalizePhone، E.164 مع رمز الدولة)، "Send code" بيطلب الكود
/// (`POST /auth/otp/request`) وبعدها خطوة الكود (شاشة OtpVerificationScreen نفسها
/// بـ OtpPurpose.login). الخادم ما بيكشف إذا الرقم مسجّل، فما في "الرقم مش موجود".
/// 429 = الزر معطّل بعدّاد Retry-After؛ 503 = رسالة هادية بتدلّ عالبريد وكلمة السر.
class LoginCodeScreen extends ConsumerStatefulWidget {
  const LoginCodeScreen({super.key});

  @override
  ConsumerState<LoginCodeScreen> createState() => _LoginCodeScreenState();
}

class _LoginCodeScreenState extends ConsumerState<LoginCodeScreen> {
  final _formKey = GlobalKey<FormState>();
  final _phone = TextEditingController();
  Timer? _timer;
  bool _submitted = false;

  LoginCodeRequestViewModel get _vm => ref.read(loginCodeRequestViewModelProvider.notifier);

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(seconds: 1), (_) => _vm.tick());
  }

  @override
  void dispose() {
    _timer?.cancel();
    _phone.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    setState(() => _submitted = true);
    if (!(_formKey.currentState?.validate() ?? false)) return;
    final phone = Validators.normalizePhone(_phone.text);
    if (phone == null) return;
    FocusScope.of(context).unfocus();
    final resendIn = await _vm.request(phone);
    if (resendIn != null && mounted) {
      await context.pushOtpLogin(phone: phone, resendIn: resendIn);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final request = ref.watch(loginCodeRequestViewModelProvider);
    final wait = request.waitSeconds;
    final time = '${wait ~/ 60}:${(wait % 60).toString().padLeft(2, '0')}';
    final error = request.error;

    return AuthScaffold(
      children: [
        AuthHeader(icon: Icons.chat_outlined, title: l10n.loginCodeTitle, subtitle: l10n.loginCodeSubtitle),
        const SizedBox(height: AppSpacing.xl),
        AuthPanel(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Form(
                key: _formKey,
                autovalidateMode: _submitted ? AutovalidateMode.onUserInteraction : AutovalidateMode.disabled,
                child: AppTextField(
                  label: l10n.loginCodePhoneLabel,
                  controller: _phone,
                  enabled: !request.sending,
                  prefixIcon: Icons.chat_outlined,
                  helper: l10n.phoneHelper,
                  keyboardType: TextInputType.phone,
                  textInputAction: TextInputAction.done,
                  autofillHints: const [AutofillHints.telephoneNumber],
                  // نفس قاعدة رقم Password & security: مطلوب + E.164
                  validator: (v) => (v == null || v.trim().isEmpty) ? l10n.phoneInvalid : Validators.optionalPhone(v, l10n),
                  onChanged: (_) => _vm.clearFailure(),
                  onSubmitted: (_) => _send(),
                ),
              ),
              if (error != null) ...[
                const SizedBox(height: AppSpacing.md),
                AuthErrorBanner(authErrorText(l10n, error, AuthAction.loginCode)),
              ],
              const SizedBox(height: AppSpacing.xl),
              AppButton(
                label: wait > 0 ? l10n.loginCodeSendIn(time) : l10n.loginCodeSend,
                trailingIcon: wait > 0 ? null : Icons.arrow_forward_rounded,
                expand: true,
                loading: request.sending,
                onPressed: wait > 0 ? null : _send,
              ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.sm),
        Center(
          child: TextButton(
            onPressed: request.sending ? null : () => Navigator.of(context).maybePop(),
            style: TextButton.styleFrom(minimumSize: const Size(AppSizes.minTap, AppSizes.minTap)),
            child: Text(l10n.loginCodeUsePassword),
          ),
        ),
        const SizedBox(height: AppSpacing.lg),
        const AuthDisclaimer(),
      ],
    );
  }
}
