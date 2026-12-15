import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../../../core/web/web_view_health.dart';

// ═══════════════════════════════════════════════════════════
// صفحة الدفع (R8) - webview_flutter ورا interface صغير
// ═══════════════════════════════════════════════════════════
//
// التطبيق مش فورم الدفع: بيعرض صفحة الخادم بس (docs/subscriptions.md §2).
// الأمان:
// - JavaScript **مطفي**: صفحة الدفع التجريبية ما فيها سكربت أبدًا (CSP تبعها
//   `default-src 'none'`، فورم HTML عادي)، فما في داعي نشغّله.
// - ولا JavaScript channel / جسر للتطبيق، ولا tokens ولا cookies تبع التطبيق
//   (الطلب بدون headers).
// - التنقّل: http/https بس، وعلى host صفحة الدفع نفسها بس (الفورم بيبعت على
//   نفس المسار؛ الوثائق ما بتسمّي host تاني لمزوّد دفع). أي رابط تاني ما بيفتح شي.
// - رابط النتيجة (`/done` أو `status=succeeded|failed`) ما بينحمّل: الشاشة
//   بتتسكّر والحالة بتنقرا من `GET /me/subscriptions`.
// - ولا مرة منسجّل (log) رابط الصفحة (ممكن يكون فيه معرّف بيفتحها).
// - R8b (الصفحة البيضا): ما في صفحة بيضا بلا خطأ أبدًا. تنقّل رئيسي انمنع قبل
//   ما تخلص الصفحة (redirect لـ host تاني) → خطأ؛ "خلصت" على صفحة فاضية
//   (`about:blank`) أو host ممنوع → خطأ؛ 20 ث بلا صفحة → خطأ (الشاشة).

/// JavaScript لصفحة الدفع: **مطفي** (R8b تأكّد: صفحة الخادم HTML + CSS بس، و CSP
/// تبعها `default-src 'none'` بتمنع أي سكربت، فتشغيله ما بيغيّر شي). قارئ
/// الأخبار (N1) إله إعداده لحاله.
const JavaScriptMode kCheckoutJavaScriptMode = JavaScriptMode.disabled;

/// كيف خلصت صفحة الدفع (الحالة نفسها دايمًا من `GET /me/subscriptions`)
enum CheckoutOutcome {
  /// `status=succeeded`
  succeeded,

  /// `status=failed` (البطاقة انرفضت: ما انسحب شي)
  failed,

  /// صفحة النتيجة (`/done`) بدون حالة معروفة
  finished,

  /// المستخدم سكّر الصفحة
  closed,

  /// `expires_at` مرق
  expired,
}

/// رابط النتيجة؟ (`.../pay/demo/{id}/done?checkout_id=…&status=…`، أو أي رابط
/// فيه `status=succeeded|failed`). `checkout_id` لجلسة تانية = مش إلنا (null).
CheckoutOutcome? checkoutFinishFrom(String url, {required String checkoutId}) {
  final uri = Uri.tryParse(url.trim());
  if (uri == null) return null;
  final query = uri.queryParameters;
  final id = query['checkout_id'];
  if (id != null && id != checkoutId) return null;
  switch (query['status']) {
    case 'succeeded':
      return CheckoutOutcome.succeeded;
    case 'failed':
      return CheckoutOutcome.failed;
  }
  final segments = uri.pathSegments.where((s) => s.isNotEmpty).toList();
  if (segments.isNotEmpty && segments.last == 'done') return CheckoutOutcome.finished;
  return null;
}

/// شو منعمل برابط
sealed class CheckoutNavigation {
  const CheckoutNavigation();
}

/// على صفحة الدفع: بيكمّل
final class CheckoutAllow extends CheckoutNavigation {
  const CheckoutAllow();
}

/// برّا: ما بيفتح شي
final class CheckoutBlock extends CheckoutNavigation {
  const CheckoutBlock();
}

/// رابط النتيجة: بتتسكّر الشاشة
final class CheckoutFinish extends CheckoutNavigation {
  const CheckoutFinish(this.outcome);

  final CheckoutOutcome outcome;
}

/// قاعدة التنقّل جوّا صفحة الدفع (نفسها للـ WebView الحقيقي والـ fake)
final class CheckoutNavigationPolicy {
  CheckoutNavigationPolicy({required this.start, required this.checkoutId});

  /// رابط الصفحة (من استجابة الخادم)
  final Uri start;
  final String checkoutId;

  CheckoutNavigation decide(String url) {
    if (checkoutFinishFrom(url, checkoutId: checkoutId) case final outcome?) return CheckoutFinish(outcome);
    final uri = Uri.tryParse(url.trim());
    if (uri == null || uri.host.isEmpty) return const CheckoutBlock();
    final scheme = uri.scheme.toLowerCase();
    if (scheme != 'http' && scheme != 'https') return const CheckoutBlock();
    return uri.host.toLowerCase() == start.host.toLowerCase() ? const CheckoutAllow() : const CheckoutBlock();
  }

