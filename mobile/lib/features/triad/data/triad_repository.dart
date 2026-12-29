import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_page.dart';
import '../../../core/network/api_providers.dart';
import '../models/triad_models.dart';

// ═══════════════════════════════════════════════════════════
// TriadRepository - قراءة صفقات TRIAD (docs/triad.md §3)
// ═══════════════════════════════════════════════════════════
//
//   GET /triad/status                         → TriadStatus (نبضة كل خدمة، stale بعد 3 د)
//   GET /triad/setups/open?limit=&offset=     → Page[TriadSetupRead] (الأحدث نشاطًا أول)
//   GET /triad/setups/closed?source=&limit=&offset= → TriadClosedPage (+ summary)
//   GET /triad/setups/{setup_id}              → TriadSetupRead (404 = مش موجود)
// كلها بتحتاج دخول؛ 403 = القراءات للأدمن بس. TRIAD مطفي = قوائم فاضية و
// `enabled: false` (مش خطأ). الأخطاء = ApiException.

abstract interface class TriadRepository {
  Future<TriadStatus> status();

  Future<ApiPage<TriadSetup>> openSetups({int offset = 0, int limit = triadPageSize});

  /// [source] = `demo_account` / `paper` / `all`
  Future<TriadClosedPage> closedSetups({required String source, int offset = 0, int limit = triadPageSize});

  Future<TriadSetup> setup(String setupId);
}

/// حجم الصفحة (الخادم: 1–200، الافتراضي 50)
const int triadPageSize = 30;

final class ApiTriadRepository implements TriadRepository {
  ApiTriadRepository(this._client);

  final ApiClient _client;

  static const String statusPath = '/triad/status';
  static const String openPath = '/triad/setups/open';
  static const String closedPath = '/triad/setups/closed';
  static String setupPath(String setupId) => '/triad/setups/${Uri.encodeComponent(setupId)}';

  static Never _unreadable() => throw const ApiException(ApiErrorKind.server, message: 'TRIAD response not readable');

  @override
  Future<TriadStatus> status() => _client.get<TriadStatus>(
        statusPath,
        decode: (raw) => TriadStatus.fromJson(raw) ?? _unreadable(),
      );

  @override
  Future<ApiPage<TriadSetup>> openSetups({int offset = 0, int limit = triadPageSize}) =>
      _client.get<ApiPage<TriadSetup>>(
        openPath,
        query: {'limit': limit, 'offset': offset},
        decode: (raw) => ApiPage.fromJson<TriadSetup>(raw, TriadSetup.fromJson) ?? _unreadable(),
      );

  @override
  Future<TriadClosedPage> closedSetups({required String source, int offset = 0, int limit = triadPageSize}) =>
      _client.get<TriadClosedPage>(
        closedPath,
        query: {'source': source, 'limit': limit, 'offset': offset},
        decode: (raw) => TriadClosedPage.fromJson(raw) ?? _unreadable(),
      );

  @override
  Future<TriadSetup> setup(String setupId) => _client.get<TriadSetup>(
        setupPath(setupId),
        decode: (raw) => TriadSetup.fromJson(Json.from(raw)) ?? _unreadable(),
      );
}

final triadRepositoryProvider = Provider<TriadRepository>((ref) => ApiTriadRepository(ref.watch(apiClientProvider)));
