// R10b: التطبيق صار يحكي مع السيرفر الحقيقي بلا dart-define. هالملف (flutter test
// بيشغّلو قبل كل ملف اختبار) بيمنع أي اتصال حقيقي من الاختبارات، فما في اختبار
// بيوصل لـ triad.blog أبدًا (testScope أصلًا بيبدّل العنوان والـ adapter).
// الاختبارات يلي بتهيّئ TestWidgetsFlutterBinding بياخدوا client وهمي من Flutter
// (كل طلب = 400)، وهاد كمان ما بيوصل لحدا.

import 'dart:async';
import 'dart:io';

import 'package:drift/drift.dart' show driftRuntimeOptions;

Future<void> testExecutable(FutureOr<void> Function() testMain) async {
  HttpOverrides.global = _NoServerHttpOverrides();
  // Each test opens its own in-memory database (no shared executor), so
  // drift's "created multiple times" warning is a false alarm. Tests only.
  driftRuntimeOptions.dontWarnAboutMultipleDatabases = true;
  await testMain();
}

final class _NoServerHttpOverrides extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) => super.createHttpClient(context)
    ..connectionFactory = (uri, proxyHost, proxyPort) =>
        Future.error(SocketException('Tests never reach a server (${uri.host})'));
}
