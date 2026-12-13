import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart' as launcher;

// ═══════════════════════════════════════════════════════════
// ExternalLinkLauncher - فتح رابط من الخادم بالمتصفح (R6a-news، N1)
// ═══════════════════════════════════════════════════════════
//
// الويدجتس ما بتنادي url_launcher أبدًا: بتقرأ [externalLinkLauncherProvider]
// (الاختبارات بتحط fake، فما في platform channel).
// N1: المقال بينفتح بقارئنا جوّا التطبيق (ArticleReaderScreen، webview_flutter)؛
// هون بس "Open in browser" = المتصفح الخارجي (LaunchMode.externalApplication).
// الرابط بينفتح متل ما إجا: ما منبنيه ولا منغيّره.

/// رابط http/https صالح كما هو، غير هيك null (فاضي، مسافات جوّاته، scheme
/// تاني، بدون host). المسافات بالأطراف بس بتنشال.
Uri? safeHttpUrl(String? raw) {
  final value = raw?.trim();
  if (value == null || value.isEmpty || value.contains(RegExp(r'\s'))) return null;
  final uri = Uri.tryParse(value);
  if (uri == null || !uri.hasScheme || uri.host.isEmpty) return null;
  final scheme = uri.scheme.toLowerCase();
  if (scheme != 'https' && scheme != 'http') return null;
  return uri;
}

/// بيفتح رابط ويب بالمتصفح. true = انفتح، false = فشل (الشاشة بتبيّن رسالة).
abstract interface class ExternalLinkLauncher {
  Future<bool> openExternal(Uri uri);
}

typedef LaunchUrl = Future<bool> Function(Uri uri, launcher.LaunchMode mode);

/// التنفيذ الحقيقي فوق url_launcher. [launch] بيتبدّل بالاختبارات.
class UrlLauncherExternalLinkLauncher implements ExternalLinkLauncher {
  UrlLauncherExternalLinkLauncher({LaunchUrl? launch})
      : _launch = launch ?? ((uri, mode) => launcher.launchUrl(uri, mode: mode));

  final LaunchUrl _launch;

  @override
  Future<bool> openExternal(Uri uri) async {
    if (safeHttpUrl(uri.toString()) == null) return false;
    try {
      return await _launch(uri, launcher.LaunchMode.externalApplication);
    } catch (error) {
      // نوع الخطأ بس: رسالته ممكن فيها الرابط (رابط Telegram فيه كود الربط، R6e)
      debugPrint('ExternalLinkLauncher: external launch failed (${error.runtimeType})');
      return false;
    }
  }
}

/// المكان الوحيد يلي بيفتح روابط برّا التطبيق (الاختبارات: fake)
final externalLinkLauncherProvider = Provider<ExternalLinkLauncher>((ref) => UrlLauncherExternalLinkLauncher());
