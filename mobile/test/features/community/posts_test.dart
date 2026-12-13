// اختبارات Community → Posts (R6b: المنشورات من الخادم دايمًا؛ هون على
// FakePostsRepository بشكل الخادم بالزبط): الـ mapper، القائمة (شارة Analyst /
// Expert بس)، "New post" (حدّ الأحرف، الأدوات الحقيقية بس، معطّل وهو فاضي، بدون
// اتصال)، الإعجاب المتفائل مع الرجوع، التعليقات بنفس sheet الأخبار، حذف منشورك
// مع Undo مأجّل، البلاغ، حالة بدون اتصال، سباق الضغطة المزدوجة، والعربي بخط كبير.

import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_illustration.dart';
import 'package:trading_app/core/widgets/source_tag.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/community/data/posts_repository.dart';
import 'package:trading_app/features/community/models/post.dart';
import 'package:trading_app/features/community/view_models/posts_view_model.dart';
import 'package:trading_app/features/community/views/community_screen.dart';
import 'package:trading_app/features/community/widgets/author_role_badge.dart';
import 'package:trading_app/features/community/widgets/post_card.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/fake_posts_repository.dart';
import '../../helpers/test_app.dart';

Future<ProviderContainer> openPosts(
  WidgetTester tester, {
  String locale = 'en',
  String theme = 'light',
  double height = 812,
  FakePostsRepository? repo,
  List<Override> overrides = const [],
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: CommunityScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      if (repo != null) postsRepositoryProvider.overrideWithValue(repo),
      ...overrides,
    ],
  ));
  await settleMocks(tester);
  await tester.tap(find.text(locale == 'en' ? 'Posts' : 'المنشورات'));
  await tester.pumpAndSettle();
  return ProviderScope.containerOf(tester.element(find.byType(CommunityScreen)));
}

Finder get sheetField => find.descendant(of: find.byType(BottomSheet), matching: find.byType(TextField));
Finder get postButton => find.widgetWithText(FilledButton, 'Post');

List<Post> feedOf(ProviderContainer c) => c.read(postsViewModelProvider).value!.items;

/// XAU/USD حقيقي (معرّف الخادم الوهمي)، الباقي محاكاة
Override goldReal() =>
    instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': 'instrument-XAU/USD'}));

/// G1: the server lists no gold (no instrument to tag)
Override noInstrument() => instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver());

Future<void> openComposer(WidgetTester tester) async {
  await tester.tap(find.widgetWithText(FloatingActionButton, 'New post'));
  await tester.pumpAndSettle();
}

Future<void> share(WidgetTester tester, String text, {String? symbol}) async {
  await openComposer(tester);
  await tester.enterText(sheetField, text);
  await tester.pump();
  if (symbol != null) {
    await tester.tap(find.descendant(of: find.byType(BottomSheet), matching: find.text(symbol)));
    await tester.pump();
  }
  await tester.ensureVisible(postButton);
  await tester.tap(postButton);
  await tester.pumpAndSettle();
}

class _StartsOffline extends NetworkStatusViewModel {
  @override
  NetworkStatus build() => NetworkStatus.offline;
}

