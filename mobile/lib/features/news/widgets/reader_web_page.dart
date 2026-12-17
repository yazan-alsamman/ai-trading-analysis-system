import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../../../core/web/web_view_health.dart';

// ═══════════════════════════════════════════════════════════
// صفحة ويب قارئ الأخبار (N1) - webview_flutter ورا interface صغير
// ═══════════════════════════════════════════════════════════
//
// الشاشة (ArticleReaderScreen) بتحكي مع [ReaderWebPage] بس؛ الاختبارات بتحط
// fake بـ [readerWebPageFactoryProvider] (ولا مرة الـ WebView الحقيقي).
// الأمان: http/https بس ([readerAllowsUrl]، كل scheme تاني بينمنع: intent:,
// tel:, file:, javascript: …)، JavaScript شغّال (مواقع الأخبار بدها ياه)، بس
// بدون JavaScript channel / جسر للتطبيق، وما منبعت tokens ولا cookies تبع
// التطبيق، وما منحقن شي بالصفحة.
// هون بس (القارئ) منستعمل webview_flutter؛ الـ checkout بييجي بـ R8.

/// تنقّل مسموح بالقارئ: http/https مع host بس
bool readerAllowsUrl(String url) {
  final uri = Uri.tryParse(url.trim());
  if (uri == null || uri.host.isEmpty) return false;
  final scheme = uri.scheme.toLowerCase();
  return scheme == 'https' || scheme == 'http';
}

/// أحداث الصفحة للشاشة
final class ReaderPageEvents {
  const ReaderPageEvents({
    required this.onPageStarted,
    required this.onProgress,
    required this.onPageFinished,
    required this.onMainFrameError,
  });

  /// بلّشت صفحة رئيسية (أول تحميل أو رابط جوّا الموقع)
  final void Function(String url) onPageStarted;

  /// 0..100
  final void Function(int progress) onProgress;
  final void Function(String url) onPageFinished;

  /// الصفحة الرئيسية فشلت (شبكة، خطأ HTTP على المستند، SSL).
  /// AUD1a: [WebLoadError.certificate] = شهادة / TLS (تلميح تاريخ ووقت الجهاز)
  final void Function({WebLoadError kind}) onMainFrameError;
}

/// صفحة ويب وحدة (الحقيقية: [WebViewReaderPage])
abstract interface class ReaderWebPage {
  /// الـ widget يلي بيعرض الصفحة
  Widget view();

  Future<void> load(Uri uri);
  Future<bool> canGoBack();
  Future<void> goBack();

  /// رابط الصفحة الحالية (null = ما في)
  Future<String?> currentUrl();
}

typedef ReaderWebPageFactory = ReaderWebPage Function(ReaderPageEvents events);

/// الاختبارات بتبدّله بـ fake
final readerWebPageFactoryProvider = Provider<ReaderWebPageFactory>((ref) => WebViewReaderPage.new);

/// التنفيذ الحقيقي فوق webview_flutter
class WebViewReaderPage implements ReaderWebPage {
  WebViewReaderPage(this._events) {
    _controller
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setNavigationDelegate(NavigationDelegate(
        onNavigationRequest: (request) {
          // كل scheme غير http/https (intent:, tel:, file:, javascript: …) بينمنع
          if (!readerAllowsUrl(request.url)) return NavigationDecision.prevent;
          if (request.isMainFrame) _mainUrl = request.url;
          return NavigationDecision.navigate;
        },
        onPageStarted: (url) {
          _mainUrl = url;
          _finished = false;
          _events.onPageStarted(url);
        },
        onProgress: _events.onProgress,
        onPageFinished: (url) {
          _finished = true;
          _events.onPageFinished(url);
        },
        onWebResourceError: (error) {
          // مورد فرعي (صورة، إعلان) فشل → الصفحة بتضل؛ المستند نفسه → خطأ.
          // isForMainFrame مش معروف (نسخ قديمة) → خطأ بس قبل ما تخلص الصفحة
          if (error.isForMainFrame ?? !_finished) {
            _events.onMainFrameError(
              kind: isCertificateWebError(error) ? WebLoadError.certificate : WebLoadError.general,
            );
          }
        },
        onHttpError: (error) {
          final status = error.response?.statusCode ?? 0;
          final url = (error.request?.uri ?? error.response?.uri)?.toString();
          if (status >= 400 && url != null && _sameDocument(url, _mainUrl)) _events.onMainFrameError();
        },
        onSslAuthError: (error) {
          // شهادة غلط: ما منكمّل أبدًا
          error.cancel();
          if (!_finished) _events.onMainFrameError(kind: WebLoadError.certificate);
        },
      ));
  }

  final ReaderPageEvents _events;
  final WebViewController _controller = WebViewController();
  String? _mainUrl;
  bool _finished = false;

  static bool _sameDocument(String a, String? b) {
    if (b == null) return false;
    String strip(String url) => url.split('#').first;
    return strip(a) == strip(b);
  }

  @override
  Widget view() => WebViewWidget(controller: _controller);

  @override
  Future<void> load(Uri uri) {
    _mainUrl = uri.toString();
    _finished = false;
    return _controller.loadRequest(uri);
  }

  @override
  Future<bool> canGoBack() => _controller.canGoBack();

  @override
  Future<void> goBack() => _controller.goBack();

  @override
  Future<String?> currentUrl() => _controller.currentUrl();
}
