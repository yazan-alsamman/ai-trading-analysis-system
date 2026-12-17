import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/web/web_view_health.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../data/expert_subscriptions_repository.dart';
import '../widgets/checkout_web_page.dart';

/// بيفتح صفحة الدفع على الجذر (شاشة كاملة، بدون شريط سفلي) وبيرجّع كيف خلصت.
/// الحالة نفسها بعدين من `GET /me/subscriptions` بس.
Future<CheckoutOutcome> openCheckoutScreen(
  BuildContext context, {
  required CheckoutSession session,
  required String planName,
}) async {
  final outcome = await Navigator.of(context, rootNavigator: true).push<CheckoutOutcome>(
    MaterialPageRoute(
      fullscreenDialog: true,
      // بدون الرابط بالاسم (ما بينطبع ولا بينسجّل)
      settings: const RouteSettings(name: 'checkout'),
      builder: (_) => CheckoutScreen(session: session, planName: planName),
    ),
  );
  return outcome ?? CheckoutOutcome.closed;
}

/// R8: صفحة الدفع تبع الخادم بـ WebView ([CheckoutWebPage]).
///
/// - الرأس: إغلاق (X) + اسم الخطة (بيلتفّ). شريط تقدّم رفيع.
/// - الصفحة ما خلصت بـ [loadTimeout] أو فشلت → حالة خطأ فوقها + "Try again" + "Close".
/// - R8b: "خلصت" على صفحة فاضية / host ممنوع، أو تنقّل رئيسي انمنع قبل ما تخلص
///   (redirect لبرّا) → نفس حالة الخطأ: ما في صفحة بيضا بلا شي أبدًا.
///   بدون اتصال قبل الفتح → رسالة، وبتبلّش لحالها لما يرجع الاتصال.
/// - رابط النتيجة → بتتسكّر بالنتيجة؛ إغلاق / Back → [CheckoutOutcome.closed]؛
///   `expires_at` مرق → [CheckoutOutcome.expired].
class CheckoutScreen extends ConsumerStatefulWidget {
  const CheckoutScreen({super.key, required this.session, required this.planName, this.now = DateTime.now});

  final CheckoutSession session;
  final String planName;

  /// ساعة (الاختبارات)
  final DateTime Function() now;

  static const Duration loadTimeout = Duration(seconds: 20);

  @override
  ConsumerState<CheckoutScreen> createState() => _CheckoutScreenState();
}

class _CheckoutScreenState extends ConsumerState<CheckoutScreen> {
  CheckoutWebPage? _page;
  late final CheckoutNavigationPolicy _policy =
      CheckoutNavigationPolicy(start: widget.session.uri, checkoutId: widget.session.id);
  bool _offline = false;
  bool _loading = false;
  bool _error = false;

  /// AUD1a: الخطأ سببه الشهادة / TLS (تلميح تاريخ ووقت الجهاز)
  bool _certificateError = false;
  double _progress = 0;
  bool _closed = false;
  Timer? _timeout;
  Timer? _expiry;
  bool _built = false;
  late final ProviderSubscription<NetworkStatus> _networkSub;

