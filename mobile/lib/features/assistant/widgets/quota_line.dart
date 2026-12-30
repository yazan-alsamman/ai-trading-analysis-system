import 'package:flutter/material.dart';

import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';
import '../models/assistant_models.dart';
import '../models/chart_analysis.dart';
import '../models/usage_quota.dart';

// ═══════════════════════════════════════════════════════════
// R7b: نصوص الحصة والأخطاء (تحليل الصور + الشات). الأوقات بتوقيت الجهاز.
// ═══════════════════════════════════════════════════════════

/// "Resets at 02:00." / "Resets tomorrow at 02:00." (توقيت الجهاز، الساعة من الخادم)
String quotaResetText(AppLocalizations l10n, DateTime resetAt, DateTime now) {
  final local = resetAt.toLocal();
  final today = now.toLocal();
  final sameDay = local.year == today.year && local.month == today.month && local.day == today.day;
  final time = Formatters.clock(local);
  return sameDay ? l10n.quotaResetsToday(time) : l10n.quotaResetsTomorrow(time);
}

/// الخطأ + وقت رجوع الحصة إذا الخادم قاله
String _withReset(AppLocalizations l10n, String text, DateTime? resetAt, DateTime now) =>
    resetAt == null ? text : '$text ${quotaResetText(l10n, resetAt, now)}';

String chartFailureText(AppLocalizations l10n, ChartAnalysisFailure failure, {required DateTime now}) =>
    switch (failure.kind) {
      ChartFailureKind.quota => _withReset(l10n, l10n.chartErrQuota, failure.resetAt, now),
      ChartFailureKind.tooLarge => l10n.chartErrTooLarge,
      ChartFailureKind.wrongType => l10n.chartErrWrongType,
      ChartFailureKind.tooSmall => l10n.chartErrTooSmall,
      ChartFailureKind.tooManyPixels => l10n.chartErrTooManyPixels,
      ChartFailureKind.invalidImage => l10n.chartErrInvalid,
      ChartFailureKind.notChart => l10n.chartErrNotChart,
      ChartFailureKind.couldNotAnalyse => l10n.chartErrCouldNot,
      ChartFailureKind.busy => _waitText(failure.retryAfter, l10n.chartErrBusyIn, l10n.chartErrBusy),
      ChartFailureKind.unavailable => l10n.chartErrUnavailable,
      ChartFailureKind.rateLimited => _rateLimitedText(l10n, failure.retryAfter),
      ChartFailureKind.timeout => l10n.chartErrTimeout,
      ChartFailureKind.takingLong => l10n.chartTakingLong,
      ChartFailureKind.offline => l10n.chartOffline,
      ChartFailureKind.generic => l10n.chartFailed,
    };

String chatFailureText(AppLocalizations l10n, ChatFailure failure, {required DateTime now}) => switch (failure.kind) {
      ChatFailureKind.quota => _withReset(l10n, l10n.chatErrQuota, failure.resetAt, now),
      ChatFailureKind.rephrase => l10n.apiErrRephrase,
      ChatFailureKind.blocked => l10n.apiErrBlocked,
      ChatFailureKind.invalid => l10n.chatErrInvalid,
      ChatFailureKind.unavailable => l10n.chatErrUnavailable,
      ChatFailureKind.busy => _waitText(failure.retryAfter, l10n.chatErrBusyIn, l10n.chatErrBusy),
      ChatFailureKind.rateLimited => _rateLimitedText(l10n, failure.retryAfter),
      ChatFailureKind.unknownInstrument => l10n.chatErrUnknownInstrument,
      ChatFailureKind.timeout => l10n.chatErrTimeout,
      ChatFailureKind.offline => l10n.chatErrOffline,
      ChatFailureKind.stopped => l10n.chatErrStopped,
      ChatFailureKind.generic => l10n.asstFailed,
    };

/// "busy, try again in N s" لما الخادم بعت `Retry-After`، وإلا بلا رقم
String _waitText(Duration? wait, String Function(String seconds) withSeconds, String without) =>
    wait == null || wait.inSeconds <= 0 ? without : withSeconds('${wait.inSeconds}');

