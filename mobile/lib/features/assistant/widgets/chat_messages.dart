import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/format/formatters.dart';
import '../../../core/format/simple_markdown.dart';
import '../../../core/format/text_direction.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/markdown_text.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../l10n/app_localizations.dart';
import '../models/assistant_models.dart';
import '../view_models/assistant_view_model.dart';
import 'chart_result_parts.dart';
import 'quota_line.dart';

// ═══════════════════════════════════════════════════════════
// R7b: رسائل المحادثة. كل رسالة عقدة صوتية وحدة فيها المرسل والوقت (توقيت
// الجهاز). نص المساعد قابل للتحديد والنسخ. بنفسجي = ناتج نموذج.
// ═══════════════════════════════════════════════════════════

/// "14:05" بتوقيت الجهاز
String messageTime(DateTime time) => Formatters.clock(time.toLocal());

/// سؤال المستخدم: فقاعة بآخر السطر + الوقت؛ عم ينبعت / ما انبعت + السبب + Try again
class UserBubble extends StatelessWidget {
  const UserBubble({super.key, required this.message, required this.now, this.onRetry});

  final UserText message;
  final DateTime now;

  /// null = ما في Try again (عم يستنّى سؤال تاني)
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    final time = messageTime(message.createdAt);
    final failed = message.status == ChatSendStatus.failed;
    final failure = message.failure;
    final status = switch (message.status) {
      ChatSendStatus.sending => l10n.asstSending,
      ChatSendStatus.failed => l10n.asstNotSent,
      ChatSendStatus.sent => null,
    };

    return _EndAligned(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Semantics(
            container: true,
            label: [
              l10n.asstMessageSpoken(l10n.commentAuthorYou, time, message.text),
              if (status != null) status,
            ].join('. '),
            excludeSemantics: true,
            child: DecoratedBox(
              decoration: BoxDecoration(
                color: c.selected,
                borderRadius: const BorderRadiusDirectional.only(
                  topStart: Radius.circular(AppRadii.lg),
                  topEnd: Radius.circular(AppRadii.lg),
                  bottomStart: Radius.circular(AppRadii.lg),
                  bottomEnd: Radius.circular(AppRadii.xs),
                ),
                border: Border.all(color: failed ? c.danger : c.hairline),
              ),
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // R7b2: اتجاه الرسالة من أول حرف قوي فيها، مش من لغة التطبيق
                    Builder(builder: (context) {
                      final direction = textDirectionFor(message.text, Directionality.of(context));
                      return Text(
                        isolateNumbersForRtl(message.text, direction),
                        style: text.bodyLarge,
                        textDirection: direction,
                        textAlign: TextAlign.start,
                      );
                    }),
                    const SizedBox(height: AppSpacing.xxs),
                    Text(
                      [time, if (status != null) status].join(' · '),
                      style: text.labelSmall!.copyWith(color: failed ? c.danger : c.fg3),
                    ),
                  ],
                ),
              ),
            ),
          ),
          if (failed && failure != null) ...[
            const SizedBox(height: AppSpacing.xs),
            AssistantErrorLine(text: chatFailureText(l10n, failure, now: now)),
            if (onRetry != null)
              AppButton.ghost(label: l10n.tryAgain, icon: Icons.refresh_rounded, compact: true, onPressed: onRetry),
          ],
        ],
      ),
    );
  }
}

/// صورة شارت بعتها المستخدم (ملف الـ picker، مش نسخة)
class UserImageBubble extends StatelessWidget {
  const UserImageBubble({super.key, required this.message});

  final UserImage message;

  static const double height = 160;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final placeholder = Container(
      width: height * 1.4,
      height: height,
      color: c.inset,
      child: Icon(Icons.image_outlined, color: c.fg3, size: AppSizes.iconLg),
    );
    return _EndAligned(
      child: Semantics(
        image: true,
        label: '${l10n.asstChartImage}, ${messageTime(message.createdAt)}',
        child: ClipRRect(
          borderRadius: AppRadii.heroCard,
          child: Consumer(
            builder: (context, ref, _) => Image.file(
              File(message.path),
              height: height,
              // فكّ الصورة على حجم العرض بس؛ H5b: أصغر كمان بالـ Low data mode
              cacheHeight: imageDecodeSize(height, MediaQuery.devicePixelRatioOf(context), ref.watch(lowDataImageScaleProvider)),
              fit: BoxFit.cover,
              errorBuilder: (_, __, ___) => placeholder,
            ),
          ),
        ),
      ),
    );
  }
}

class _EndAligned extends StatelessWidget {
  const _EndAligned({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: AlignmentDirectional.centerEnd,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * 0.85),
        child: child,
      ),
    );
  }
}

