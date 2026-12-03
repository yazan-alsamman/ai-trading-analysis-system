import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/formatters.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../l10n/app_localizations.dart';
import '../../risk/models/risk_limits.dart';
import '../../risk/models/trade_sizing.dart';
import '../models/assistant_models.dart';
import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_config.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';

/// مصدر أجوبة المساعد - بيتبدّل بتنفيذ API (الخادم بينادي النموذج الحقيقي،
/// والمفاتيح ما بتوصل للجهاز أبدًا). الجواب بلغة [languageCode].
abstract interface class AssistantRepository {
  /// [kind] معروف لما السؤال من الاقتراحات، وإلا المصدر بيصنّف لحاله
  Future<AssistantAnswer> ask(
    String question, {
    ReplyKind? kind,
    required AssistantContext context,
    required String languageCode,
  });
}

/// مساعد قواعد (مش نموذج لغوي): بيصنّف السؤال بكلمات مفتاحية وبيجاوب من
/// بيانات السياق بس (السعر، رأي النموذج، حدود المخاطرة). كل جواب "Simulated".
class RuleBasedAssistantRepository implements AssistantRepository {
  RuleBasedAssistantRepository({this.latency = Duration.zero});

  final Duration latency;

  static final _explainWords = RegExp(r'explain|analys|summar|read|signal|اشرح|تحليل|حلل|ملخص|رأي|إشارة', caseSensitive: false);
  static final _invalidateWords = RegExp(r'invalid|wrong|cancel|break|يبطل|إلغاء|يلغي|يفشل|خطأ', caseSensitive: false);
  static final _riskWords = RegExp(r'risk|size|capital|lot|stop|مخاطر|حجم|رأس المال|وقف', caseSensitive: false);

  static ReplyKind classify(String question) {
    if (_invalidateWords.hasMatch(question)) return ReplyKind.invalidate;
    if (_riskWords.hasMatch(question)) return ReplyKind.risk;
    if (_explainWords.hasMatch(question)) return ReplyKind.explain;
    return ReplyKind.unknown;
  }

  Future<void> _wait() async {
    if (latency > Duration.zero) await Future<void>.delayed(latency);
  }

  @override
  Future<AssistantAnswer> ask(
    String question, {
    ReplyKind? kind,
    required AssistantContext context,
    required String languageCode,
  }) async {
    await _wait();
    final l10n = AppLocalizations(Locale(languageCode));
    final resolved = kind ?? classify(question);
    final instrument = context.instrument;
    if (instrument == null && resolved != ReplyKind.unknown) {
      return AssistantAnswer(kind: resolved, text: l10n.asstNoContext);
    }
    final best = context.read?.best;
    final text = switch (resolved) {
      ReplyKind.explain when best == null => l10n.asstExplainNone(instrument!.symbol),
      ReplyKind.explain => l10n.asstExplain(
          instrument!.symbol,
          best!.timeframe.label,
          best.direction.label(l10n),
          Formatters.percent(best.probability),
          '${context.read!.agreeing}',
          '${context.read!.analysed}',
          instrument.format(best.entryZone.mid),
          instrument.format(best.stopLossZone.mid),
          instrument.format(best.takeProfitZone.mid),
          '1:${Formatters.trimZeros(best.riskReward.toStringAsFixed(1))}',
        ),
      ReplyKind.invalidate when best == null => l10n.asstInvalidateNone(instrument!.symbol),
      ReplyKind.invalidate => l10n.asstInvalidate(
          instrument!.format(best!.stopLossZone.mid),
          Formatters.clock(best.validUntil.toUtc()),
        ),
      ReplyKind.risk => _risk(l10n, context),
      ReplyKind.chart || ReplyKind.unknown => l10n.asstUnknown,
    };
    return AssistantAnswer(kind: resolved == ReplyKind.chart ? ReplyKind.unknown : resolved, text: text);
  }

