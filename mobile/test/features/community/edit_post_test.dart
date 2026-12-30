// تعديل منشورك (PATCH /posts/{id}): الـ mapper (can_edit / edited_at)، مدة الـ 24
// ساعة، الحقول المتغيّرة بس، الـ repository (403 / 404 / 422)، تحديث الـ feed،
// و"Edit post" بالقائمة + الـ composer بوضع التعديل + "Discard changes?".

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/community/data/posts_repository.dart';
import 'package:trading_app/features/community/models/post.dart';
import 'package:trading_app/features/community/post_error_text.dart';
import 'package:trading_app/features/community/view_models/posts_view_model.dart';
import 'package:trading_app/features/community/widgets/post_card.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_posts_repository.dart';
import '../../helpers/test_app.dart';
import 'posts_test.dart' show feedOf, goldReal, openPosts;

/// منشورك من [age] (الافتراضي ساعة) + منشور لغيرك
FakePostsRepository _repo({Duration age = const Duration(hours: 1), String body = 'Gold idea\nMore detail.'}) =>
    FakePostsRepository(clock: () => kTestNow, posts: [
      fakePostRow(id: 'mine', name: 'You', authorId: 'test-user', body: body, createdAt: kTestNow.subtract(age)),
      fakePostRow(id: 'theirs', name: 'Lina Haddad', body: 'Not yours', createdAt: kTestNow.subtract(age)),
    ]);

Finder get _sheetField => find.descendant(of: find.byType(BottomSheet), matching: find.byType(TextField));
Finder get _save => find.widgetWithText(FilledButton, 'Save changes');

Future<void> _openMenu(WidgetTester tester, {int index = 0}) async {
  await tester.tap(find.byTooltip('Post options').at(index));
  await tester.pumpAndSettle();
}

Future<void> _openEdit(WidgetTester tester) async {
  await _openMenu(tester);
  await tester.tap(find.text('Edit post'));
  await tester.pumpAndSettle();
}

Future<void> _tapSave(WidgetTester tester) async {
  await tester.ensureVisible(_save);
  await tester.tap(_save);
  await tester.pumpAndSettle();
}