/// صورة المساعد بالمحادثة: راس روبوت بدائرة بنفسجية خفيفة (ناتج نموذج). زخرفة.
class AssistantAvatar extends StatelessWidget {
  const AssistantAvatar({super.key});

  static const double size = 24;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return ExcludeSemantics(
      child: Container(
        width: size,
        height: size,
        decoration: BoxDecoration(color: c.forecastSoft, shape: BoxShape.circle),
        child: Icon(Icons.smart_toy_outlined, size: AppSizes.iconSm, color: c.forecast),
      ),
    );
  }
}

/// جواب المساعد: كرت بأول السطر (صورة المساعد + الاسم + الوقت)، النص قابل
/// للتحديد، وتحت نص "مش نصيحة" تبع الخادم (أو NotAdviceNotice إذا ما بعته).
/// R7b2: النص Markdown بسيط ([MarkdownText])، وكل فقرة باتجاهها هي.
class AssistantBubble extends StatelessWidget {
  const AssistantBubble({super.key, required this.reply});

  final AssistantReply reply;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final time = messageTime(reply.createdAt);
    final heading = [l10n.asstAiName, if (reply.symbol != null) reply.symbol!].join(' · ');
    final disclaimer = reply.disclaimer;

    return Align(
      alignment: AlignmentDirectional.centerStart,
      child: Semantics(
        container: true,
        label: [
          l10n.asstMessageSpoken(heading, time, plainMarkdown(reply.text)),
          disclaimer ?? l10n.notAdviceNotice,
        ].join('. '),
        excludeSemantics: true,
        child: Material(
          color: c.card,
          shape: RoundedRectangleBorder(borderRadius: AppRadii.heroCard, side: BorderSide(color: c.hairline)),
          clipBehavior: Clip.antiAlias,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(AppSpacing.md, AppSpacing.sm, AppSpacing.md, 0),
                child: Row(
                  children: [
                    const AssistantAvatar(),
                    const SizedBox(width: AppSpacing.xs),
                    Expanded(child: Text(heading, style: text.labelLarge!.copyWith(color: c.forecast))),
                    Text(time, style: text.labelSmall!.copyWith(color: c.fg3)),
                  ],
                ),
              ),
              Padding(
                padding: const EdgeInsets.all(AppSpacing.md),
                child: MarkdownText(reply.text, style: text.bodyLarge!.copyWith(height: 1.5), semantics: false),
              ),
              ColoredBox(
                color: c.inset,
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.xs),
                  child: disclaimer != null
                      ? Text(
                          disclaimer,
                          style: text.bodySmall!.copyWith(color: c.fg3),
                          textDirection: textDirectionFor(disclaimer, Directionality.of(context)),
                        )
                      : const NotAdviceNotice(),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// نتيجة تحليل صورة بالمحادثة: مختصرة (الفكرة + الاتجاه + أول سطور الملخص)
/// + "View analysis" للشاشة الكاملة. ما بتنبعت للشات.
class ChartResultCard extends ConsumerWidget {
  const ChartResultCard({super.key, required this.message});

  final ChartResultMessage message;

  /// "حذف" → تأكيد ("لا يمكن التراجع") → `DELETE`؛ الكرت بيروح من المحادثة.
  /// الفشل = سبب الخادم بـ snackbar والكرت بيضل.
  Future<void> _delete(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    final ok = await showDialog<bool>(
          context: context,
          animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
          builder: (dialog) => AlertDialog(
            title: Text(l10n.chartDeleteTitle),
            content: Text(l10n.chartDeleteBody),
            actions: [
              TextButton(onPressed: () => Navigator.of(dialog).pop(false), child: Text(l10n.cancel)),
              TextButton(
                onPressed: () => Navigator.of(dialog).pop(true),
                style: TextButton.styleFrom(foregroundColor: dialog.colors.danger),
                child: Text(l10n.chartDelete),
              ),
            ],
          ),
        ) ??
        false;
    if (!ok) return;
    String text;
    try {
      await ref.read(assistantViewModelProvider.notifier).deleteChartAnalysis(message.id);
      text = l10n.chartDeleted;
    } catch (error) {
      text = apiErrorText(l10n, error);
    }
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(text)));
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final result = message.result;
    final time = messageTime(message.createdAt);
    final instrument = chartInstrumentLine(result);
    final heading = [l10n.chartResultTitle, if (instrument != null) instrument].join(' · ');
    final idea = result.idea;
    final trend = result.trend;
    final summary = result.summary;
    final spoken = [
      l10n.asstMessageSpoken(l10n.asstAiName, time, heading),
      if (idea != null) chartActionLabel(l10n, idea.action),
      if (trend != null) chartTrendText(l10n, trend, result.trendStrength),
      if (summary != null) plainMarkdown(summary),
      if (result.cached) l10n.chartStored,
    ].join('. ');

    return Align(
      alignment: AlignmentDirectional.centerStart,
      child: Material(
        color: c.card,
        shape: RoundedRectangleBorder(borderRadius: AppRadii.heroCard, side: BorderSide(color: c.hairline)),
        clipBehavior: Clip.antiAlias,
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.md),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                    child: Semantics(
                      container: true,
                      label: spoken,
                      excludeSemantics: true,
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              const AssistantAvatar(),
                              const SizedBox(width: AppSpacing.xs),
                              Expanded(child: Text(heading, style: text.labelLarge!.copyWith(color: c.forecast))),
                              Text(time, style: text.labelSmall!.copyWith(color: c.fg3)),
                            ],
                          ),
                          if (idea != null || trend != null) ...[
                            const SizedBox(height: AppSpacing.sm),
                            Wrap(
                              spacing: AppSpacing.sm,
                              runSpacing: AppSpacing.xs,
                              crossAxisAlignment: WrapCrossAlignment.center,
                              children: [
                                if (idea != null) ChartBiasBadge(idea.action),
                                if (trend != null) ChartTrendText(trend: trend, strength: result.trendStrength),
                              ],
                            ),
                          ],
                          if (summary != null) ...[
                            const SizedBox(height: AppSpacing.sm),
                            Builder(builder: (context) {
                              final plain = plainMarkdown(summary);
                              final direction = textDirectionFor(plain, Directionality.of(context));
                              return Text(
                                isolateNumbersForRtl(plain, direction),
                                style: text.bodyMedium,
                                maxLines: 3,
                                overflow: TextOverflow.ellipsis,
                                textDirection: direction,
                              );
                            }),
                          ],
                          if (result.cached) ...[
                            const SizedBox(height: AppSpacing.xs),
                            Text(l10n.chartStored, style: text.labelSmall!.copyWith(color: c.fg3)),
                          ],
                        ],
                      ),
                    ),
                  ),
                  PopupMenuButton<VoidCallback>(
                    tooltip: l10n.chartMore,
                    icon: Icon(Icons.more_vert_rounded, color: c.fg2),
                    onSelected: (action) => action(),
                    itemBuilder: (_) => [
                      PopupMenuItem(value: () => _delete(context, ref), child: Text(l10n.chartDelete)),
                    ],
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.sm),
              AppButton.secondary(
                label: l10n.chartViewAnalysis,
                icon: Icons.query_stats_rounded,
                expand: true,
                onPressed: () => context.pushChartAnalysis(result.id),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// "المساعد عم يكتب": 3 نقاط (الحلقة الوحيدة المسموحة بالتطبيق). مع تقليل
/// الحركة: نص ثابت. الجواب مش streaming، فهاد هو مؤشّر الانتظار.
class TypingIndicator extends StatefulWidget {
  const TypingIndicator({super.key});

  @override
  State<TypingIndicator> createState() => _TypingIndicatorState();
}

class _TypingIndicatorState extends State<TypingIndicator> with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(vsync: this, duration: AppMotion.typingLoop);

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (context.reduceMotion) {
      _controller.stop();
    } else if (!_controller.isAnimating) {
      _controller.repeat();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final Widget dots = context.reduceMotion
        ? Text('…', style: context.textTheme.titleMedium!.copyWith(color: c.forecast))
        : AnimatedBuilder(
            animation: _controller,
            builder: (context, _) => Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                for (var i = 0; i < 3; i++) ...[
                  if (i > 0) const SizedBox(width: AppSpacing.xxs),
                  Opacity(
                    opacity: 0.3 + 0.7 * _pulse((_controller.value - i * 0.18) % 1),
                    child: Container(
                      width: AppSpacing.xs,
                      height: AppSpacing.xs,
                      decoration: BoxDecoration(color: c.forecast, shape: BoxShape.circle),
                    ),
                  ),
                ],
              ],
            ),
          );

    return Semantics(
      liveRegion: true,
      label: l10n.asstReplying,
      excludeSemantics: true,
      child: Align(
        alignment: AlignmentDirectional.centerStart,
        child: DecoratedBox(
          decoration: BoxDecoration(
            color: c.card,
            borderRadius: AppRadii.heroCard,
            border: Border.all(color: c.hairline),
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const AssistantAvatar(),
                const SizedBox(width: AppSpacing.sm),
                dots,
                const SizedBox(width: AppSpacing.sm),
                Flexible(child: Text(l10n.asstReplying, style: context.textTheme.bodySmall)),
              ],
            ),
          ),
        ),
      ),
    );
  }

  /// نبضة ناعمة 0→1→0 بأول نص الدورة (بدون linear)
  static double _pulse(double t) {
    if (t > 0.5) return 0;
    return Curves.easeInOut.transform(t < 0.25 ? t * 4 : (0.5 - t) * 4);
  }
}