String _rateLimitedText(AppLocalizations l10n, Duration? wait) =>
    wait == null || wait.inSeconds <= 0 ? l10n.apiErrRateLimited : l10n.apiErrRateLimitedIn(wait.inSeconds);

/// نوع الحصة (النص بيختلف بس). [signal]: فحص توصية، على حصة الشات نفسها
enum QuotaKind { chart, chat, signal }

String quotaText(AppLocalizations l10n, QuotaKind kind, UsageQuota quota, DateTime now) {
  if (quota.reached) {
    final reset = quotaResetText(l10n, quota.resetsAt, now);
    return switch (kind) {
      QuotaKind.chart => l10n.chartQuotaNone(reset),
      QuotaKind.chat => l10n.chatQuotaNone(reset),
      QuotaKind.signal => l10n.sdQuotaNone(reset),
    };
  }
  final remaining = '${quota.remaining}';
  final limit = '${quota.limit}';
  return switch (kind) {
    QuotaKind.chart => l10n.chartQuotaLeft(remaining, limit),
    QuotaKind.chat => l10n.chatQuotaLeft(remaining, limit),
    QuotaKind.signal => l10n.sdQuotaLeft(remaining, limit),
  };
}

/// سطر الحصة ("3 of 5 analyses left today"). [quota] null = الخادم ما قال →
/// ولا شي (ما منخمّن). خلصت = أيقونة ساعة رملية + وقت الرجوع (live region).
class QuotaLine extends StatelessWidget {
  const QuotaLine({super.key, required this.kind, required this.quota, required this.now, this.center = false});

  final QuotaKind kind;
  final UsageQuota? quota;
  final DateTime now;
  final bool center;

  @override
  Widget build(BuildContext context) {
    final quota = this.quota;
    if (quota == null) return const SizedBox.shrink();
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = quotaText(l10n, kind, quota, now);
    final style = context.textTheme.bodySmall!.copyWith(color: quota.reached ? c.fg : null);
    return Semantics(
      container: true,
      liveRegion: quota.reached,
      label: text,
      excludeSemantics: true,
      child: Row(
        mainAxisAlignment: center ? MainAxisAlignment.center : MainAxisAlignment.start,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            quota.reached ? Icons.hourglass_bottom_rounded : Icons.toll_outlined,
            size: AppSizes.iconSm,
            color: quota.reached ? c.warning : c.fg3,
          ),
          const SizedBox(width: AppSpacing.xs),
          Flexible(child: Text(text, style: style, textAlign: center ? TextAlign.center : TextAlign.start)),
        ],
      ),
    );
  }
}

/// سطر خطأ واحد (أيقونة + نص، live region)
class AssistantErrorLine extends StatelessWidget {
  const AssistantErrorLine({super.key, required this.text, this.icon = Icons.error_outline_rounded, this.warning = false});

  final String text;
  final IconData icon;
  final bool warning;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Semantics(
      container: true,
      liveRegion: true,
      label: text,
      excludeSemantics: true,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: AppSizes.iconMd, color: warning ? c.warning : c.danger),
          const SizedBox(width: AppSpacing.xs),
          Expanded(child: Text(text, style: context.textTheme.bodyMedium)),
        ],
      ),
    );
  }
}

/// معرفة الصيغة لمعاينة الصورة: "PNG · 1.2 MB" (أقل شي 0.1 MB)
String chartSizeText(AppLocalizations l10n, ChartDraft draft) {
  final mb = draft.sizeBytes / (1024 * 1024);
  final size = Formatters.trimZeros((mb < 0.1 ? 0.1 : mb).toStringAsFixed(1));
  final type = draft.type;
  return type == null ? l10n.chartFileSizeUnknownType(size) : l10n.chartFileSize(type.label, size);
}

/// سبب رفض الصورة قبل الإرسال
String chartProblemText(AppLocalizations l10n, ChartImageProblem problem) => switch (problem) {
      ChartImageProblem.tooLarge => l10n.chartErrTooLarge,
      ChartImageProblem.wrongType => l10n.chartErrWrongType,
      ChartImageProblem.unreadable => l10n.asstImageUnreadable,
    };
