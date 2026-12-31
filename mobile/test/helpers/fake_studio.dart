import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/models/expert_plan.dart';
import 'package:trading_app/features/expert_studio/data/studio_repository.dart';
import 'package:trading_app/features/expert_studio/models/studio_models.dart';

/// استوديو خبير بالذاكرة (`/me/expert-profile`، `/me/plans`، `/me/earnings`) بنفس
/// قواعد الخادم: 404 لحد ما ينعمل الملف، الإنشاء بدون ملف = 404، 3 مفعّلة (409).
final class FakeStudioServer implements StudioRepository {
  FakeStudioServer({this.storedProfile, List<Map<String, Object?>>? plans, this.earningsJson})
      : planRows = [...?plans];

  ExpertOwnProfile? storedProfile;
  final List<Map<String, Object?>> planRows;
  Map<String, Object?>? earningsJson;

  /// الطلب الجاي بيفشل بهالخطأ (مرة وحدة)
  ApiException? failNext;

  /// كل طلب بيفشل (403 / offline / 503)
  ApiException? failAlways;

  final List<Map<String, Object?>> profilePuts = [];
  final List<Map<String, Object?>> creates = [];
  final List<(String, Map<String, Object?>)> patches = [];
  final List<String> deactivated = [];
  int _ids = 0;

  void _check() {
    if (failAlways case final e?) throw e;
    if (failNext case final e?) {
      failNext = null;
      throw e;
    }
  }

  int get _active => planRows.where((p) => p['is_active'] == true).length;

  ExpertPlan _plan(Map<String, Object?> row) => expertPlanFromJson(Json(row), includeInactive: true)!;

  @override
  Future<ExpertOwnProfile?> profile() async {
    _check();
    return storedProfile;
  }

  @override
  Future<ExpertOwnProfile> saveProfile(ExpertOwnProfile profile) async {
    _check();
    profilePuts.add(profile.toJson());
    storedProfile = ExpertOwnProfile.fromJson({...profile.toJson(), 'updated_at': '2026-12-31T10:00:00Z'});
    return storedProfile!;
  }

  @override
  Future<List<ExpertPlan>> plans() async {
    _check();
    return [for (final r in planRows) _plan(r)]..sort((a, b) => a.price.compareTo(b.price));
  }

  @override
  Future<ExpertPlan> createPlan(PlanDraft draft) async {
    _check();
    final body = draft.createBody();
    creates.add(body);
    if (storedProfile == null) throw const ApiException(ApiErrorKind.notFound, statusCode: 404, message: 'Create your expert profile first');
    if (body['is_active'] == true && _active >= kMaxActivePlans) {
      throw const ApiException(ApiErrorKind.conflict, statusCode: 409, message: 'At most 3 active plans');
    }
    final row = {...body, 'id': 'new-${++_ids}', 'expert_id': 'test-user', 'created_at': '2026-12-31T10:00:00Z'};
    planRows.add(row);
    return _plan(row);
  }

  @override
  Future<ExpertPlan> updatePlan(String id, Map<String, Object?> changes) async {
    _check();
    patches.add((id, changes));
    final row = planRows.firstWhere((r) => r['id'] == id, orElse: () => throw const ApiException(ApiErrorKind.notFound, statusCode: 404));
    if (changes['is_active'] == true && row['is_active'] != true && _active >= kMaxActivePlans) {
      throw const ApiException(ApiErrorKind.conflict, statusCode: 409, message: 'At most 3 active plans');
    }
    row.addAll(changes);
    return _plan(row);
  }

  @override
  Future<void> deactivatePlan(String id) async {
    _check();
    deactivated.add(id);
    planRows.firstWhere((r) => r['id'] == id)['is_active'] = false;
  }

  @override
  Future<ExpertEarnings> earnings() async {
    _check();
    return ExpertEarnings.fromJson(earningsJson ?? fakeEarningsJson())!;
  }
}

Map<String, Object?> fakePlanRow({
  required String id,
  String name = 'Starter',
  String price = '9.99',
  String currency = 'USD',
  String interval = 'month',
  int trialDays = 0,
  bool active = true,
}) =>
    {
      'id': id,
      'expert_id': 'test-user',
      'name': name,
      'description': '',
      'price': price,
      'currency': currency,
      'interval': interval,
      'trial_days': trialDays,
      'perks': {'premium_posts': true, 'chat': true, 'signals_feed': false},
      'is_active': active,
      'created_at': '2026-12-01T10:00:00Z',
    };

Map<String, Object?> fakeEarningsJson() => {
      'currency': 'USD',
      'platform_fee_pct': 20.0,
      'active_subscribers': 3,
      'by_status': {'active': 2, 'trialing': 1},
      'mrr': '40.00',
      'churn_30d_pct': 25.0,
      'ended_30d': 1,
      'months': [
        {'month': '2026-11', 'gross': '120.00', 'platform_fee': '24.00', 'net': '96.00', 'refunded': '0.00', 'invoices': 3},
        {'month': '2026-12', 'gross': '180.00', 'platform_fee': '36.00', 'net': '144.00', 'refunded': '10.00', 'invoices': 4},
      ],
      'recent_invoices': [
        {
          'number': 'INV-2026-000041',
          'kind': 'initial',
          'amount': '30.00',
          'currency': 'USD',
          'status': 'paid',
          'platform_fee': '6.00',
          'net': '24.00',
          'subscriber': 'Omar Trader',
          'plan': 'Monthly',
          'paid_at': '2026-12-20T09:00:00Z',
          'created_at': '2026-12-20T09:00:00Z',
        },
      ],
    };
