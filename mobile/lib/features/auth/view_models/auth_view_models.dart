import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../controllers/auth_controller.dart';
import '../../../core/data/network_status.dart';
import '../../../core/network/api_exception.dart';
import '../../../providers/app_providers.dart';

/// حالة نموذج الدخول / إنشاء الحساب
@immutable
final class AuthFormState {
  const AuthFormState({this.submitting = false, this.error, this.offline = false});

  final bool submitting;

  /// سبب آخر فشل (ApiException أو غيره) - الشاشة بتعرض authErrorText تحت الحقول
  final Object? error;

  /// الفشل لأنو الجهاز بدون اتصال (ما انبعت طلب أصلًا)
  final bool offline;

  bool get failed => error != null || offline;
}

/// ViewModel شاشتي Log in و Create account (R3: الخادم الحقيقي): إرسال واحد
/// بنفس الوقت (ضغطة مزدوجة ما بتبعت طلبين)، والنتيجة true/false للشاشة.
class AuthFormViewModel extends AutoDisposeNotifier<AuthFormState> {
  @override
  AuthFormState build() => const AuthFormState();

  Future<bool> login({required String email, required String password}) =>
      _submit((auth) => auth.login(email: email, password: password));

  Future<bool> register({required String fullName, required String email, required String password}) =>
      _submit((auth) => auth.register(fullName: fullName, email: email, password: password));

  /// المستخدم عدّل الحقول بعد فشل: منخفي الرسالة
  void clearFailure() {
    if (state.failed) state = const AuthFormState();
  }

  Future<bool> _submit(Future<void> Function(AuthController auth) action) async {
    if (state.submitting) return false;
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      state = const AuthFormState(offline: true);
      return false;
    }
    state = const AuthFormState(submitting: true);
    final auth = ref.read(authControllerProvider);
    try {
      await action(auth);
    } catch (_) {
      // الفشل بيوصل تحت كحالة failure
    }
    final ok = auth.status == AuthStatus.success;
    final error = ok ? null : (auth.lastError ?? StateError('auth failed'));
    if (!ok) auth.clearError();
    state = AuthFormState(error: error, offline: error is ApiException && error.isOffline);
    return ok;
  }
}

final authFormViewModelProvider = AutoDisposeNotifierProvider<AuthFormViewModel, AuthFormState>(AuthFormViewModel.new);

// ── WhatsApp OTP ──────────────────────────────────────────

enum OtpStep {
  /// عم نطلب الرمز من الخادم
  sending,

  /// الرمز (يمكن) انبعت: المستخدم بيكتبه
  entering,

  /// عم نتحقق من الرمز
  verifying,

  /// الرقم انحفظ عالحساب
  verified,
}

@immutable
final class OtpState {
  const OtpState({this.step = OtpStep.sending, this.resendIn = 0, this.codeSent = false, this.error});

  final OtpStep step;

  /// كم ثانية باقي لحد ما يصير "Resend code" متاح (من `resend_in` أو Retry-After)
  final int resendIn;

  /// في رمز انبعت لهالرقم؟ (false = الطلب فشل: رقم غلط، الخدمة واقفة...)
  final bool codeSent;

  /// آخر فشل (طلب الرمز أو التحقق) - الشاشة بتترجمه، و"Skip for now" دايمًا موجود
  final Object? error;

  OtpState copyWith({OtpStep? step, int? resendIn, bool? codeSent, Object? error, bool clearError = false}) => OtpState(
        step: step ?? this.step,
        resendIn: resendIn ?? this.resendIn,
        codeSent: codeSent ?? this.codeSent,
        error: clearError ? null : error ?? this.error,
      );
}

/// ViewModel التحقق من رقم واتساب (D0 7، R3) لرقم واحد (E.164):
/// [send] بيطلب الرمز (`POST /users/me/phone`)، [verify] بيتحقق منه
/// (`/users/me/phone/verify`). ولا خطوة بتسكّر على المستخدم: الأخطاء بتطلع
/// كرسالة، و"Skip for now" بالشاشة دايمًا شغّال.
class OtpViewModel extends AutoDisposeFamilyNotifier<OtpState, String> {
  static const int codeLength = 5;
  static const int defaultResendSeconds = 60;

  @override
  OtpState build(String phone) => const OtpState();

  /// ثانية مرّت (الشاشة بتنادي هاد من مؤقتها)
  void tick() {
    if (state.resendIn > 0) state = state.copyWith(resendIn: state.resendIn - 1);
  }

  bool get canResend => state.resendIn == 0 && (state.step == OtpStep.entering);

  /// يطلب رمز (أول مرة، و"Resend"). true = انبعت.
  Future<bool> send() async {
    if (state.step == OtpStep.verifying || state.step == OtpStep.verified) return false;
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      state = state.copyWith(step: OtpStep.entering, error: const ApiException(ApiErrorKind.network));
      return false;
    }
    state = state.copyWith(step: OtpStep.sending, clearError: true);
    try {
      final sent = await ref.read(authControllerProvider).requestPhoneCode(arg);
      state = OtpState(step: OtpStep.entering, codeSent: true, resendIn: sent.resendIn.inSeconds);
      return true;
    } catch (error) {
      // otp_resend_wait = في رمز انبعت من شوي: منستنّى Retry-After
      final wait = error is ApiException ? error.retryAfter?.inSeconds : null;
      final stillSent = error is ApiException && error.code == 'otp_resend_wait';
      state = OtpState(
        step: OtpStep.entering,
        codeSent: state.codeSent || stillSent,
        resendIn: wait ?? 0,
        error: error,
      );
      return false;
    }
  }

  /// false = الرمز ناقص، في تحقق جاري، أو الرمز غلط (الخطأ بالحالة)
  Future<bool> verify(String code) async {
    if (state.step != OtpStep.entering || !isComplete(code)) return false;
    state = state.copyWith(step: OtpStep.verifying, clearError: true);
    try {
      await ref.read(authControllerProvider).verifyPhone(phoneE164: arg, code: code);
      state = state.copyWith(step: OtpStep.verified);
      return true;
    } catch (error) {
      state = state.copyWith(step: OtpStep.entering, error: error);
      return false;
    }
  }

  static bool isComplete(String code) => RegExp('^\\d{$codeLength}\$').hasMatch(code);
}

final otpViewModelProvider =
    AutoDisposeNotifierProviderFamily<OtpViewModel, OtpState, String>(OtpViewModel.new);
