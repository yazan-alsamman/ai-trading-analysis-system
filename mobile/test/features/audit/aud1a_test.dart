// AUD1a: أول جزء خفيف من المراجعة النهائية.
// (A) وصف صف Settings بالبروفايل، (B) خطأ الشهادة → "Check your phone's date
// and time"، (C) تلميح WebView قديم، (D) ردود أكتر من 20 بصفحات.

import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:webview_flutter/webview_flutter.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/links/external_link_launcher.dart';
import 'package:trading_app/core/network/api_error_text.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/secure_connection.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/web/web_view_health.dart';
import 'package:trading_app/features/comments/models/comment.dart';
import 'package:trading_app/features/comments/widgets/comments_sheet.dart';
import 'package:trading_app/features/community/data/expert_subscriptions_repository.dart';
import 'package:trading_app/features/community/data/posts_repository.dart';
import 'package:trading_app/features/community/views/checkout_screen.dart';
import 'package:trading_app/features/community/widgets/checkout_web_page.dart';
import 'package:trading_app/features/news/views/article_reader_screen.dart';
import 'package:trading_app/features/news/widgets/reader_web_page.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_checkout_web_page.dart';
import '../../helpers/fake_experts.dart';
import '../../helpers/fake_reader_web_page.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

final class _Launcher implements ExternalLinkLauncher {
  final opened = <Uri>[];

  @override
  Future<bool> openExternal(Uri uri) async {
    opened.add(uri);
    return true;
  }
}

const _oldUa = 'Mozilla/5.0 (Linux; Android 9; INE-LX1 Build/HUAWEIINE-LX1; wv) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Version/4.0 Chrome/91.0.4472.114 Mobile Safari/537.36';
const _newUa = 'Mozilla/5.0 (Linux; Android 14; wv) AppleWebKit/537.36 (KHTML, like Gecko) '
    'Version/4.0 Chrome/131.0.6778.135 Mobile Safari/537.36';

Future<FakeCheckoutPages> _pumpCheckout(
  WidgetTester tester, {
  String locale = 'en',
  String theme = 'light',
  String? userAgent,
  _Launcher? launcher,
  Map<String, Object> prefs = const {},
}) async {
  final pages = FakeCheckoutPages()..autoFinish = false;
  usePhoneSize(tester);
  await tester.pumpWidget(await testScope(
    TestApp(
      home: CheckoutScreen(
        session: CheckoutSession(
          id: 'chk-1',
          uri: Uri.parse('https://$kTestCheckoutHost/api/v1/pay/demo/chk-1'),
          expiresAt: kTestNow.add(const Duration(minutes: 30)),
        ),
        planName: 'Pro',
        now: () => kTestNow,
      ),
    ),
    locale: locale,
    prefs: {themeModeStorageKey: theme, ...prefs},
    overrides: [
      checkoutWebPageFactoryProvider.overrideWithValue(pages.create),
      if (userAgent != null) webViewUserAgentProvider.overrideWith((ref) async => userAgent),
      if (launcher != null) externalLinkLauncherProvider.overrideWithValue(launcher),
    ],
  ));
  await tester.pump();
  await tester.pump();
  return pages;
}

Future<void> _scale(WidgetTester tester, double factor) async {
  tester.platformDispatcher.textScaleFactorTestValue = factor;
  addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
  await tester.pump();
}

// ── (D) خادم تعليقات منشور: رئيسي واحد مع 20 رد inline + 3 كمان ──

Map<String, Object?> _row(String id, {String? parentId, required int minute}) => {
      'id': id,
      'post_id': 'post-1',
      'parent_id': parentId,
      'author': {'id': 'author-$id', 'display_name': 'Trader $id', 'role': 'trader'},
      'body': 'Body $id',
      'status': 'published',
      'created_at': kTestNow.subtract(const Duration(hours: 2)).add(Duration(minutes: minute)).toUtc().toIso8601String(),
      'edited_at': null,
      'can_edit': false,
    };