  @override
  void initState() {
    super.initState();
    _networkSub = ref.listenManual<NetworkStatus>(networkStatusProvider, (_, status) {
      if (status == NetworkStatus.online && _offline) {
        _offline = false;
        _open();
      }
    });
    final left = widget.session.expiresAt.difference(widget.now());
    if (left <= Duration.zero) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _close(CheckoutOutcome.expired));
      return;
    }
    _expiry = Timer(left, () => _close(CheckoutOutcome.expired));
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      _offline = true;
    } else {
      _open();
    }
  }

  @override
  void dispose() {
    _timeout?.cancel();
    _expiry?.cancel();
    _networkSub.close();
    super.dispose();
  }

  void _open() {
    _page ??= ref.read(checkoutWebPageFactoryProvider)(
      _policy,
      CheckoutPageEvents(
        onPageStarted: _onPageStarted,
        onProgress: _onProgress,
        onPageFinished: _onPageFinished,
        onMainFrameError: _onMainFrameError,
        onNavigationBlocked: _onNavigationBlocked,
        onFinished: _close,
      ),
    );
    _load();
  }

  void _load() {
    _error = false;
    _certificateError = false;
    _loading = true;
    _progress = 0;
    _armTimeout();
    _changed();
    unawaited(_page!.load(widget.session.uri).catchError((Object _) => _onMainFrameError()));
  }

  void _changed() {
    if (mounted && _built) setState(() {});
  }

  void _armTimeout() {
    _timeout?.cancel();
    _timeout = Timer(CheckoutScreen.loadTimeout, () {
      _error = true;
      _loading = false;
      _changed();
    });
  }

  void _onPageStarted() {
    // R8c: بعد الخطأ ما في رجعة غير "Try again" (تحميل جديد) أو إغلاق
    if (!mounted || _closed || _error) return;
    _armTimeout();
    _loading = true;
    _progress = 0;
    _changed();
  }

  void _onProgress(int progress) {
    if (!mounted || !_loading) return;
    _progress = progress.clamp(0, 100) / 100;
    _changed();
  }

  void _onPageFinished(String? url) {
    // R8c: الـ WebView بيبعت "خلصت" لصفحة الخطأ نفسها (نفس الرابط) بعد خطأ SSL /
    // شبكة. هيدا مش نجاح: الخطأ بيضل (وإلا صفحة بيضا بلا شي).
    if (!mounted || _closed || _error) return;
    // صفحة فاضية أو برّا صفحة الدفع: مش "خلصت"، خطأ (مش أبيض بلا شي)
    if (!_policy.showsCheckout(url)) {
      _onMainFrameError();
      return;
    }
    _timeout?.cancel();
    _loading = false;
    _error = false;
    _changed();
  }

  void _onMainFrameError({WebLoadError kind = WebLoadError.general}) {
    if (!mounted || _closed) return;
    _timeout?.cancel();
    // خطأ الشهادة بيضل هو السبب حتى لو إجا بعده "خطأ" عادي لنفس التحميل
    if (kind == WebLoadError.certificate) _certificateError = true;
    _error = true;
    _loading = false;
    _changed();
  }

  /// تنقّل لبرّا انمنع: قبل ما تخلص الصفحة = ما رح يجي شي (redirect) → خطأ؛
  /// بعدها (رابط بالصفحة) = الصفحة بتضل متل ما هي
  void _onNavigationBlocked() {
    if (!mounted || _closed || !_loading) return;
    _onMainFrameError();
  }

  /// مرة وحدة بس (نتيجة + إغلاق بنفس الوقت = وحدة)
  void _close(CheckoutOutcome outcome) {
    if (_closed || !mounted) return;
    _closed = true;
    _timeout?.cancel();
    _expiry?.cancel();
    Navigator.of(context).pop(outcome);
  }

  @override
  Widget build(BuildContext context) {
    _built = true;
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;

    final Widget content;
    if (_offline) {
      content = Center(
        child: SingleChildScrollView(
          child: EmptyState(
            icon: Icons.cloud_off_outlined,
            title: l10n.offlineBannerTitle,
            message: l10n.checkoutOffline,
          ),
        ),
      );
    } else {
      final page = _page;
      content = Stack(
        fit: StackFit.expand,
        children: [
          if (page != null) page.view(),
          if (_error)
            ColoredBox(
              color: c.canvas,
              child: _CheckoutErrorState(
                certificate: _certificateError,
                onRetry: _load,
                onClose: () => _close(CheckoutOutcome.closed),
              ),
            ),
        ],
      );
    }

    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _close(CheckoutOutcome.closed);
      },
      child: Scaffold(
        body: SafeArea(
          bottom: false,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _CheckoutHeader(planName: widget.planName, onClose: () => _close(CheckoutOutcome.closed)),
              SizedBox(
                height: 2,
                child: _loading && !_error && !_offline
                    ? Semantics(
                        label: l10n.checkoutLoading,
                        liveRegion: true,
                        child: LinearProgressIndicator(
                          // أول الطريق (< 10 %) متحرّك: شريط ظاهر مش نقطة
                          value: _progress >= 0.1 ? _progress : null,
                          minHeight: 2,
                          color: c.accent,
                          backgroundColor: Colors.transparent,
                        ),
                      )
                    : null,
              ),
              Divider(height: 1, thickness: 1, color: c.hairline),
              if (!_offline) const WebViewUpdateHint(),
              Expanded(child: content),
            ],
          ),
        ),
      ),
    );
  }
}

/// الرأس: إغلاق · "Payment" + اسم الخطة (بيلتفّوا، ما بينقطعوا)
class _CheckoutHeader extends StatelessWidget {
  const _CheckoutHeader({required this.planName, required this.onClose});

  final String planName;
  final VoidCallback onClose;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);
    return Padding(
      padding: EdgeInsetsDirectional.fromSTEB(gutter - AppSpacing.sm, AppSpacing.xxs, gutter, AppSpacing.xxs),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          IconButton(
            tooltip: l10n.checkoutClose,
            constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
            color: c.fg,
            icon: const Icon(Icons.close_rounded),
            onPressed: onClose,
          ),
          const SizedBox(width: AppSpacing.xxs),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: AppSpacing.xs),
              child: Semantics(
                header: true,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(l10n.checkoutTitle, style: text.titleMedium),
                    Text(planName, style: text.bodySmall!.copyWith(color: c.fg2)),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// الصفحة ما انحمّلت: ليش + "Try again" + "Close" (ما انسحب شي)
class _CheckoutErrorState extends StatelessWidget {
  const _CheckoutErrorState({required this.certificate, required this.onRetry, required this.onClose});

  /// AUD1a: خطأ شهادة → عنوان + "Check your phone's date and time"
  final bool certificate;
  final VoidCallback onRetry;
  final VoidCallback onClose;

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
                    certificate ? l10n.secureConnectionFailedTitle : l10n.checkoutErrorTitle,
                    style: text.titleMedium,
                    textAlign: TextAlign.center,
                  ),
                ),
                const SizedBox(height: AppSpacing.xs),
                Text(
                  certificate ? l10n.checkDeviceDateTimeHint : l10n.checkoutErrorBody,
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
                const SizedBox(height: AppSpacing.xs),
                AppButton.ghost(label: l10n.checkoutClose, expand: true, onPressed: onClose),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
