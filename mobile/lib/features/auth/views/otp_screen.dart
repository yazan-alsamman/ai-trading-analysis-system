import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/widgets/app_illustration.dart';
import '../../../core/widgets/whole_word_title.dart';
import '../../../l10n/app_localizations.dart';
import '../auth_error_text.dart';
import '../view_models/auth_view_models.dart';
import '../widgets/auth_scaffold.dart';

/// التحقق من رقم واتساب (D0 7، R3): بتطلب الرمز أول ما تنفتح، رمز من 5 أرقام
/// بحقل واحد (بيقبل اللصق والتعبئة التلقائية)، عدّاد "إعادة الإرسال" من
/// `resend_in` / Retry-After، وبعد النجاح خطوة تأكيد واضحة. ما بتسكّر على
/// المستخدم أبدًا: الأخطاء بتطلع كرسالة و"Skip for now" دايمًا موجود.
/// من Create account → الرئيسية؛ من Password & security ([fromSettings]) → رجوع.
///
/// [OtpPurpose.login] (الدخول بكود واتساب): نفس المربعات والعدّاد واللصق
/// والإرسال التلقائي، بس الكود بيدخّل (`/auth/otp/login`) وبعدها الرئيسية
/// والـ stack بيتفضّى (متل الدخول بكلمة السر). ما في "Skip": في "Change number".
class OtpVerificationScreen extends ConsumerStatefulWidget {
  const OtpVerificationScreen({
    super.key,
    required this.phone,
    this.fromSettings = false,
    this.purpose = OtpPurpose.verifyPhone,
    this.sentResendIn,
  });

  /// E.164 (منظّف بـ Validators.normalizePhone)
  final String phone;
  final bool fromSettings;
  final OtpPurpose purpose;

  /// الكود انبعت من خطوة الرقم: ثواني إعادة الإرسال (null = الشاشة بتطلب كود)
  final int? sentResendIn;

  @override
  ConsumerState<OtpVerificationScreen> createState() => _OtpVerificationScreenState();
}

class _OtpVerificationScreenState extends ConsumerState<OtpVerificationScreen> {
  final _code = TextEditingController();
  final _focus = FocusNode();
  Timer? _timer;
  bool _showIncomplete = false;

  OtpTarget get _target => (phone: widget.phone, purpose: widget.purpose, sentResendIn: widget.sentResendIn);

  OtpViewModel get _vm => ref.read(otpViewModelProvider(_target).notifier);