final class _RepliesServer {
  _RepliesServer({this.failReplies = false}) {
    adapter = FakeApiAdapter(_handle);
  }

  static const replyTotal = 23;
  bool failReplies;
  late final FakeApiAdapter adapter;

  List<RequestOptions> get replyRequests =>
      [for (final r in adapter.to('/posts/post-1/comments')) if (r.queryParameters.containsKey('parent_id')) r];

  List<Map<String, Object?>> get _replies =>
      [for (var i = 1; i <= replyTotal; i++) _row('r$i', parentId: 'top-1', minute: i)];

  FakeReply _handle(RequestOptions o) {
    if (!o.uri.path.endsWith('/posts/post-1/comments')) return const FakeReply(404, {'detail': 'Not found'});
    final parent = o.queryParameters['parent_id'];
    if (parent != null) {
      if (failReplies) return const FakeReply(500, {'detail': 'boom'});
      final offset = int.parse('${o.queryParameters['offset']}');
      final limit = int.parse('${o.queryParameters['limit']}');
      return FakeReply(200, {
        'items': _replies.skip(offset).take(limit).toList(),
        'total': replyTotal,
        'limit': limit,
        'offset': offset,
      });
    }
    return FakeReply(200, {
      'items': [
        {
          ..._row('top-1', minute: 0),
          'replies': _replies.take(20).toList(),
          'replies_count': replyTotal,
          'more_replies': replyTotal > 20,
        },
      ],
      'total': 1,
      'limit': 50,
      'offset': 0,
    });
  }
}

Future<_RepliesServer> _pumpComments(WidgetTester tester, {String locale = 'en', _RepliesServer? server}) async {
  final s = server ?? _RepliesServer();
  usePhoneSize(tester, height: 1400);
  await tester.pumpWidget(await testScope(
    TestApp(
      home: Builder(
        builder: (context) => Scaffold(
          body: Center(
            child: TextButton(
              onPressed: () => showCommentsSheet(context, thread: (target: CommentTarget.post, id: 'post-1')),
              child: const Text('open comments'),
            ),
          ),
        ),
      ),
    ),
    locale: locale,
    overrides: [
      postsRepositoryProvider.overrideWith((ref) => ApiPostsRepository(fakeApiClient(s.adapter), currentUserId: 'me')),
    ],
  ));
  await tester.pumpAndSettle();
  await tester.tap(find.text('open comments'));
  await tester.pumpAndSettle();
  return s;
}

Future<void> _scrollTo(WidgetTester tester, Finder target) async {
  // القائمة تبع الـ sheet (مش Scrollable خانة الكتابة)
  final list = find.descendant(of: find.byType(ListView).last, matching: find.byType(Scrollable)).first;
  await tester.scrollUntilVisible(target, 300, scrollable: list);
  await tester.pumpAndSettle();
}

