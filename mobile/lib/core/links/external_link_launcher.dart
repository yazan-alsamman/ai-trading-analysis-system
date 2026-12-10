import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart' as launcher;

// ═══════════════════════════════════════════════════════════
// ExternalLinkLauncher - فتح رابط من الخادم (R6a-news)
// ═══════════════════════════════════════════════════════════
//
// الويدجتس ما بتنادي url_launcher أبدًا: بتقرأ [externalLinkLauncherProvider]
// (الاختبارات بتحط fake، فما في platform channel).
// الفتح جوّا التطبيق (LaunchMode.inAppBrowserView: Chrome Custom Tabs على
// Android، SFSafariViewController على iOS): المستخدم بيسكّره بزر الإغلاق أو
// Back وبيرجع لنفس الشاشة. إذا الجهاز ما بيدعمه → المتصفح الخارجي.
// الرابط بينفتح متل ما إجا من الخادم: ما منبنيه ولا منغيّره.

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

/// بيفتح رابط ويب. true = انفتح، false = فشل (الشاشة بتبيّن رسالة).
abstract interface class ExternalLinkLauncher {
  Future<bool> openInApp(Uri uri);
}

typedef LaunchModeSupport = Future<bool> Function(launcher.LaunchMode mode);
typedef LaunchUrl = Future<bool> Function(Uri uri, launcher.LaunchMode mode);

/// التنفيذ الحقيقي فوق url_launcher. [supports] و [launch] بيتبدّلوا بالاختبارات
/// (منطق الرجوع للمتصفح الخارجي بينفحص بدون المنصة).
class UrlLauncherExternalLinkLauncher implements ExternalLinkLauncher {
  UrlLauncherExternalLinkLauncher({LaunchModeSupport? supports, LaunchUrl? launch})
      : _supports = supports ?? launcher.supportsLaunchMode,
        _launch = launch ?? ((uri, mode) => launcher.launchUrl(uri, mode: mode));

  final LaunchModeSupport _supports;
  final LaunchUrl _launch;

  @override
  Future<bool> openInApp(Uri uri) async {
    if (uri.scheme != 'https' && uri.scheme != 'http') return false;
    var inApp = false;
    try {
      inApp = await _supports(launcher.LaunchMode.inAppBrowserView);
    } catch (error) {
      debugPrint('ExternalLinkLauncher: in-app support check failed: $error');
    }
    if (inApp && await _tryLaunch(uri, launcher.LaunchMode.inAppBrowserView)) return true;
    // الجهاز ما بيدعم العرض جوّا التطبيق (أو فشل) → المتصفح الخارجي
    return _tryLaunch(uri, launcher.LaunchMode.externalApplication);
  }

  Future<bool> _tryLaunch(Uri uri, launcher.LaunchMode mode) async {
    try {
      return await _launch(uri, mode);
    } catch (error) {
      debugPrint('ExternalLinkLauncher: $mode failed: $error');
      return false;
    }
  }
}

/// المكان الوحيد يلي بيفتح روابط برّا التطبيق (الاختبارات: fake)
final externalLinkLauncherProvider = Provider<ExternalLinkLauncher>((ref) => UrlLauncherExternalLinkLauncher());