  bool get _login => widget.purpose == OtpPurpose.login;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(seconds: 1), (_) => _vm.tick());
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && _vm.needsFirstSend) _vm.send();
    });
  }

  /// بعد النجاح أو "Skip for now": من الإعدادات رجوع، من التسجيل الرئيسية
  void _leave() {
    if (widget.fromSettings && Navigator.of(context).canPop()) {
      Navigator.of(context).pop();
    } else {
      context.pushHomeAndClearStack();
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    _code.dispose();
    _focus.dispose();
    super.dispose();
  }

  Future<void> _verify() async {
    if (!OtpViewModel.isComplete(_code.text)) {
      setState(() => _showIncomplete = true);
      _focus.requestFocus();
      return;
    }
    FocusScope.of(context).unfocus();
    final ok = await _vm.verify(_code.text);
    if (ok && _login && mounted) {
      // نفس الدخول بكلمة السر: الرئيسية والـ stack بيتفضّى (تسجيل جهاز الإشعارات
      // بيصير بالـ shell: PushRegistrationScope)
      context.pushHomeAndClearStack();
      return;
    }
    if (!ok && mounted) {
      // رمز غلط أو منتهي: منفضّي المربعات (إعادة الإرسال بتضل متاحة)
      _code.clear();
      setState(() {});
    }
  }

  Future<void> _resend() async {
    final l10n = AppLocalizations.of(context)!;
    _code.clear();
    setState(() => _showIncomplete = false);
    final sent = await _vm.send();
    if (!mounted || !sent) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(l10n.otpResent)));
  }

  @override
  Widget build(BuildContext context) {
    final otp = ref.watch(otpViewModelProvider(_target));
    // بالدخول ما في خطوة نجاح: الشاشة بتضل "عم يتحقق" لحد ما تطلع الرئيسية
    final verified = otp.step == OtpStep.verified && !_login;

    return PopScope(
      // بعد التحقق ما في رجوع لشاشة الرمز - بس "Continue"
      canPop: !verified,
      child: AuthScaffold(
        showBack: !verified,
        children: [
          AnimatedSwitcher(
            duration: context.motion(AppMotion.medium),
            switchInCurve: AppMotion.out,
            switchOutCurve: AppMotion.exit,
            child: verified
                ? _Verified(key: const ValueKey('verified'), phone: widget.phone, onContinue: _leave)
                : _entry(context, otp),
          ),
        ],
      ),
    );
  }

  Widget _entry(BuildContext context, OtpState otp) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final verifying = otp.step == OtpStep.verifying || otp.step == OtpStep.verified;
    final sending = otp.step == OtpStep.sending;
    final seconds = otp.resendIn;
    final time = '${seconds ~/ 60}:${(seconds % 60).toString().padLeft(2, '0')}';
    final error = otp.error;

    return Column(
      key: const ValueKey('entry'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AuthHeader(
          icon: Icons.chat_outlined,
          title: _login ? l10n.otpLoginCodeTitle : l10n.otpTitle,
          subtitle: l10n.otpBody,
          emphasis: widget.phone,
        ),
        const SizedBox(height: AppSpacing.xl),
        AuthPanel(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _CodeField(
                controller: _code,
                focusNode: _focus,
                enabled: !verifying && !sending,
                error: _showIncomplete && !OtpViewModel.isComplete(_code.text),
                onChanged: (value) {
                  setState(() {});
                  if (OtpViewModel.isComplete(value)) _verify();
                },
              ),
              if (_showIncomplete && !OtpViewModel.isComplete(_code.text)) ...[
                const SizedBox(height: AppSpacing.xs),
                Semantics(
                  liveRegion: true,
                  child: Text(l10n.otpIncomplete, style: context.textTheme.bodySmall!.copyWith(color: c.danger)),
                ),
              ],
              if (sending) ...[
                const SizedBox(height: AppSpacing.md),
                Semantics(
                  liveRegion: true,
                  child: Text(l10n.otpSending, style: context.textTheme.bodySmall),
                ),
              ],
              if (error != null) ...[
                const SizedBox(height: AppSpacing.md),
                AuthErrorBanner(_errorText(l10n, otp)),
              ],
              const SizedBox(height: AppSpacing.xl),
              AppButton(
                label: _login ? l10n.logIn : l10n.otpVerify,
                expand: true,
                loading: verifying,
                onPressed: sending ? null : _verify,
              ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.sm),
        Center(
          child: seconds > 0
              ? Padding(
                  padding: const EdgeInsets.symmetric(vertical: AppSpacing.sm),
                  child: Text(
                    l10n.otpResendIn(time),
                    style: context.textTheme.bodyMedium,
                  ),
                )
              : TextButton(
                  onPressed: verifying || sending ? null : _resend,
                  style: TextButton.styleFrom(minimumSize: const Size(AppSizes.minTap, AppSizes.minTap)),
                  child: Text(l10n.otpResend),
                ),
        ),
        if (_login) ...[
          // رقم غلط؟ رجوع لخطوة الرقم (الخادم ما بيقول إذا الرقم إلو حساب)
          Center(
            child: TextButton(
              onPressed: verifying ? null : () => Navigator.of(context).maybePop(),
              style: TextButton.styleFrom(minimumSize: const Size(AppSizes.minTap, AppSizes.minTap)),
              child: Text(l10n.otpLoginChangeNumber),
            ),
          ),
          Text(l10n.otpLoginNote, style: context.textTheme.bodySmall, textAlign: TextAlign.center),
        ] else ...[
          // ولا مرة بيسكّر على المستخدم: التخطي دايمًا متاح
          Center(
            child: TextButton(
              onPressed: verifying ? null : _leave,
              style: TextButton.styleFrom(minimumSize: const Size(AppSizes.minTap, AppSizes.minTap)),
              child: Text(l10n.otpSkip),
            ),
          ),
          Text(l10n.otpSkipNote, style: context.textTheme.bodySmall, textAlign: TextAlign.center),
        ],
      ],
    );
  }

  /// الرسالة: "الرمز ما انبعت" + السبب إذا الطلب نفسه فشل
  String _errorText(AppLocalizations l10n, OtpState otp) {
    final reason = authErrorText(l10n, otp.error, _login ? AuthAction.loginCode : AuthAction.phone);
    final error = otp.error;
    final codeRequestFailed = !otp.codeSent && !(error is ApiException && error.code == 'invalid_code');
    return codeRequestFailed ? '${l10n.otpNotSent} $reason' : reason;
  }
}

