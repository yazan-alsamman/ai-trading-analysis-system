import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/links/external_link_launcher.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/web/web_view_health.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../models/news_models.dart';
import '../view_models/news_view_models.dart';
import '../widgets/reader_web_page.dart';

/// N1: قارئ المقال الأصلي جوّا التطبيق (webview_flutter ورا [ReaderWebPage]).
///
/// - شاشة كاملة على الجذر (بدون شريط سفلي)، من "Open original" بصفحة الخبر.
/// - الرأس تبعنا: سهم رجوع (بيسكّر القارئ دايمًا)، عنوان الخبر (بيلتفّ، ما
///   بينقطع)، و"Open in browser" (url_launcher، المتصفح الخارجي).
/// - Back تبع النظام: لورا بتاريخ الصفحة إذا في، غير هيك بيسكّر.
/// - شريط تقدّم رفيع. الصفحة ما خلصت بـ [loadTimeout] أو فشلت (شبكة، HTTP على
///   المستند) → حالة خطأ فوق الصفحة: رسالة + "Try again" + "Open in browser".
///   ولا مرة شاشة بيضا بدون شي. بدون اتصال قبل الفتح → رسالة الـ offline،
///   وما بينحمّل شي (بيبلّش لحاله لما يرجع الاتصال).
/// - الرابط = رابط الخادم كما هو (http/https بس، [NewsArticle.originalUri]).
class ArticleReaderScreen extends ConsumerStatefulWidget {
  const ArticleReaderScreen({super.key, required this.articleId});

  final String articleId;

  /// الصفحة الرئيسية لازم تخلص خلال هالمدة، غير هيك حالة الخطأ
  static const Duration loadTimeout = Duration(seconds: 20);

  @override
  ConsumerState<ArticleReaderScreen> createState() => _ArticleReaderScreenState();
}

enum _ReaderError {
  /// ما خلصت بالوقت (إذا خلصت بعدين، الخطأ بيروح)
  timeout,

  /// المستند نفسه فشل
  failed,

  /// AUD1a: شهادة / TLS (غالبًا تاريخ الجهاز غلط)
  certificate,
}

class _ArticleReaderScreenState extends ConsumerState<ArticleReaderScreen> {
  ReaderWebPage? _page;
  Uri? _uri;
  bool _offline = false;
  bool _loading = false;
  double _progress = 0;
  _ReaderError? _error;
  Timer? _timer;

  /// أول build صار (قبله ما في setState: الحقول بتنقرا بالـ build)
  bool _built = false;
  late final ProviderSubscription<AsyncValue<NewsArticle?>> _articleSub;
  late final ProviderSubscription<NetworkStatus> _networkSub;

