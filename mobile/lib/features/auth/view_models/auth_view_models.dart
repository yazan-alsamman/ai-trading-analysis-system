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

/// شو بيعمل الكود: يتحقق من رقم عالحساب الحالي، أو يدخّل بدون كلمة سر
enum OtpPurpose {
  /// `POST /users/me/phone` + `/users/me/phone/verify` (داخل)
  verifyPhone,

  /// `POST /auth/otp/request` + `/auth/otp/login` (طالع)
  login,
}

/// مفتاح شاشة الكود: الرقم (E.164) + الغرض. [sentResendIn] = الكود انبعت من
/// قبل (خطوة الرقم بالدخول بكود): الشاشة ما بتطلب كود تاني وبتبلّش العدّاد منو.
typedef OtpTarget = ({String phone, OtpPurpose purpose, int? sentResendIn});

enum OtpStep {
  /// عم نطلب الرمز من الخادم
  sending,

  /// الرمز (يمكن) انبعت: المستخدم بيكتبه
  entering,

  /// عم نتحقق من الرمز
  verifying,

  /// الرقم انحفظ عالحساب (verifyPhone) أو المستخدم فات (login)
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

  /// آخر فشل (طلب الرمز أو التحقق) - الشاشة بتترجمه
  final Object? error;

  OtpState copyWith({OtpStep? step, int? resendIn, bool? codeSent, Object? error, bool clearError = false}) => OtpState(
        step: step ?? this.step,
        resendIn: resendIn ?? this.resendIn,
        codeSent: codeSent ?? this.codeSent,
        error: clearError ? null : error ?? this.error,
      );
}

/// ViewModel كود واتساب لرقم واحد (E.164)، لغرضين ([OtpPurpose]):
/// - verifyPhone (D0 7، R3): [send] = `POST /users/me/phone`، [verify] =
///   `/users/me/phone/verify`. ولا خطوة بتسكّر على المستخدم: "Skip for now" دايمًا.
/// - login: [send] = `POST /auth/otp/request`، [verify] = `/auth/otp/login` عبر
///   AuthController (نفس حفظ الجلسة تبع الدخول بكلمة السر).
class OtpViewModel extends AutoDisposeFamilyNotifier<OtpState, OtpTarget> {
  static const int codeLength = 5;
  static const int defaultResendSeconds = 60;

  @override
  OtpState build(OtpTarget target) {
    final sent = target.sentResendIn;
    return sent == null ? const OtpState() : OtpState(step: OtpStep.entering, codeSent: true, resendIn: sent);
  }

  /// الشاشة لازم تطلب كود أول ما تنفتح؟ (لا إذا خطوة الرقم بعتته)
  bool get needsFirstSend => arg.sentResendIn == null;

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
    final auth = ref.read(authControllerProvider);
    try {
      final sent = await switch (arg.purpose) {
        OtpPurpose.verifyPhone => auth.requestPhoneCode(arg.phone),
        OtpPurpose.login => auth.requestLoginCode(arg.phone),
      };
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
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      state = state.copyWith(error: const ApiException(ApiErrorKind.network));
      return false;
    }
    state = state.copyWith(step: OtpStep.verifying, clearError: true);
    final auth = ref.read(authControllerProvider);
    try {
      switch (arg.purpose) {
        case OtpPurpose.verifyPhone:
          await auth.verifyPhone(phoneE164: arg.phone, code: code);
        case OtpPurpose.login:
          // _signIn ما بيرمي: النتيجة بالحالة تبع المتحكّم
          await auth.loginWithCode(phoneE164: arg.phone, code: code);
          if (auth.status != AuthStatus.success) {
            final failure = auth.lastError ?? StateError('login with code failed');
            auth.clearError();
            throw failure;
          }
      }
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
    AutoDisposeNotifierProviderFamily<OtpViewModel, OtpState, OtpTarget>(OtpViewModel.new);

// ── Sign in with a WhatsApp code: خطوة الرقم ──────────────

@immutable
final class LoginCodeRequestState {
  const LoginCodeRequestState({this.sending = false, this.error, this.waitSeconds = 0});

  final bool sending;

  /// آخر فشل لطلب الكود (الشاشة بتترجمه)
  final Object? error;

  /// 429: كم ثانية باقي لحد ما ينفع نطلب من جديد (من Retry-After)
  final int waitSeconds;
}

/// ViewModel خطوة الرقم بـ "الدخول بكود واتساب": بيطلب الكود
/// (`POST /auth/otp/request`) وبيرجّع كم ثانية لإعادة الإرسال (null = ما انبعت).
/// `otp_resend_wait` = في كود انبعت لهالرقم من شوي: منكمّل لخطوة الكود
/// بعدّاد Retry-After. الخادم بيعطي نفس الجواب لرقم ما إلو حساب.
class LoginCodeRequestViewModel extends AutoDisposeNotifier<LoginCodeRequestState> {
  @override
  LoginCodeRequestState build() => const LoginCodeRequestState();

  /// ثانية مرّت (مؤقت الشاشة)
  void tick() {
    if (state.waitSeconds > 0) {
      state = LoginCodeRequestState(error: state.error, waitSeconds: state.waitSeconds - 1);
    }
  }

  /// المستخدم عدّل الرقم: منخفي الرسالة (العدّاد بيضل: الخادم بيعدّ لكل IP)
  void clearFailure() {
    if (state.error != null && !state.sending) state = LoginCodeRequestState(waitSeconds: state.waitSeconds);
  }

  /// [phoneE164] منظّف. النتيجة = ثواني إعادة الإرسال لخطوة الكود، null = ما في كود.
  Future<int?> request(String phoneE164) async {
    if (state.sending || state.waitSeconds > 0) return null;
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      state = const LoginCodeRequestState(error: ApiException(ApiErrorKind.network));
      return null;
    }
    state = const LoginCodeRequestState(sending: true);
    try {
      final sent = await ref.read(authControllerProvider).requestLoginCode(phoneE164);
      state = const LoginCodeRequestState();
      return sent.resendIn.inSeconds;
    } catch (error) {
      final wait = error is ApiException ? error.retryAfter?.inSeconds ?? 0 : 0;
      if (error is ApiException && error.code == 'otp_resend_wait') {
        state = const LoginCodeRequestState();
        return wait > 0 ? wait : OtpViewModel.defaultResendSeconds;
      }
      final rateLimited = error is ApiException && error.kind == ApiErrorKind.rateLimited;
      state = LoginCodeRequestState(error: error, waitSeconds: rateLimited ? wait : 0);
      return null;
    }
  }
}

final loginCodeRequestViewModelProvider =
    AutoDisposeNotifierProvider<LoginCodeRequestViewModel, LoginCodeRequestState>(LoginCodeRequestViewModel.new);