/// حقل الرمز: TextField حقيقي (شفاف) فوق 5 مربعات مرسومة - القارئ الصوتي
/// واللصق والتعبئة التلقائية بيشتغلوا عالحقل نفسه
class _CodeField extends StatelessWidget {
  const _CodeField({
    required this.controller,
    required this.focusNode,
    required this.enabled,
    required this.error,
    required this.onChanged,
  });

  final TextEditingController controller;
  final FocusNode focusNode;
  final bool enabled;
  final bool error;
  final ValueChanged<String> onChanged;

  static const double _boxHeight = 64;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final code = controller.text;

    return SizedBox(
      height: _boxHeight,
      child: Stack(
        children: [
          ExcludeSemantics(
            child: Directionality(
              // الأرقام دايمًا من اليسار لليمين
              textDirection: TextDirection.ltr,
              child: ListenableBuilder(
                listenable: focusNode,
                builder: (context, _) => Row(
                  children: [
                    for (var i = 0; i < OtpViewModel.codeLength; i++) ...[
                      if (i > 0) const SizedBox(width: AppSpacing.xs),
                      Expanded(
                        child: _Box(
                          digit: i < code.length ? code[i] : null,
                          active: focusNode.hasFocus && i == code.length.clamp(0, OtpViewModel.codeLength - 1),
                          error: error,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
          Positioned.fill(
            child: Opacity(
              opacity: 0,
              // الحقل مخفي بصريًا بس لازم يضل بشجرة القارئ (وإلا ما في طريقة تدخّل الرمز)
              alwaysIncludeSemantics: true,
              child: TextField(
                controller: controller,
                focusNode: focusNode,
                enabled: enabled,
                autofocus: true,
                keyboardType: TextInputType.number,
                textInputAction: TextInputAction.done,
                autofillHints: const [AutofillHints.oneTimeCode],
                inputFormatters: [
                  FilteringTextInputFormatter.digitsOnly,
                  LengthLimitingTextInputFormatter(OtpViewModel.codeLength),
                ],
                showCursor: false,
                enableInteractiveSelection: true,
                decoration: InputDecoration(
                  labelText: l10n.otpLabel,
                  counterText: '',
                  border: InputBorder.none,
                ),
                style: TextStyle(color: c.fg),
                onChanged: onChanged,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _Box extends StatelessWidget {
  const _Box({required this.digit, required this.active, required this.error});

  final String? digit;
  final bool active;
  final bool error;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final border = error ? c.danger : (active ? c.accent : c.outline);
    return AnimatedContainer(
      duration: context.motion(AppMotion.fast),
      curve: AppMotion.out,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: c.inset,
        borderRadius: AppRadii.field,
        border: Border.all(color: border, width: active || error ? 2 : 1),
      ),
      child: Text(digit ?? '', style: context.type.numLarge),
    );
  }
}

/// بعد التحقق: خطوة نجاح واضحة - علامة صح بتنرسم، العنوان، سطر "الرقم
/// متحقَّق منه" بالرقم نفسه، و"Continue" (الرئيسية، أو رجوع للإعدادات)
class _Verified extends StatelessWidget {
  const _Verified({super.key, required this.phone, required this.onContinue});

  final String phone;
  final VoidCallback onContinue;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    return Semantics(
      liveRegion: true,
      container: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SizedBox(height: AppSpacing.xxl),
          const Center(child: SuccessIllustration(size: 144)),
          const SizedBox(height: AppSpacing.xl),
          Semantics(
            header: true,
            child: WholeWordTitle(
              l10n.otpDoneTitle,
              style: text.displayMedium!.copyWith(color: c.fg),
              textAlign: TextAlign.center,
            ),
          ),
          const SizedBox(height: AppSpacing.xs),
          Text(
            l10n.otpDoneBody,
            style: text.bodyLarge!.copyWith(color: c.fg2),
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: AppSpacing.xl),
          AuthPanel(
            child: Row(
              children: [
                Icon(Icons.verified_outlined, size: AppSizes.iconLg, color: c.accent),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(l10n.otpVerifiedRow, style: text.titleSmall),
                      Text(
                        phone,
                        style: text.bodyMedium!.copyWith(color: c.fg2),
                        textDirection: TextDirection.ltr,
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.xxl),
          AppButton(
            label: l10n.otpContinue,
            trailingIcon: Icons.arrow_forward_rounded,
            expand: true,
            onPressed: onContinue,
          ),
        ],
      ),
    );
  }
}
