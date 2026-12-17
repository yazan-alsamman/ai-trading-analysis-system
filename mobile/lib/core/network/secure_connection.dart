import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'api_exception.dart';

// ═══════════════════════════════════════════════════════════
// AUD1a: مشكلة اتصال آمن (شهادة / TLS) - غالبًا ساعة الجهاز غلط
// ═══════════════════════════════════════════════════════════
//
// [SecureConnectionInterceptor] على الـ Dio الوحيد: طلب فشل بسبب الشهادة →
// true؛ أي استجابة من الخادم بعدها → false. الـ shell بيعرض شريط "Check your
// phone's date and time" + Try again طول ما هي true. الشهادة ما بتنقبل أبدًا
// (ما في callback يقبل شهادة غلط، ما منغيّر شي بالـ TLS).

class SecureConnectionProblemNotifier extends Notifier<bool> {
  @override
  bool build() => false;

  void report(bool problem) {
    if (state != problem) state = problem;
  }
}

final secureConnectionProblemProvider =
    NotifierProvider<SecureConnectionProblemNotifier, bool>(SecureConnectionProblemNotifier.new);

/// بيراقب الطلبات بس (ما بيغيّر ولا بيعيد شي)
class SecureConnectionInterceptor extends Interceptor {
  SecureConnectionInterceptor(this.report);

  final void Function(bool problem) report;

  /// خطأ dio سببه الشهادة / مصافحة TLS؟
  static bool isCertificateError(DioException err) =>
      err.type == DioExceptionType.badCertificate || ApiException.isCertificateFailure(err.error);

  @override
  void onResponse(Response<dynamic> response, ResponseInterceptorHandler handler) {
    report(false);
    handler.next(response);
  }

  @override
  void onError(DioException err, ErrorInterceptorHandler handler) {
    if (isCertificateError(err)) {
      report(true);
    } else if (err.response != null) {
      // الخادم ردّ (حتى لو بخطأ): الاتصال الآمن منيح
      report(false);
    }
    handler.next(err);
  }
}