  @override
  void initState() {
    super.initState();
    _articleSub = ref.listenManual(
      newsArticleDetailProvider(widget.articleId),
      (_, next) {
        final uri = next.valueOrNull?.originalUri;
        if (uri != null && _uri == null) _start(uri);
      },
      fireImmediately: true,
    );
    // بدون اتصال قبل الفتح: أول ما يرجع، الصفحة بتبلّش
    _networkSub = ref.listenManual<NetworkStatus>(networkStatusProvider, (_, status) {
      final uri = _uri;
      if (status == NetworkStatus.online && _offline && uri != null) {
        setState(() => _offline = false);
        _open(uri);
      }
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    _articleSub.close();
    _networkSub.close();
    super.dispose();
  }

  void _start(Uri uri) {
    _uri = uri;
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      _offline = true;
      _changed();
      return;
    }
    _open(uri);
  }

  void _open(Uri uri) {
    _page ??= ref.read(readerWebPageFactoryProvider)(ReaderPageEvents(
      onPageStarted: _onPageStarted,
      onProgress: _onProgress,
      onPageFinished: _onPageFinished,
      onMainFrameError: _onMainFrameError,
    ));
    _load(uri);
  }

  void _load(Uri uri) {
    _error = null;
    _loading = true;
    _progress = 0;
    _armTimer();
    _changed();
    unawaited(_page!.load(uri).catchError((Object _) => _onMainFrameError()));
  }

  void _changed() {
    if (mounted && _built) setState(() {});
  }

  void _armTimer() {
    _timer?.cancel();
    _timer = Timer(ArticleReaderScreen.loadTimeout, () {
      _error ??= _ReaderError.timeout;
      _loading = false;
      _changed();
    });
  }

  // أحداث الصفحة ممكن توصل قبل أول build (تحميل متزامن): الحقول بتتغيّر،
  // والـ setState بس بعده ([_changed])

  void _onPageStarted(String url) {
    if (!mounted) return;
    _armTimer();
    _loading = true;
    _progress = 0;
    _changed();
  }

  void _onProgress(int progress) {
    if (!mounted || !_loading) return;
    _progress = progress.clamp(0, 100) / 100;
    _changed();
  }

  void _onPageFinished(String url) {
    if (!mounted) return;
    _timer?.cancel();
    _loading = false;
    // خلصت بعد المهلة: الصفحة منيحة، الخطأ بيروح (فشل المستند بيضل)
    if (_error == _ReaderError.timeout) _error = null;
    _changed();
  }

  void _onMainFrameError({WebLoadError kind = WebLoadError.general}) {
    if (!mounted) return;
    _timer?.cancel();
    _error = kind == WebLoadError.certificate ? _ReaderError.certificate : _ReaderError.failed;
    _loading = false;
    _changed();
  }

  /// "Try again": الصفحة الحالية إذا http/https، غير هيك رابط الخادم
  Future<void> _retry() async {
    final page = _page;
    final uri = _uri;
    if (page == null || uri == null) return;
    String? current;
    try {
      current = await page.currentUrl();
    } catch (_) {
      current = null;
    }
    if (!mounted) return;
    _load(current != null && readerAllowsUrl(current) ? Uri.parse(current) : uri);
  }

  /// سهم الرأس: بيسكّر القارئ دايمًا (مش رجوع بالصفحة)
  void _close() {
    if (!mounted) return;
    Navigator.of(context).pop();
  }

  /// Back تبع النظام: لورا بتاريخ الصفحة إذا في، غير هيك بيسكّر
  Future<void> _systemBack() async {
    final page = _page;
    if (page != null && !_offline) {
      var canGoBack = false;
      try {
        canGoBack = await page.canGoBack();
      } catch (_) {
        canGoBack = false;
      }
      if (!mounted) return;
      if (canGoBack) {
        setState(() {
          _error = null;
          _loading = true;
          _progress = 0;
        });
        _armTimer();
        await page.goBack();
        return;
      }
    }
    _close();
  }

  /// المتصفح الخارجي: الصفحة الحالية (http/https) أو رابط الخادم
  Future<void> _openInBrowser() async {
    final uri = _uri;
    if (uri == null) return;
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    String? current;
    try {
      current = await _page?.currentUrl();
    } catch (_) {
      current = null;
    }
    final target = (current != null && _error == null ? safeHttpUrl(current) : null) ?? uri;
    final opened = await ref.read(externalLinkLauncherProvider).openExternal(target);
    if (!opened) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.newsOpenOriginalFailed)));
    }
  }

  @override
  Widget build(BuildContext context) {
    _built = true;
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final detail = ref.watch(newsArticleDetailProvider(widget.articleId));
    final article = detail.valueOrNull;
    final uri = article?.originalUri;

    final Widget content;
    if (uri == null) {
      content = detail.isLoading
          ? LoadingRegion(child: Center(child: CircularProgressIndicator(color: c.fg2)))
          : Center(
              child: SingleChildScrollView(
                child: EmptyState(icon: Icons.article_outlined, title: l10n.newsNotFound),
              ),
            );
    } else if (_offline) {
      content = Center(
        child: SingleChildScrollView(
          child: EmptyState(
            icon: Icons.cloud_off_outlined,
            title: l10n.offlineBannerTitle,
            message: l10n.apiErrOffline,
          ),
        ),
      );
    } else {
      final page = _page;
      content = Stack(
        fit: StackFit.expand,
        children: [
          if (page != null) page.view(),
          if (_error != null)
            // فوق الصفحة (مش شفافة): ولا مرة أبيض بدون شي
            ColoredBox(
              color: c.canvas,
              child: _ReaderErrorState(
                certificate: _error == _ReaderError.certificate,
                onRetry: _retry,
                onOpenInBrowser: _openInBrowser,
              ),
            ),
        ],
      );
    }

    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _systemBack();
      },
      child: Scaffold(
        body: SafeArea(
          bottom: false,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _ReaderHeader(
                title: article?.title ?? '',
                onBack: _close,
                onOpenInBrowser: uri == null ? null : _openInBrowser,
              ),
              // شريط تقدّم رفيع وقت التحميل (المكان محجوز: الصفحة ما بتنطّ)
              SizedBox(
                height: 2,
                child: _loading && _error == null && !_offline
                    ? Semantics(
                        label: l10n.readerLoadingPage,
                        liveRegion: true,
                        child: LinearProgressIndicator(
                          value: _progress > 0 ? _progress : null,
                          minHeight: 2,
                          color: c.accent,
                          backgroundColor: Colors.transparent,
                        ),
                      )
                    : null,
              ),
              Divider(height: 1, thickness: 1, color: c.hairline),
              if (uri != null && !_offline) const WebViewUpdateHint(),
              Expanded(child: content),
            ],
          ),
        ),
      ),
    );
  }
}