  /// الصفحة يلي "خلصت" هي فعلًا صفحة الدفع؟ (مش `about:blank`، مش فاضية، مش
  /// host ممنوع). غير هيك = صفحة بيضا → خطأ + Try again.
  bool showsCheckout(String? url) {
    final value = url?.trim() ?? '';
    if (value.isEmpty || value.toLowerCase().startsWith('about:')) return false;
    return decide(value) is CheckoutAllow;
  }
}

/// أحداث الصفحة للشاشة
final class CheckoutPageEvents {
  const CheckoutPageEvents({
    required this.onPageStarted,
    required this.onProgress,
    required this.onPageFinished,
    required this.onMainFrameError,
    required this.onNavigationBlocked,
    required this.onFinished,
  });

  final void Function() onPageStarted;

  /// 0..100
  final void Function(int progress) onProgress;
  /// المستند خلص ([url] = رابطه إذا معروف)
  final void Function(String? url) onPageFinished;
  /// AUD1a: [WebLoadError.certificate] = شهادة / TLS (تلميح تاريخ ووقت الجهاز)
  final void Function({WebLoadError kind}) onMainFrameError;

  /// تنقّل رئيسي انمنع (host تاني). قبل ما تخلص الصفحة = ما في صفحة → خطأ.
  final void Function() onNavigationBlocked;

  /// وصلنا لرابط النتيجة
  final void Function(CheckoutOutcome outcome) onFinished;
}

/// صفحة دفع وحدة (الحقيقية: [WebViewCheckoutPage])
abstract interface class CheckoutWebPage {
  Widget view();
  Future<void> load(Uri uri);
}

typedef CheckoutWebPageFactory = CheckoutWebPage Function(CheckoutNavigationPolicy policy, CheckoutPageEvents events);

/// الاختبارات بتبدّله بـ fake (ولا مرة الـ WebView الحقيقي)
final checkoutWebPageFactoryProvider = Provider<CheckoutWebPageFactory>((ref) => WebViewCheckoutPage.new);

/// التنفيذ الحقيقي فوق webview_flutter
class WebViewCheckoutPage implements CheckoutWebPage {
  WebViewCheckoutPage(this._policy, this._events) {
    _controller
      ..setJavaScriptMode(kCheckoutJavaScriptMode)
      ..setNavigationDelegate(NavigationDelegate(
        onNavigationRequest: (request) {
          switch (_policy.decide(request.url)) {
            case CheckoutFinish(:final outcome):
              _finish(outcome);
              return NavigationDecision.prevent;
            case CheckoutAllow():
              return NavigationDecision.navigate;
            case CheckoutBlock():
              if (request.isMainFrame) _events.onNavigationBlocked();
              return NavigationDecision.prevent;
          }
        },
        // redirect (303 بعد الفورم) ممكن ما يمرق من onNavigationRequest
        onPageStarted: (url) {
          if (_check(url)) return;
          _mainUrl = url;
          _finishedLoading = false;
          _events.onPageStarted();
        },
        onUrlChange: (change) {
          if (change.url case final url?) _check(url);
        },
        onProgress: _events.onProgress,
        onPageFinished: (url) {
          if (_check(url)) return;
          _finishedLoading = true;
          _events.onPageFinished(url);
        },
        onWebResourceError: (error) {
          if (error.isForMainFrame ?? !_finishedLoading) {
            _events.onMainFrameError(
              kind: isCertificateWebError(error) ? WebLoadError.certificate : WebLoadError.general,
            );
          }
        },
        onHttpError: (error) {
          // صفحة الفورم بترجع 422 مع الفورم نفسه (بطاقة غلط): مش خطأ تحميل
          // (مورد فرعي متل favicon ما بيحسب: المستند نفسه بس)
          final status = error.response?.statusCode ?? 0;
          final url = (error.request?.uri ?? error.response?.uri)?.toString();
          if ((status >= 500 || status == 404) && url != null && _sameDocument(url, _mainUrl)) {
            _events.onMainFrameError();
          }
        },
        onSslAuthError: (error) {
          error.cancel();
          _events.onMainFrameError(kind: WebLoadError.certificate);
        },
      ));
  }

  final CheckoutNavigationPolicy _policy;
  final CheckoutPageEvents _events;
  final WebViewController _controller = WebViewController();
  bool _finishedLoading = false;
  bool _done = false;
  String? _mainUrl;

  static bool _sameDocument(String a, String? b) {
    if (b == null) return false;
    String strip(String url) => url.split('#').first;
    return strip(a) == strip(b);
  }

  bool _check(String url) {
    if (_policy.decide(url) case CheckoutFinish(:final outcome)) {
      _finish(outcome);
      return true;
    }
    return false;
  }

  void _finish(CheckoutOutcome outcome) {
    if (_done) return;
    _done = true;
    _events.onFinished(outcome);
  }

  @override
  Widget view() => WebViewWidget(controller: _controller);

  /// بدون headers (ولا token ولا cookie تبع التطبيق)
  @override
  Future<void> load(Uri uri) {
    _mainUrl = uri.toString();
    _finishedLoading = false;
    return _controller.loadRequest(uri);
  }
}
