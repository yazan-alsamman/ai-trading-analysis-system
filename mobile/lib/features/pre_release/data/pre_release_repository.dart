import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/pre_release_models.dart';

/// `GET /ai/news/pre-release` (أي مستخدم داخل): مدى الذهب المتوقع بالساعة بعد كل
/// خبر دولار قوي جاي. `disabled` / `not_ready` = جواب عادي (200) بلا أخبار.
/// الأخطاء = ApiException (503 = خدمة التقدير مش متاحة هلق).
abstract interface class PreReleaseRepository {
  Future<PreReleaseRanges> ranges();
}

final class ApiPreReleaseRepository implements PreReleaseRepository {
  ApiPreReleaseRepository(this._client);

  final ApiClient _client;

  static const String path = '/ai/news/pre-release';

  @override
  Future<PreReleaseRanges> ranges() => _client.get<PreReleaseRanges>(
        path,
        decode: (raw) =>
            PreReleaseRanges.fromJson(Json.from(raw)) ??
            (throw const ApiException(ApiErrorKind.server, message: 'Pre-release response not readable')),
      );
}

final preReleaseRepositoryProvider =
    Provider<PreReleaseRepository>((ref) => ApiPreReleaseRepository(ref.watch(apiClientProvider)));

/// ساعة الميزة (الاختبارات: وقت ثابت)
final preReleaseClockProvider = Provider<DateTime Function()>((ref) => DateTime.now);