void main() {
  group('(A) Profile → Settings row subtitle', () {
    test('lists only what Settings holds now: appearance, language, low data mode (EN + AR)', () {
      expect(_en.settingsSubtitle, 'Appearance, language, low data mode');
      expect(_ar.settingsSubtitle, 'المظهر، اللغة، وضع البيانات المنخفضة');
      for (final text in [_en.settingsSubtitle.toLowerCase(), _ar.settingsSubtitle]) {
        expect(text, isNot(contains('risk')));
        expect(text, isNot(contains('notification')));
        expect(text, isNot(contains('المخاطرة')));
        expect(text, isNot(contains('الإشعارات')));
      }
    });

    testWidgets('the Profile row shows the new subtitle', (tester) async {
      usePhoneSize(tester, height: 2400);
      await tester.pumpWidget(await testScope(const TestApp(initialRoute: AppRoutes.profile)));
      await settleMocks(tester);
      expect(find.text('Appearance, language, low data mode'), findsOneWidget);
      expect(find.textContaining('risk limits'), findsNothing);
    });
  });

  group('(B) certificate error → "Check your phone\'s date and time"', () {
    test('Dio TLS failures map to ApiErrorKind.certificate (not offline, no URL in the message)', () {
      final options = RequestOptions(path: '/market/instruments', baseUrl: 'https://triad.blog/api/v1');
      final handshake = ApiException.fromDio(DioException(
        requestOptions: options,
        error: const HandshakeException('Handshake error in client', OSError('CERTIFICATE_VERIFY_FAILED: certificate has expired')),
      ));
      expect(handshake.kind, ApiErrorKind.certificate);
      expect(handshake.isOffline, isFalse, reason: 'a wrong clock is not "offline": Try again must stay possible');
      expect(handshake.message, isNull);
      final connection = ApiException.fromDio(DioException.connectionError(
        requestOptions: options,
        reason: 'x',
        error: const HandshakeException('Handshake error'),
      ));
      expect(connection.kind, ApiErrorKind.certificate);
      final bad = ApiException.fromDio(DioException.badCertificate(requestOptions: options));
      expect(bad.kind, ApiErrorKind.certificate);
      expect(bad.message, isNull);
      // ما زال "غير متصل" لما ما في وصول
      final socket = ApiException.fromDio(DioException.connectionError(
        requestOptions: options,
        reason: 'x',
        error: const SocketException('Failed host lookup'),
      ));
      expect(socket.kind, ApiErrorKind.network);
    });

    test('the user text carries the date-and-time hint (EN + AR)', () {
      const error = ApiException(ApiErrorKind.certificate);
      expect(apiErrorText(_en, error), 'Couldn’t connect securely. Check your phone’s date and time, then try again.');
      expect(apiErrorText(_ar, error), 'تعذّر الاتصال الآمن. يُرجى التحقق من تاريخ ووقت هاتفك، ثم المحاولة مرة أخرى.');
    });

    test('the interceptor raises the flag on a TLS failure and clears it on the next server answer', () async {
      var fail = true;
      final adapter = FakeApiAdapter((o) => fail
          ? FakeReply.fail((o) => DioException.badCertificate(requestOptions: o))
          : const FakeReply(200, {'ok': true}));
      final client = fakeApiClient(adapter);
      final reports = <bool>[];
      client.dio.interceptors.add(SecureConnectionInterceptor(reports.add));
      await expectLater(
        client.get<Object?>('/x', decode: (j) => j),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.certificate)),
      );
      expect(reports, [true]);
      fail = false;
      await client.get<Object?>('/x', decode: (j) => j);
      expect(reports, [true, false]);
      final source = File('lib/core/network/secure_connection.dart').readAsStringSync() +
          File('lib/core/network/api_client.dart').readAsStringSync();
      expect(source, isNot(contains('badCertificateCallback')), reason: 'TLS is never weakened');
    });

    testWidgets('shell banner: the hint + Try again while the flag is up, gone after Try again (AR, dark, 2.0)',
        (tester) async {
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.home),
        locale: 'ar',
        prefs: {themeModeStorageKey: 'dark'},
      ));
      await settleMocks(tester);
      await _scale(tester, 2);
      final container = ProviderScope.containerOf(tester.element(find.byType(TestApp)));
      expect(find.text(_ar.tryAgain), findsNothing);
      container.read(secureConnectionProblemProvider.notifier).report(true);
      await tester.pumpAndSettle();
      expect(find.textContaining(_ar.checkDeviceDateTimeHint), findsOneWidget);
      final retry = find.widgetWithText(TextButton, _ar.tryAgain);
      expect(tester.getSize(retry).height, greaterThanOrEqualTo(48));
      expect(tester.takeException(), isNull);
      await tester.tap(retry);
      await tester.pumpAndSettle();
      expect(container.read(secureConnectionProblemProvider), isFalse);
      expect(find.textContaining(_ar.checkDeviceDateTimeHint), findsNothing);
    });

    testWidgets('checkout: an SSL error shows the hint + Try again (a fresh load); a normal error keeps its text',
        (tester) async {
      final pages = await _pumpCheckout(tester);
      pages.single.failMainFrame(kind: WebLoadError.certificate);
      await tester.pump();
      expect(find.text('Couldn’t connect securely'), findsOneWidget);
      expect(find.text('Check your phone’s date and time, then try again.'), findsOneWidget);
      expect(find.text('Try again'), findsOneWidget);
      await tester.tap(find.text('Try again'));
      await tester.pump();
      expect(pages.single.loads, hasLength(2));
      expect(find.text('Couldn’t connect securely'), findsNothing);
      pages.single.failMainFrame();
      await tester.pump();
      expect(find.text('The payment page didn’t load'), findsOneWidget);
      expect(find.text('Couldn’t connect securely'), findsNothing);
    });

    testWidgets('news reader: an SSL error shows the hint in Arabic at text scale 2.0 (dark)', (tester) async {
      final pages = FakeReaderPages();
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(home: ArticleReaderScreen(articleId: 'gold-prices-steady')),
        locale: 'ar',
        prefs: {themeModeStorageKey: 'dark'},
        overrides: [readerWebPageFactoryProvider.overrideWithValue(pages.create)],
      ));
      await settleMocks(tester);
      await _scale(tester, 2);
      pages.single.failMainFrame(kind: WebLoadError.certificate);
      await tester.pump();
      expect(find.text(_ar.secureConnectionFailedTitle), findsOneWidget);
      expect(find.text(_ar.checkDeviceDateTimeHint), findsOneWidget);
      expect(find.text(_ar.tryAgain), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    test('the real pages never accept a bad certificate and send it as a certificate error', () {
      for (final path in [
        'lib/features/community/widgets/checkout_web_page.dart',
        'lib/features/news/widgets/reader_web_page.dart',
      ]) {
        final source = File(path).readAsStringSync();
        expect(source, isNot(contains('error.proceed()')), reason: path);
        final ssl = source.substring(source.indexOf('onSslAuthError:'));
        expect(ssl.substring(0, ssl.indexOf('},')), contains('WebLoadError.certificate'), reason: path);
      }
      expect(
        isCertificateWebError(const WebResourceError(errorCode: -201, description: 'net::ERR_CERT_DATE_INVALID')),
        isTrue,
      );
      expect(
        isCertificateWebError(const WebResourceError(
          errorCode: -11,
          description: 'x',
          errorType: WebResourceErrorType.failedSslHandshake,
        )),
        isTrue,
      );
      expect(
        isCertificateWebError(const WebResourceError(errorCode: -2, description: 'net::ERR_NAME_NOT_RESOLVED')),
        isFalse,
      );
    });
  });

  group('(C) old Android System WebView hint', () {
    test('reads the major version from "Chrome/NN"', () {
      expect(chromeMajorVersion(_oldUa), 91);
      expect(chromeMajorVersion(_newUa), 131);
      expect(chromeMajorVersion('Mozilla/5.0 (iPhone) AppleWebKit Safari'), isNull);
      expect(chromeMajorVersion(null), isNull);
      expect(kMinWebViewMajor, 100);
      expect(kWebViewPlayStoreUri.toString(), 'https://play.google.com/store/apps/details?id=com.google.android.webview');
    });

    testWidgets('below 100: the hint shows; Update opens Google Play (external); Dismiss is remembered',
        (tester) async {
      final launcher = _Launcher();
      await _pumpCheckout(tester, userAgent: _oldUa, launcher: launcher);
      await tester.pump();
      expect(find.text(_en.webViewOldHint), findsOneWidget);
      final update = find.widgetWithText(TextButton, 'Update');
      expect(tester.getSize(update).height, greaterThanOrEqualTo(48));
      await tester.tap(update);
      await tester.pump();
      expect(launcher.opened, [kWebViewPlayStoreUri]);
      await tester.tap(find.byTooltip('Dismiss'));
      await tester.pump();
      expect(find.text(_en.webViewOldHint), findsNothing);
      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getBool(kWebViewHintDismissedKey), isTrue);
      // فتحة تانية (القيمة محفوظة): ما بيرجع
      await tester.pumpWidget(const SizedBox());
      await _pumpCheckout(tester, userAgent: _oldUa, prefs: {kWebViewHintDismissedKey: true});
      await tester.pump();
      expect(find.text(_en.webViewOldHint), findsNothing);
    });

    testWidgets('100 or newer, or unknown: no hint', (tester) async {
      await _pumpCheckout(tester, userAgent: _newUa);
      await tester.pump();
      expect(find.text(_en.webViewOldHint), findsNothing);
      await tester.pumpWidget(const SizedBox());
      await _pumpCheckout(tester);
      await tester.pump();
      expect(find.text(_en.webViewOldHint), findsNothing);
    });

    testWidgets('news reader: Arabic, dark, text scale 2.0 without overflow', (tester) async {
      final pages = FakeReaderPages();
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(home: ArticleReaderScreen(articleId: 'gold-prices-steady')),
        locale: 'ar',
        prefs: {themeModeStorageKey: 'dark'},
        overrides: [
          readerWebPageFactoryProvider.overrideWithValue(pages.create),
          webViewUserAgentProvider.overrideWith((ref) async => _oldUa),
        ],
      ));
      await settleMocks(tester);
      await _scale(tester, 2);
      expect(find.text(_ar.webViewOldHint), findsOneWidget);
      expect(find.byTooltip(_ar.webViewHintDismiss), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });

  group('(D) more than 20 replies: paging with "Show more replies"', () {
    test('a thread page marks a comment whose replies did not all come (offset = inline count)', () {
      final page = parsePostThreadsPage(
        {
          'items': [
            {..._row('top-1', minute: 0), 'replies': [for (var i = 1; i <= 20; i++) _row('r$i', parentId: 'top-1', minute: i)], 'replies_count': 23, 'more_replies': true},
            {..._row('top-2', minute: 30), 'replies': [_row('x1', parentId: 'top-2', minute: 31)], 'replies_count': 1, 'more_replies': false},
          ],
          'total': 2,
          'limit': 50,
          'offset': 0,
        },
        requestedOffset: 0,
      );
      expect(page.moreReplies, {'top-1': 20});
      expect(page.items, hasLength(23));
      final replies = parsePostRepliesPage(
        {'items': [_row('r21', parentId: 'top-1', minute: 21)], 'total': 23, 'limit': 1, 'offset': 20},
        parentId: 'top-1',
        requestedOffset: 20,
      );
      expect(replies.items.single.parentId, 'top-1');
      expect(replies.hasMore, isTrue);
      expect(replies.nextOffset, 21);
    });

    testWidgets('Show more replies loads the rest (parent_id + limit + offset), keeps the look, then hides',
        (tester) async {
      final server = await _pumpComments(tester);
      expect(find.text('Body r21'), findsNothing);
      // ما في رقم بالعنوان طول ما في ردود ناقصة
      expect(find.text('Comments'), findsOneWidget);
      final more = find.text('Show more replies');
      await _scrollTo(tester, more);
      await tester.tap(more);
      await tester.pumpAndSettle();
      final request = server.replyRequests.single;
      expect(request.queryParameters, {'parent_id': 'top-1', 'limit': 50, 'offset': 20});
      await _scrollTo(tester, find.text('Body r23'));
      expect(find.text('Body r21'), findsOneWidget);
      expect(find.text('Show more replies'), findsNothing);
      // الردود بنفس إزاحة الردود الأولى
      expect(tester.getTopLeft(find.text('Body r23')).dx, tester.getTopLeft(find.text('Body r20')).dx);
    });

    testWidgets('a failed page keeps the button and says why (Arabic)', (tester) async {
      await _pumpComments(tester, locale: 'ar', server: _RepliesServer(failReplies: true));
      final more = find.text(_ar.commentsShowMoreReplies);
      await _scrollTo(tester, more);
      await tester.tap(more);
      await tester.pumpAndSettle();
      expect(find.byType(SnackBar), findsOneWidget);
      expect(find.text(_ar.commentsShowMoreReplies), findsOneWidget);
      expect(find.text('Body r21'), findsNothing);
    });
  });
}