void main() {
  final en = AppLocalizations(const Locale('en'));
  final ar = AppLocalizations(const Locale('ar'));

  test('every edit key exists in en and ar', () {
    const keys = [
      'postEdit', 'editPostTitle', 'postSaveChanges', 'postEdited', 'postEditSaved', 'postEditExpired',
      'postEditRejected', 'postEditOffline', 'postDiscardEditsTitle', 'postDiscardEditsBody',
    ];
    for (final lang in ['en', 'ar']) {
      expect(AppLocalizations.keysFor(lang).containsAll(keys), isTrue, reason: lang);
    }
  });

  group('model', () {
    test('PostRead → can_edit, edited_at, visibility and the instrument id', () {
      final post = postFromJson(
        Json({
          ...fakePostRow(id: 'p', name: 'Me', authorId: 'me', body: 'Hi', symbol: 'EUR/USD', createdAt: kTestNow),
          'can_edit': true,
          'edited_at': kTestNow.toIso8601String(),
          'visibility': 'subscribers',
        }),
        meId: 'me',
      )!;
      expect(post.canEdit, isTrue);
      expect(post.isEdited, isTrue);
      expect(post.visibility, PostVisibility.subscribers);
      expect(post.instrumentId, 'instrument-EUR/USD');
      expect(post.symbol, isNull, reason: 'outside the catalog: no chip, but the id is kept for editing');
    });

    test('Edit is offered only on your own post, while the server allows it, within 24 hours', () {
      Post make({bool own = true, bool canEdit = true}) => postFromJson(
            Json({...fakePostRow(id: 'p', name: 'A', authorId: own ? 'me' : 'x', body: 'b', createdAt: kTestNow), 'can_edit': canEdit}),
            meId: 'me',
          )!;
      expect(make().canEditAt(kTestNow.add(const Duration(hours: 23, minutes: 59))), isTrue);
      expect(make().canEditAt(kTestNow.add(const Duration(hours: 24))), isFalse);
      expect(make(own: false).canEditAt(kTestNow), isFalse);
      expect(make(canEdit: false).canEditAt(kTestNow), isFalse);
    });

    test('PostChanges sends only what changed; clearing the instrument sends null', () {
      expect(const PostChanges().isEmpty, isTrue);
      expect(const PostChanges(body: 'x').toJson(), {'body': 'x'});
      expect(const PostChanges(instrumentChanged: true).toJson(), {'instrument_id': null});
      expect(
        const PostChanges(title: 't', visibility: PostVisibility.public).toJson(),
        {'title': 't', 'visibility': 'public'},
      );
    });
  });

  group('ApiPostsRepository.update (fake Dio)', () {
    Map<String, Object?> row(Map<String, Object?> extra) =>
        {...fakePostRow(id: 'p1', name: 'Me', authorId: 'me', body: 'New text', createdAt: kTestNow), ...extra};

    test('PATCH /posts/{id} with the partial body → the updated post', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, row({'can_edit': true, 'edited_at': kTestNow.toIso8601String()})));
      final repo = ApiPostsRepository(fakeApiClient(adapter), currentUserId: 'me');
      final post = await repo.update('p1', const PostChanges(body: 'New text'));
      expect(adapter.requests.single.method, 'PATCH');
      expect(adapter.requests.single.uri.path, endsWith('/posts/p1'));
      expect(adapter.requests.single.data, {'body': 'New text'});
      expect(post.body, 'New text');
      expect(post.isEdited, isTrue);
      expect(post.isOwn, isTrue);
    });

    test('an empty change is refused before any request', () {
      final adapter = FakeApiAdapter((_) => const FakeReply(200));
      final repo = ApiPostsRepository(fakeApiClient(adapter), currentUserId: 'me');
      expect(() => repo.update('p1', const PostChanges()), throwsArgumentError);
      expect(adapter.requests, isEmpty);
    });

    for (final (status, body, kind) in [
      (403, {'detail': 'Posts can be edited within 24 hours'}, ApiErrorKind.forbidden),
      (404, {'detail': 'Not found'}, ApiErrorKind.notFound),
      (
        422,
        {
          'detail': [
            {'loc': ['body', 'body'], 'msg': 'raw HTML is not allowed', 'type': 'value_error'},
          ],
        },
        ApiErrorKind.validation,
      ),
    ]) {
      test('$status → ApiException($kind) and a clear message', () async {
        final adapter = FakeApiAdapter((_) => FakeReply(status, body));
        final repo = ApiPostsRepository(fakeApiClient(adapter), currentUserId: 'me');
        final error = await repo
            .update('p1', const PostChanges(body: 'x'))
            .then<Object?>((_) => null, onError: (Object e) => e);
        expect(error, isA<ApiException>().having((e) => e.kind, 'kind', kind));
        final text = postErrorText(en, error!, editing: true);
        expect(text, switch (status) {
          403 => 'The editing period for this post has ended',
          404 => 'This post no longer exists.',
          _ => en.postEditRejected,
        });
        if (status == 403) expect(postErrorText(ar, error, editing: true), 'انتهت مدة التعديل المتاحة لهذا المنشور');
      });
    }
  });

  group('view model', () {
    testWidgets('a saved edit replaces the post in the feed (cache); an empty change sends nothing', (tester) async {
      final repo = _repo();
      final container = await openPosts(tester, repo: repo);
      final vm = container.read(postsViewModelProvider.notifier);
      final same = await vm.edit('mine', const PostChanges());
      expect(same?.body, 'Gold idea\nMore detail.');
      expect(repo.updates, isEmpty);

      final saved = await vm.edit('mine', const PostChanges(body: 'Edited text'));
      await tester.pumpAndSettle();
      expect(saved?.body, 'Edited text');
      expect(feedOf(container).first.body, 'Edited text');
      expect(feedOf(container).first.isEdited, isTrue);
      expect(find.text('Edited text'), findsOneWidget);
      expect(find.textContaining('(edited)'), findsOneWidget);
      // منشور غيرك: ما بينبعت شي
      expect(await vm.edit('theirs', const PostChanges(body: 'x')), isNull);
      expect(repo.updates, hasLength(1));
    });

    testWidgets('403 clears can_edit so the menu item goes away', (tester) async {
      final repo = _repo()
        ..failures['update'] = const ApiException(ApiErrorKind.forbidden, statusCode: 403);
      final container = await openPosts(tester, repo: repo);
      await expectLater(
        container.read(postsViewModelProvider.notifier).edit('mine', const PostChanges(body: 'x')),
        throwsA(isA<ApiException>()),
      );
      expect(feedOf(container).first.canEdit, isFalse);
      await tester.pumpAndSettle();
      await _openMenu(tester);
      expect(find.text('Edit post'), findsNothing);
      expect(find.text('Delete post'), findsOneWidget);
    });
  });

  group('screen', () {
    testWidgets('Edit sits next to Delete on your post only; prefilled; sends only the changed body', (tester) async {
      final repo = _repo();
      final container = await openPosts(tester, repo: repo);
      // منشور غيرك: ما في Edit
      await _openMenu(tester, index: 1);
      expect(find.text('Edit post'), findsNothing);
      await tester.tapAt(Offset.zero);
      await tester.pumpAndSettle();

      await _openMenu(tester);
      expect(find.text('Edit post'), findsOneWidget);
      expect(find.text('Delete post'), findsOneWidget);
      await tester.tap(find.text('Edit post'));
      await tester.pumpAndSettle();
      expect(find.text('Edit post'), findsOneWidget, reason: 'the sheet title');
      expect(tester.widget<TextField>(_sheetField).controller!.text, 'Gold idea\nMore detail.');
      // ما تغيّر شي: الحفظ معطّل
      expect(tester.widget<FilledButton>(_save).onPressed, isNull);

      await tester.enterText(_sheetField, 'Gold idea\nUpdated detail.');
      await tester.pump();
      await _tapSave(tester);
      expect(find.byType(BottomSheet), findsNothing);
      expect(find.text('Changes saved'), findsOneWidget);
      // أول سطر ما تغيّر → العنوان ما بينبعت
      expect(repo.updates.single, {'id': 'mine', 'body': 'Gold idea\nUpdated detail.'});
      expect(feedOf(container).first.body, 'Gold idea\nUpdated detail.');
      expect(find.textContaining('(edited)'), findsOneWidget);
    });

    testWidgets('a new first line updates the derived title too; the instrument change is sent alone', (tester) async {
      final repo = _repo();
      await openPosts(tester, repo: repo, overrides: [goldReal()]);
      await _openEdit(tester);
      await tester.enterText(_sheetField, 'Fresh headline\nMore detail.');
      await tester.pump();
      await tester.tap(find.descendant(of: find.byType(BottomSheet), matching: find.text('XAU/USD')));
      await tester.pump();
      await _tapSave(tester);
      expect(repo.updates.single, {
        'id': 'mine',
        'title': 'Fresh headline',
        'body': 'Fresh headline\nMore detail.',
        'instrument_id': 'instrument-XAU/USD',
      });
    });

    testWidgets('after 24 hours the item is simply not shown', (tester) async {
      await openPosts(tester, repo: _repo(age: const Duration(hours: 25)));
      await _openMenu(tester);
      expect(find.text('Edit post'), findsNothing);
      expect(find.text('Delete post'), findsOneWidget);
    });

    testWidgets('server 403: a calm message (no red icon), the text stays and Save turns off', (tester) async {
      final repo = _repo()..failures['update'] = const ApiException(ApiErrorKind.forbidden, statusCode: 403);
      await openPosts(tester, repo: repo);
      await _openEdit(tester);
      await tester.enterText(_sheetField, 'Late change');
      await tester.pump();
      await _tapSave(tester);
      expect(find.text('The editing period for this post has ended'), findsOneWidget);
      expect(find.byIcon(Icons.schedule_rounded), findsOneWidget);
      expect(find.byIcon(Icons.error_outline_rounded), findsNothing);
      expect(tester.widget<TextField>(_sheetField).controller!.text, 'Late change');
      expect(tester.widget<FilledButton>(_save).onPressed, isNull);
    });

    testWidgets('422: the server’s refusal is shown and the text stays', (tester) async {
      final repo = _repo()
        ..failures['update'] = const ApiException(ApiErrorKind.validation, statusCode: 422, message: 'invalid');
      await openPosts(tester, repo: repo);
      await _openEdit(tester);
      await tester.enterText(_sheetField, '<b>html</b>');
      await tester.pump();
      await _tapSave(tester);
      expect(find.text(en.postEditRejected), findsOneWidget);
      expect(find.byType(BottomSheet), findsOneWidget);
    });

    testWidgets('leaving with unsaved changes asks “Discard changes?”; Keep editing stays', (tester) async {
      final repo = _repo();
      await openPosts(tester, repo: repo);
      await _openEdit(tester);
      // بدون تغيير: الإغلاق فوري
      await tester.tap(find.byTooltip('Close'));
      await tester.pumpAndSettle();
      expect(find.byType(BottomSheet), findsNothing);

      await _openEdit(tester);
      await tester.enterText(_sheetField, 'Half-done change');
      await tester.pump();
      await tester.tap(find.byTooltip('Close'));
      await tester.pumpAndSettle();
      expect(find.text('Discard changes?'), findsOneWidget);
      await tester.tap(find.text('Keep editing'));
      await tester.pumpAndSettle();
      expect(find.byType(BottomSheet), findsOneWidget);
      expect(tester.widget<TextField>(_sheetField).controller!.text, 'Half-done change');

      // زر الرجوع كمان بيسأل
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.text('Discard changes?'), findsOneWidget);
      await tester.tap(find.text('Discard'));
      await tester.pumpAndSettle();
      expect(find.byType(BottomSheet), findsNothing);
      expect(repo.updates, isEmpty);
      expect(find.text('Gold idea\nMore detail.'), findsOneWidget);
    });

    testWidgets('Arabic + dark + largest font: menu, sheet and edited marker fit', (tester) async {
      tester.platformDispatcher.textScaleFactorTestValue = 2.0;
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      final repo = _repo();
      await openPosts(tester, repo: repo, locale: 'ar', theme: 'dark');
      await tester.tap(find.byTooltip('خيارات المنشور').first);
      await tester.pumpAndSettle();
      expect(find.text('تعديل'), findsOneWidget);
      expect(find.text('احذف المنشور'), findsOneWidget);
      await tester.tap(find.text('تعديل'));
      await tester.pumpAndSettle();
      expect(find.text('تعديل المنشور'), findsOneWidget);
      await tester.enterText(_sheetField, 'نص مُعدَّل');
      await tester.pump();
      final save = find.widgetWithText(FilledButton, 'حفظ التعديلات');
      await tester.ensureVisible(save);
      await tester.tap(save);
      await tester.pumpAndSettle();
      expect(find.text('تم حفظ التعديلات'), findsOneWidget);
      expect(
        find.descendant(of: find.byType(PostCard).first, matching: find.textContaining('(مُعدَّل)')),
        findsOneWidget,
      );
      expect(tester.takeException(), isNull);
    });
  });
}