  String _risk(AppLocalizations l10n, AssistantContext context) {
    final instrument = context.instrument!;
    final best = context.read?.best;
    if (best == null) return l10n.asstRiskNone(instrument.symbol);
    final limits = context.limits;
    if (!limits.hasCapital) return l10n.asstRiskNoCapital;
    final result = computeTradeSize(
      instrument: instrument,
      capital: limits.capital,
      riskPct: limits.maxRiskPerTradePct,
      entry: best.entryZone.mid,
      stop: best.stopLossZone.mid,
      target: best.takeProfitZone.mid,
      maxRiskPerTradePct: limits.maxRiskPerTradePct,
    );
    if (result is! TradeSize) return l10n.asstRiskNone(instrument.symbol);
    return l10n.asstRisk(
      Formatters.money(limits.capital!, RiskLimits.currency),
      Formatters.plainPercent(limits.maxRiskPerTradePct),
      Formatters.grouped(result.pips, decimals: 1),
      Formatters.grouped(result.units),
      Formatters.money(result.moneyAtRisk, RiskLimits.currency),
    );
  }
}

/// المساعد الحقيقي: `POST /ai/chat` (Gemini بالخادم، مع سياق السعر والأخبار
/// والأحداث من قاعدة البيانات - docs/ai-chat.md). المفاتيح ما بتوصل للجهاز.
/// الخادم ما بيشوف رأي الاستراتيجية بالتطبيق، فالجواب من سياقه هو.
/// 503 (النموذج مطفأ أو مشغول) أو 429 `quota_exceeded` → جواب القواعد مع سطر بيقول ليش.
class ApiAssistantRepository implements AssistantRepository {
  ApiAssistantRepository(this._client, {AssistantRepository? fallback})
      : _fallback = fallback ?? RuleBasedAssistantRepository();

  final ApiClient _client;
  final AssistantRepository _fallback;

  /// حد الخادم لطول السؤال
  static const int maxChars = 2000;

  @override
  Future<AssistantAnswer> ask(
    String question, {
    ReplyKind? kind,
    required AssistantContext context,
    required String languageCode,
  }) async {
    final trimmed = question.trim();
    final text = trimmed.length > maxChars ? trimmed.substring(0, maxChars) : trimmed;
    try {
      return await _client.post<AssistantAnswer>(
        '/ai/chat',
        body: {
          'messages': [
            {'role': 'user', 'content': text},
          ],
          'language': languageCode == 'ar' ? 'ar' : 'en',
        },
        decode: (raw) {
          final json = Json.from(raw);
          final reply = json?.string('reply')?.trim();
          if (json == null || reply == null || reply.isEmpty) {
            throw const ApiException(ApiErrorKind.server, message: 'Chat response without a reply');
          }
          final disclaimer = json.string('disclaimer')?.trim();
          return AssistantAnswer(
            kind: kind ?? ReplyKind.unknown,
            text: disclaimer == null || disclaimer.isEmpty ? reply : '$reply\n\n$disclaimer',
            simulated: false,
          );
        },
      );
    } on ApiException catch (e) {
      final String? why;
      if (e.kind == ApiErrorKind.server && e.statusCode == 503) {
        why = 'unavailable';
      } else if (e.kind == ApiErrorKind.rateLimited && e.code == 'quota_exceeded') {
        // 429 الحصة اليومية: detail = {code: quota_exceeded, ...} - حد الطلبات العام ما إله رمز
        why = 'quota';
      } else {
        why = null;
      }
      if (why == null) rethrow;
      final l10n = AppLocalizations(Locale(languageCode));
      final local = await _fallback.ask(question, kind: kind, context: context, languageCode: languageCode);
      final note = why == 'quota' ? l10n.asstQuotaUsed : l10n.asstModelUnavailable;
      return AssistantAnswer(kind: local.kind, text: '$note\n\n${local.text}', chart: local.chart);
    }
  }
}

final assistantRepositoryProvider = Provider<AssistantRepository>(
  (ref) => apiSource(
    ref,
    ApiFeature.assistant,
    simulated: () => RuleBasedAssistantRepository(latency: const Duration(milliseconds: 900)),
    real: () => ApiAssistantRepository(ref.watch(apiClientProvider)),
  ),
);