void main() {
  group('payload', () {
    Map<String, Object?> row({String status = 'published', String? symbol = 'XAU/USD', String? role = 'trader'}) => {
          'id': 'p1',
          'author': {'id': 'u1', 'display_name': 'Lina', if (role != null) 'role': role},
          'title': 'Gold',
          'body': 'Gold holds.',
          'instrument': symbol == null ? null : {'id': 'i1', 'symbol': symbol},
          'status': status,
          'comments_count': 2,
          'likes_count': 5,
          'liked_by_me': true,
          'can_edit': true,
          'created_at': '2026-10-21T12:00:00Z',
        };

    test('PostRead → Post: author role, title, counts; own only by author id (not can_edit)', () {
      final post = postFromJson(Json(row(role: 'expert')))!;
      expect(post.authorName, 'Lina');
      expect(post.authorRole, UserRole.expert);
      expect((post.title, post.body, post.symbol), ('Gold', 'Gold holds.', 'XAU/USD'));
      expect((post.likesCount, post.likedByMe, post.commentsCount, post.locked), (5, true, 2, false));
      expect(post.isOwn, isFalse, reason: 'can_edit alone (an admin) is not "your post"');
      expect(postFromJson(Json(row()), meId: 'u1')!.isOwn, isTrue);
      expect(postFromJson(Json(row(role: null)))!.authorRole, UserRole.trader);
      expect(postFromJson(Json(row(role: 'moderator')))!.authorRole, UserRole.trader);
    });

    test('hidden / deleted posts are dropped; other asset classes lose the chip', () {
      expect(postFromJson(Json(row(status: 'hidden'))), isNull);
      expect(postFromJson(Json(row(status: 'deleted'))), isNull);
      expect(postFromJson(Json(row(symbol: 'BTC/USD')))!.symbol, isNull);
      expect(postFromJson(Json(row(role: 'analyst')))!.authorRole, UserRole.analyst);
      expect(postFromJson(const Json({'id': 'x', 'body': ' '})), isNull);
    });

    test('the API title is the first line, at most 140 characters', () {
      expect(postTitleFrom('Gold holds\nmore detail'), 'Gold holds');
      expect(postTitleFrom('a' * 200).length, 140);
      expect(postTitleFrom('a' * 200), endsWith('…'));
    });
  });

  for (final theme in ['light', 'dark']) {
    testWidgets('Posts lists server posts; badges for Analyst / Expert only; no "Simulated" ($theme)', (tester) async {
      await openPosts(tester, theme: theme, height: 3000);
      expect(find.byType(PostCard), findsNWidgets(5));
      expect(find.text('Simulated'), findsNothing);
      expect(find.byType(SourceTag), findsNothing);
      expect(find.text('Lina Haddad'), findsOneWidget);
      // Lina = analyst، Omar = expert؛ Rami / Nadia = trader، Sara = admin → بدون شارة
      expect(find.text('Analyst'), findsOneWidget);
      expect(find.text('Expert'), findsOneWidget);
      expect(find.text('Admin'), findsNothing);
      expect(find.text('Trader'), findsNothing);
      for (final name in ['Rami Khoury', 'Sara Mansour', 'Nadia Farouk']) {
        final card = find.ancestor(of: find.text(name), matching: find.byType(PostCard));
        expect(find.descendant(of: card, matching: find.byType(AuthorRoleBadge)), findsNothing, reason: name);
      }
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets('three sections, and "New post" only on Posts', (tester) async {
    usePhoneSize(tester);
    await tester.pumpWidget(await testScope(const TestApp(home: CommunityScreen())));
    await settleMocks(tester);
    final segmented = tester.widget<SegmentedButton<CommunitySection>>(find.byType(SegmentedButton<CommunitySection>));
    expect(segmented.segments.map((s) => s.value), CommunitySection.values);
    expect(find.byType(FloatingActionButton), findsNothing);
    await tester.tap(find.text('Posts'));
    await tester.pumpAndSettle();
    expect(find.widgetWithText(FloatingActionButton, 'New post'), findsOneWidget);
    await tester.tap(find.text('Experts'));
    await tester.pumpAndSettle();
    expect(find.byType(FloatingActionButton), findsNothing);
  });

  group('New post', () {
    testWidgets('disabled while empty or blank; the limit is enforced', (tester) async {
      await openPosts(tester);
      await openComposer(tester);
      expect(tester.widget<FilledButton>(postButton).onPressed, isNull);
      await tester.enterText(sheetField, '   ');
      await tester.pump();
      expect(tester.widget<FilledButton>(postButton).onPressed, isNull);
      await tester.enterText(sheetField, 'a' * (kPostMaxLength + 100));
      await tester.pump();
      expect(tester.widget<TextField>(sheetField).controller!.text.length, kPostMaxLength);
      expect(find.text('$kPostMaxLength/$kPostMaxLength'), findsOneWidget);
      expect(tester.widget<FilledButton>(postButton).onPressed, isNotNull);
    });

    testWidgets('sharing with a real instrument sends its server id and puts the post on top', (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow);
      await openPosts(tester, repo: repo, overrides: [goldReal()]);
      await share(tester, 'Watching the gold close.\nMore detail here.', symbol: 'XAU/USD');
      expect(find.byType(BottomSheet), findsNothing);
      expect(find.text('Post shared'), findsOneWidget);
      expect(repo.createdBodies.single, {
        'title': 'Watching the gold close.',
        'body': 'Watching the gold close.\nMore detail here.',
        'instrument_id': 'instrument-XAU/USD',
        'visibility': 'public',
      });
      final first = find.byType(PostCard).first;
      expect(find.descendant(of: first, matching: find.text('Watching the gold close.\nMore detail here.')), findsOneWidget);
      expect(find.descendant(of: first, matching: find.text('You')), findsOneWidget);
      expect(find.descendant(of: first, matching: find.text('XAU/USD')), findsOneWidget);
    });

    testWidgets('every role sees "New post" and can post; Subscribers only is for Experts only', (tester) async {
      for (final role in UserRole.values) {
        final repo = FakePostsRepository(clock: () => kTestNow, author: () => 'Maya Nasser');
        await tester.pumpWidget(const SizedBox());
        await openPosts(tester, repo: repo, overrides: [
          authStateProvider.overrideWithValue(SignedIn(
            UserModel(id: 'test-user', email: 'maya@example.com', displayName: 'Maya Nasser', role: role),
          )),
        ]);
        expect(find.widgetWithText(FloatingActionButton, 'New post'), findsOneWidget, reason: role.name);
        await openComposer(tester);
        expect(find.text('Posting as Maya Nasser'), findsOneWidget);
        final expert = role == UserRole.expert;
        expect(find.text('Subscribers only'), expert ? findsOneWidget : findsNothing, reason: role.name);
        await tester.enterText(sheetField, 'Idea from ${role.name}');
        await tester.pump();
        if (expert) {
          await tester.tap(find.text('Subscribers only'));
          await tester.pump();
          // ملاحظة "علني للكل" بتختفي لما يكون للمشتركين
          expect(find.textContaining('Posts are public'), findsNothing);
        }
        await tester.ensureVisible(postButton);
        await tester.tap(postButton);
        await tester.pumpAndSettle();
        expect(repo.createdBodies.single['visibility'], expert ? 'subscribers' : 'public', reason: role.name);
        final first = find.byType(PostCard).first;
        expect(find.descendant(of: first, matching: find.text('Idea from ${role.name}')), findsOneWidget);
      }
    });

    testWidgets('offline: nothing is sent, the text stays and an inline message explains why', (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow);
      final container = await openPosts(tester, repo: repo);
      container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await share(tester, 'Offline idea');
      expect(find.text('You’re offline. Your post was not sent.'), findsOneWidget);
      expect(tester.widget<TextField>(sheetField).controller!.text, 'Offline idea');
      expect(repo.createdBodies, isEmpty);
      expect(feedOf(container), hasLength(5));
    });
  });

  testWidgets('like toggles at once, with a readable label and state', (tester) async {
    final semantics = tester.ensureSemantics();
    await openPosts(tester);
    expect(find.bySemanticsLabel('Like, 24'), findsOneWidget);
    await tester.tap(find.bySemanticsLabel('Like, 24'));
    await tester.pumpAndSettle();
    expect(find.bySemanticsLabel('Like, 25'), findsOneWidget);
    expect(tester.getSemantics(find.bySemanticsLabel('Like, 25')), isSemantics(isToggled: true, isButton: true));
    await tester.tap(find.bySemanticsLabel('Like, 25'));
    await tester.pumpAndSettle();
    expect(find.bySemanticsLabel('Like, 24'), findsOneWidget);
    semantics.dispose();
  });

  testWidgets('a failed like rolls back and says so', (tester) async {
    final repo = FakePostsRepository(clock: () => kTestNow)..failures['like'] = StateError('down');
    final container = await openPosts(tester, repo: repo);
    final first = feedOf(container).first;
    await tester.tap(find.byIcon(Icons.favorite_border_rounded).first);
    await tester.pumpAndSettle();
    expect(find.text('That didn’t work. Try again.'), findsOneWidget);
    final after = feedOf(container).first;
    expect((after.likedByMe, after.likesCount), (first.likedByMe, first.likesCount));
  });

  testWidgets('comments open in the shared sheet (threads, 2000 chars); counts follow', (tester) async {
    final container = await openPosts(tester);
    await tester.tap(find.bySemanticsLabel('Comments · 3').first);
    await tester.pumpAndSettle();
    final sheet = find.byType(BottomSheet);
    expect(find.descendant(of: sheet, matching: find.text('Comments · 3')), findsOneWidget);
    expect(find.descendant(of: sheet, matching: find.text('Omar Saleh')), findsOneWidget);
    expect(find.descendant(of: sheet, matching: find.text('Reply')), findsWidgets);
    final field = find.widgetWithText(TextField, 'Add a comment');
    expect(tester.widget<TextField>(field).maxLength, 2000);
    await tester.enterText(field, 'Same here.');
    await tester.pump();
    await tester.tap(find.byTooltip('Post comment'));
    await tester.pumpAndSettle();
    expect(find.descendant(of: sheet, matching: find.text('Comments · 4')), findsOneWidget);
    expect(feedOf(container).first.commentsCount, 4);
  });

  testWidgets('only your posts can be deleted; Undo sends nothing, closing the snackbar sends DELETE', (tester) async {
    final repo = FakePostsRepository(clock: () => kTestNow);
    await openPosts(tester, repo: repo);
    // منشور غيرك: بلاغ بس، بدون حذف
    await tester.tap(find.byTooltip('Post options').first);
    await tester.pumpAndSettle();
    expect(find.text('Delete post'), findsNothing);
    expect(find.text('Report post'), findsOneWidget);
    await tester.tapAt(Offset.zero);
    await tester.pumpAndSettle();

    await share(tester, 'Mine to delete');
    await tester.tap(find.byTooltip('Post options').first);
    await tester.pumpAndSettle();
    expect(find.text('Report post'), findsNothing);
    await tester.tap(find.text('Delete post'));
    await tester.pumpAndSettle();
    expect(find.text('Mine to delete'), findsNothing);
    expect(find.text('Post deleted'), findsOneWidget);
    await tester.tap(find.text('Undo'));
    await tester.pumpAndSettle();
    expect(find.text('Mine to delete'), findsOneWidget);
    expect(repo.deletedPosts, isEmpty, reason: 'Undo before the DELETE = nothing sent');

    await tester.tap(find.byTooltip('Post options').first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Delete post'));
    await tester.pumpAndSettle();
    ScaffoldMessenger.of(tester.element(find.byType(PostCard).first)).hideCurrentSnackBar();
    await tester.pumpAndSettle();
    expect(repo.deletedPosts, ['own-post-1']);
    expect(find.text('Mine to delete'), findsNothing);
  });

  testWidgets('report someone else’s post: pick a reason, sent once with the mapped reason, then Reported',
      (tester) async {
    final repo = FakePostsRepository(clock: () => kTestNow);
    await openPosts(tester, repo: repo);
    await tester.tap(find.byTooltip('Post options').first);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Report post'));
    await tester.pumpAndSettle();
    final send = find.widgetWithText(FilledButton, 'Send report');
    expect(tester.widget<FilledButton>(send).onPressed, isNull);
    await tester.tap(find.text('Misleading, or promises profits'));
    await tester.pump();
    await tester.tap(send);
    await tester.pumpAndSettle();
    expect(find.text('Thanks. A moderator will review this post.'), findsOneWidget);
    expect(repo.reports, [
      {'target_type': 'post', 'target_id': 'post-gold-breakout', 'reason': 'misleading or promises profits'},
    ]);
    await tester.tap(find.byTooltip('Post options').first);
    await tester.pumpAndSettle();
    final reported = tester.widget<PopupMenuItem<VoidCallback>>(
      find.ancestor(of: find.text('Reported'), matching: find.byType(PopupMenuItem<VoidCallback>)),
    );
    expect(reported.enabled, isFalse);
  });

  group('offline', () {
    testWidgets('first load offline shows the offline state, then loads when back online', (tester) async {
      await openPosts(tester, overrides: [networkStatusProvider.overrideWith(_StartsOffline.new)]);
      expect(find.text('You’re offline'), findsOneWidget);
      expect(find.byType(AppIllustration), findsOneWidget);
      expect(find.byType(PostCard), findsNothing);
      final container = ProviderScope.containerOf(tester.element(find.byType(CommunityScreen)));
      container.read(networkStatusProvider.notifier).set(NetworkStatus.online);
      await tester.pumpAndSettle();
      expect(find.byType(PostCard), findsWidgets);
    });

    testWidgets('actions offline: nothing is sent, the list stays, a snackbar says why', (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow);
      final container = await openPosts(tester, repo: repo);
      container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await tester.pump();
      await tester.tap(find.bySemanticsLabel('Like, 24'));
      await tester.pumpAndSettle();
      expect(find.text('You’re offline. Try again when you’re connected.'), findsOneWidget);
      expect(feedOf(container).first.likedByMe, isFalse);
      expect(repo.likeCalls, 0);
      expect(find.byType(PostCard), findsWidgets);
    });
  });

  group('double-tap races', () {
    test('real path: like / unlike are idempotent LikeState from the server', () async {
      final repo = FakePostsRepository(clock: () => kTestNow);
      expect((await repo.like('post-gold-breakout')).likesCount, 25);
      expect((await repo.like('post-gold-breakout')).likesCount, 25);
      expect((await repo.unlike('post-gold-breakout')).likesCount, 24);
      expect((await repo.unlike('post-gold-breakout')).likesCount, 24);
    });

    testWidgets('view model: two likes, two posts or two reports at once send one request each', (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow);
      final container = await openPosts(tester, repo: repo);
      final vm = container.read(postsViewModelProvider.notifier);

      repo.gate = Completer<void>();
      final likes = [vm.toggleLike('post-gold-breakout'), vm.toggleLike('post-gold-breakout')];
      final posts = [vm.create('One'), vm.create('Two')];
      final reports = [
        vm.report('post-eurusd-range', ReportReason.spam),
        vm.report('post-eurusd-range', ReportReason.spam),
      ];
      repo.gate!.complete();
      await Future.wait(likes);
      expect(await Future.wait(posts), [true, false]);
      expect(await Future.wait(reports), [true, false]);

      expect((repo.likeCalls, repo.createdBodies.length, repo.reports.length), (1, 1, 1));
      final list = feedOf(container);
      expect(list.where((p) => p.isOwn), hasLength(1));
      final gold = list.firstWhere((p) => p.id == 'post-gold-breakout');
      expect((gold.likedByMe, gold.likesCount), (true, 25));
    });

    testWidgets('composer: tapping Post twice shares once', (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow);
      final container = await openPosts(tester, repo: repo);
      repo.gate = Completer<void>();
      await openComposer(tester);
      await tester.enterText(sheetField, 'Only once');
      await tester.pump();
      await tester.tap(postButton);
      await tester.pump();
      // وهو عم ينشر الزر بيعرض مؤشّر بدل الكلمة - منضغط عالزر نفسه
      await tester.tap(find.descendant(of: find.byType(BottomSheet), matching: find.byType(FilledButton)),
          warnIfMissed: false);
      await tester.pump();
      repo.gate!.complete();
      await tester.pumpAndSettle();
      expect(repo.createdBodies, hasLength(1));
      expect(feedOf(container).where((p) => p.body == 'Only once'), hasLength(1));
      expect(find.text('Post shared'), findsOneWidget);
    });
  });

  testWidgets('G2: the instrument chip opens Home (the gold screen); a symbol outside the catalog has no chip', (tester) async {
    await openPosts(tester, height: 3000);
    final rami = find.ancestor(of: find.text('Rami Khoury'), matching: find.byType(PostCard));
    expect(find.descendant(of: rami, matching: find.text('BTC/USDT')), findsNothing);
    expect(find.descendant(of: rami, matching: find.byIcon(Icons.candlestick_chart_outlined)), findsNothing);
    await tester.tap(find.descendant(of: find.byType(PostCard).first, matching: find.text('XAU/USD')));
    await tester.pumpAndSettle();
    expect(find.byType(HomeScreen), findsOneWidget);
  });

  testWidgets('empty: illustration and a way to write the first post', (tester) async {
    await openPosts(tester, repo: FakePostsRepository(clock: () => kTestNow, posts: const []));
    expect(find.text('No posts yet'), findsOneWidget);
    expect(find.byType(AppIllustration), findsOneWidget);
    expect(find.widgetWithText(OutlinedButton, 'New post'), findsOneWidget);
  });

  testWidgets('load failure shows an error with retry', (tester) async {
    final repo = FakePostsRepository(clock: () => kTestNow)
      ..failures['page'] = const ApiException(ApiErrorKind.server, statusCode: 500);
    await openPosts(tester, repo: repo);
    expect(find.text('Posts could not be loaded.'), findsOneWidget);
    expect(find.text('Try again'), findsOneWidget);
  });

  testWidgets('Arabic + dark + largest font: list, badges, segments and composer fit', (tester) async {
    useLargeText(tester);
    await openPosts(tester, locale: 'ar', theme: 'dark');
    expect(find.text('Lina Haddad'), findsOneWidget);
    expect(find.text('محلل'), findsOneWidget);
    expect(Directionality.of(tester.element(find.byType(CommunityScreen))), TextDirection.rtl);
    await tester.drag(find.byType(RefreshIndicator), const Offset(0, -3000));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FloatingActionButton, 'منشور جديد'));
    await tester.pumpAndSettle();
    expect(find.text('منشور جديد'), findsWidgets);
    expect(tester.takeException(), isNull);
  });
}