/// الرأس: رجوع (بيسكّر القارئ) · العنوان (بيلتفّ) · فتح بالمتصفح
class _ReaderHeader extends StatelessWidget {
  const _ReaderHeader({required this.title, required this.onBack, required this.onOpenInBrowser});

  final String title;
  final VoidCallback onBack;
  final VoidCallback? onOpenInBrowser;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    const target = BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap);
    return Padding(
      padding: EdgeInsetsDirectional.fromSTEB(gutter - AppSpacing.sm, AppSpacing.xxs, gutter - AppSpacing.sm, AppSpacing.xxs),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          IconButton(
            tooltip: l10n.readerBack,
            constraints: target,
            color: c.fg,
            icon: const BackButtonIcon(),
            onPressed: onBack,
          ),
          const SizedBox(width: AppSpacing.xxs),
          Expanded(
            child: Padding(
              // العنوان بمحاذاة وسط الأيقونة بأول سطر
              padding: const EdgeInsets.symmetric(vertical: AppSpacing.sm),
              child: Semantics(
                header: true,
                child: Text(title, style: context.textTheme.titleMedium),
              ),
            ),
          ),
          const SizedBox(width: AppSpacing.xxs),
          Semantics(
            hint: l10n.readerOpenInBrowserHint,
            child: IconButton(
              tooltip: l10n.readerOpenInBrowser,
              constraints: target,
              icon: Icon(Icons.open_in_browser_rounded, color: c.fg2),
              onPressed: onOpenInBrowser,
            ),
          ),
        ],
      ),
    );
  }
}

/// الصفحة ما انحمّلت: ليش + "Try again" + "Open in browser"
class _ReaderErrorState extends StatelessWidget {
  const _ReaderErrorState({required this.certificate, required this.onRetry, required this.onOpenInBrowser});

  /// AUD1a: خطأ شهادة → عنوان + "Check your phone's date and time"
  final bool certificate;
  final VoidCallback onRetry;
  final VoidCallback onOpenInBrowser;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(AppSpacing.xl),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 480),
          child: Semantics(
            container: true,
            liveRegion: true,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Icon(Icons.error_outline_rounded, size: AppSpacing.xxxl, color: c.danger),
                const SizedBox(height: AppSpacing.md),
                Semantics(
                  header: true,
                  child: Text(
                    certificate ? l10n.secureConnectionFailedTitle : l10n.readerErrorTitle,
                    style: text.titleMedium,
                    textAlign: TextAlign.center,
                  ),
                ),
                const SizedBox(height: AppSpacing.xs),
                Text(
                  certificate ? l10n.checkDeviceDateTimeHint : l10n.readerErrorBody,
                  style: text.bodyMedium,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: AppSpacing.lg),
                AppButton.secondary(
                  label: l10n.tryAgain,
                  icon: Icons.refresh_rounded,
                  expand: true,
                  onPressed: onRetry,
                ),
                const SizedBox(height: AppSpacing.sm),
                AppButton.ghost(
                  label: l10n.readerOpenInBrowser,
                  icon: Icons.open_in_browser_rounded,
                  expand: true,
                  onPressed: onOpenInBrowser,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
