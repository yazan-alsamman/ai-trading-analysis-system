import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../../l10n/app_localizations.dart';
import '../links/external_link_launcher.dart';
import '../storage/preferences_provider.dart';
import '../theme/theme_context.dart';

// ═══════════════════════════════════════════════════════════
// صحة الـ WebView (AUD1a) - قارئ الأخبار + صفحة الدفع
// ═══════════════════════════════════════════════════════════
//
// (B) خطأ شهادة (غالبًا ساعة الجهاز غلط: ERR_CERT_DATE_INVALID) → رسالة فيها
//     "Check your phone's date and time" + Try again. الشهادة الغلط ولا مرة
//     بتنقبل (onSslAuthError → cancel دايمًا).
// (C) Android System WebView قديم (Chrome/NN بالـ user agent، NN < 100) →
//     تلميح صغير مرة وحدة بالقارئ وبالدفع، بينسكّر وبينحفظ عالجهاز، وزر بيفتح
//     صفحة com.google.android.webview بـ Google Play (تطبيق خارجي).

/// خطأ تحميل المستند: عادي، أو شهادة / مصافحة TLS
enum WebLoadError { general, certificate }

/// خطأ مورد من الـ WebView سببه الشهادة / TLS؟ (نوعه، أو نص Chromium
/// `net::ERR_CERT_*` / `ERR_SSL_*`)
bool isCertificateWebError(WebResourceError error) {
  if (error.errorType == WebResourceErrorType.failedSslHandshake) return true;
  final text = error.description.toUpperCase();
  return text.contains('ERR_CERT_') || text.contains('ERR_SSL_');
}

/// أقل نسخة WebView منعرف إنها بتعرض الصفحات منيح
const int kMinWebViewMajor = 100;

/// صفحة Android System WebView بـ Google Play (https: Android بيفتحها بتطبيق Play)
final Uri kWebViewPlayStoreUri =
    Uri.parse('https://play.google.com/store/apps/details?id=com.google.android.webview');

const String kWebViewHintDismissedKey = 'webview_update_hint_dismissed';

/// رقم النسخة الكبير من `Chrome/NN.x.y.z` (null = ما في / مش رقم)
int? chromeMajorVersion(String? userAgent) {
  if (userAgent == null) return null;
  final match = RegExp(r'Chrome/(\d+)').firstMatch(userAgent);
  return match == null ? null : int.tryParse(match.group(1)!);
}

/// الـ user agent الافتراضي تبع الـ WebView (Android بس، مرة وحدة بعمر التطبيق).
/// أي فشل = null (ما في تلميح). الاختبارات بتعمل override.
final webViewUserAgentProvider = FutureProvider<String?>((ref) async {
  if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) return null;
  try {
    return await WebViewController().getUserAgent();
  } on Object {
    return null;
  }
});

/// نسخة الـ WebView الكبيرة (null = مش معروفة بعد / مش Android)
final webViewMajorVersionProvider =
    Provider<int?>((ref) => chromeMajorVersion(ref.watch(webViewUserAgentProvider).valueOrNull));

SharedPreferences? _prefs(Ref ref) {
  try {
    return ref.watch(sharedPreferencesProvider);
  } on Object {
    return null;
  }
}

/// التلميح انسكّر (بينحفظ عالجهاز، مش عالحساب)
class WebViewHintDismissedNotifier extends Notifier<bool> {
  @override
  bool build() => _prefs(ref)?.getBool(kWebViewHintDismissedKey) ?? false;

  Future<void> dismiss() async {
    if (state) return;
    state = true;
    await _prefs(ref)?.setBool(kWebViewHintDismissedKey, true);
  }
}

final webViewHintDismissedProvider =
    NotifierProvider<WebViewHintDismissedNotifier, bool>(WebViewHintDismissedNotifier.new);

/// نعرض التلميح؟ نسخة معروفة < [kMinWebViewMajor] وما انسكّر
final showWebViewUpdateHintProvider = Provider<bool>((ref) {
  final major = ref.watch(webViewMajorVersionProvider);
  return major != null && major < kMinWebViewMajor && !ref.watch(webViewHintDismissedProvider);
});

/// التلميح الصغير فوق الصفحة: نص + "Update" (Google Play) + إغلاق
class WebViewUpdateHint extends ConsumerWidget {
  const WebViewUpdateHint({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (!ref.watch(showWebViewUpdateHintProvider)) return const SizedBox.shrink();
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);

    Future<void> update() async {
      final messenger = ScaffoldMessenger.of(context);
      final opened = await ref.read(externalLinkLauncherProvider).openExternal(kWebViewPlayStoreUri);
      if (!opened) {
        messenger
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(l10n.webViewUpdateFailed)));
      }
    }

    return Material(
      color: Color.alphaBlend(c.infoSoft, c.raised),
      child: Padding(
        padding: EdgeInsetsDirectional.fromSTEB(gutter, AppSpacing.xxs, AppSpacing.xxs, AppSpacing.xxs),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.only(top: AppSpacing.sm),
              child: Icon(Icons.info_outline_rounded, size: AppSizes.iconMd, color: c.info),
            ),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Padding(
                    padding: const EdgeInsets.only(top: AppSpacing.sm),
                    child: Text(l10n.webViewOldHint, style: text.bodySmall!.copyWith(color: c.fg)),
                  ),
                  TextButton(
                    onPressed: update,
                    style: TextButton.styleFrom(
                      minimumSize: const Size(AppSizes.minTap, AppSizes.minTap),
                      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs),
                    ),
                    child: Text(l10n.webViewUpdate),
                  ),
                ],
              ),
            ),
            IconButton(
              tooltip: l10n.webViewHintDismiss,
              constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
              icon: Icon(Icons.close_rounded, size: AppSizes.iconMd, color: c.fg2),
              onPressed: () => ref.read(webViewHintDismissedProvider.notifier).dismiss(),
            ),
          ],
        ),
      ),
    );
  }
}
