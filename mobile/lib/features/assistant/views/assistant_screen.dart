import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../app/shell/widgets/back_to_home_button.dart';
import '../../../core/data/clock.dart';
import '../../../core/data/network_status.dart';
import '../../../core/format/text_direction.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/motion.dart';
import '../../../l10n/app_localizations.dart';
import '../../apex/view_models/apex_providers.dart';
import '../../signal_detector/widgets/signal_detector_tool_card.dart';
import '../models/assistant_models.dart';
import '../view_models/assistant_view_model.dart';
import '../view_models/chart_quota_view_model.dart';
import '../view_models/headline_check_view_model.dart';
import '../widgets/chart_analyze_panel.dart';
import '../widgets/chat_messages.dart';
import '../widgets/context_chip.dart';
import '../widgets/headline_check_card.dart';
import '../widgets/quota_line.dart';

/// R7b2: كم بيضل "Conversation will be cleared" + Undo قبل ما تنمسح المحادثة
const Duration kNewChatUndoWindow = Duration(seconds: 6);

/// تبويب Assistant (R7b، حقيقي دايمًا): فوق شريحة السياق (الأداة). المحادثة
/// الفاضية بتبلّش بزر "Analyze a chart image" (مع حصة الخادم)، وتحته 3
/// اقتراحات. بالنص المحادثة (قائمة كسولة)، وتحت حقل الكتابة مع حصة الأسئلة.
/// تحليل الصورة والشات ميزتين منفصلتين، كل وحدة بحصتها (D0 5).
class AssistantScreen extends ConsumerWidget {
  const AssistantScreen({super.key});

  /// "New conversation" (قرار المستخدم 2026-12-12): الرسائل بتضل ظاهرة طول ما
  /// الـ snackbar "Conversation will be cleared" ظاهر؛ Undo = بتضل؛ بتنمسح بس لما
  /// يخلص الـ snackbar (أو يتسكّر بغير Undo). الحصة ما بتتغيّر.
  void _newChat(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    // الـ notifier الحالي وقت ما يخلص الـ snackbar (الحساب ممكن يتبدّل بالنص)
    final container = ProviderScope.containerOf(context, listen: false);
    final ids = {for (final m in ref.read(assistantViewModelProvider).messages) m.id};
    if (ids.isEmpty) return;
    final messenger = ScaffoldMessenger.of(context)..hideCurrentSnackBar();
    messenger
        .showSnackBar(SnackBar(
          content: Text(l10n.asstWillClear),
          // بيخلص لحاله (snackbar مع action بيضل ظاهر افتراضيًا) حتى المسح يصير
          persist: false,
          duration: kNewChatUndoWindow,
          action: SnackBarAction(label: l10n.undo, onPressed: () {}),
        ))
        .closed
        .then((reason) {
      if (reason != SnackBarClosedReason.action) {
        container.read(assistantViewModelProvider.notifier).clearMessages(ids);
      }
    });
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final state = ref.watch(assistantViewModelProvider);
    final hasMessages = state.messages.isNotEmpty;
    // جواب جديد بينعلن للقارئ الصوتي (الكرت نفسه مش live region)
    ref.listen(assistantViewModelProvider.select((s) => s.messages), (previous, next) {
      if (next.length <= (previous?.length ?? 0)) return;
      final last = next.last;
      final String? spoken = switch (last) {
        AssistantReply() => l10n.asstAiName,
        ChartResultMessage() => l10n.chartResultTitle,
        _ => null,
      };
      if (spoken != null) {
        SemanticsService.sendAnnouncement(View.of(context), spoken, Directionality.of(context));
      }
    });
    // الحصة عدّى وقت رجوعها (00:00 UTC): قراءة جديدة من الخادم (بدون تخمين)
    ref.listen(clockProvider, (_, next) {
      final now = next.valueOrNull;
      if (now == null || ref.read(networkStatusProvider) == NetworkStatus.offline) return;
      if (quotaStale(ref.read(chartQuotaProvider).valueOrNull, now)) ref.read(chartQuotaProvider.notifier).refresh();
      if (quotaStale(ref.read(chatQuotaProvider).valueOrNull, now)) ref.read(chatQuotaProvider.notifier).refresh();
    });

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TabHeader(
              title: l10n.navAssistant,
              icon: Icons.smart_toy_outlined,
              actions: [
                // بالمحادثة كرت الأداة مخفي: نفس المدخل كزر بالرأس (مش الاتنين سوا)
                if (hasMessages)
                  IconButton(
                    tooltip: l10n.sdToolTitle,
                    constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                    icon: Icon(Icons.fact_check_outlined, color: context.colors.fg),
                    onPressed: () => context.pushSignalCheck(),
                  ),
                if (hasMessages)
                  IconButton(
                    tooltip: l10n.asstNewChat,
                    constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                    icon: Icon(Icons.add_comment_outlined, color: context.colors.fg),
                    onPressed: () => _newChat(context, ref),
                  ),
              ],
            ),
            Padding(
              padding: EdgeInsets.symmetric(horizontal: gutter),
              child: const Align(alignment: AlignmentDirectional.centerStart, child: ContextChip()),
            ),
            Expanded(
              child: hasMessages || state.replying ? _Conversation(state: state) : const _EmptyState(),
            ),
            const _Composer(),
          ],
        ),
      ),
    );
  }
}

/// المحادثة الفاضية: الزر الرئيسي (تحليل صورة شارت + الحصة، أو المعاينة) أول
/// شي، وبعدها "أو اسأل": سطر شرح + 3 اقتراحات (كل واحد بيبعت سؤاله مباشرة)
class _EmptyState extends ConsumerWidget {
  const _EmptyState();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);
    final symbol = ref.watch(assistantViewModelProvider.select((s) => s.contextSymbol));
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    final noQuestionsLeft = ref.watch(chatQuotaNowProvider)?.reached ?? false;
    final lang = Localizations.localeOf(context).languageCode == 'ar' ? 'ar' : 'en';
    final apexSuggestions = ref.watch(apexChatSuggestionsProvider(lang)).valueOrNull ?? const [];
    final suggestions = [
      (Icons.trending_up_rounded, symbol == null ? l10n.asstSuggestMovingGeneral : l10n.asstSuggestMoving(symbol)),
      (Icons.event_outlined, l10n.asstSuggestEvents),
      (Icons.newspaper_outlined, l10n.asstSuggestNews),
    ];

    return ListView(
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, AppSpacing.lg),
      children: [
        const ChartAnalyzePanel(),
        // فحص توصية: أداة تانية جنب تحليل الصورة (شاشتها لحالها، حصة الشات نفسها)
        const SizedBox(height: AppSpacing.sm),
        const SignalDetectorToolCard(),
        // أدوات المساعد: كرت لكل أداة، مرة وحدة (503 = كرت العناوين بيختفي مع مسافته)
        const _HeadlineCheckSlot(child: HeadlineCheckCard()),
        const SizedBox(height: AppSpacing.lg),
        Text(l10n.chartOrAsk, style: text.labelLarge!.copyWith(color: c.fg2)),
        const SizedBox(height: AppSpacing.sm),
        Row(
          children: [
            ExcludeSemantics(
              child: Container(
                width: AppSizes.iconLg + AppSpacing.md,
                height: AppSizes.iconLg + AppSpacing.md,
                decoration: BoxDecoration(color: c.forecastSoft, shape: BoxShape.circle),
                child: Icon(Icons.smart_toy_outlined, color: c.forecast, size: AppSizes.iconMd),
              ),
            ),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Semantics(
                header: true,
                child: Text(
                  symbol == null ? l10n.asstEmptyTitleGeneral : l10n.asstEmptyTitle(symbol),
                  style: text.titleMedium,
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.xxs),
        Text(l10n.asstEmptyBody, style: text.bodyMedium),
        const SizedBox(height: AppSpacing.xxs),
        Text(l10n.asstSessionNote, style: text.bodySmall!.copyWith(color: c.fg3)),
        const SizedBox(height: AppSpacing.md),
        for (final (i, (icon, label)) in suggestions.indexed) ...[
          if (i > 0) const SizedBox(height: AppSpacing.xs),
          FadeRise(
            index: i,
            child: OutlinedButton(
              onPressed: offline || noQuestionsLeft
                  ? null
                  : () {
                      AppHaptics.selection();
                      ref.read(assistantViewModelProvider.notifier).send(label);
                    },
              style: OutlinedButton.styleFrom(
                minimumSize: const Size.fromHeight(AppSizes.buttonHeight),
                padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
                alignment: AlignmentDirectional.centerStart,
                shape: const RoundedRectangleBorder(borderRadius: AppRadii.card),
                side: BorderSide(color: c.hairline),
                foregroundColor: c.fg,
              ),
              child: Row(
                children: [
                  Icon(icon, size: AppSizes.iconMd, color: c.forecast),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(child: Text(label, style: text.bodyLarge)),
                  Icon(Icons.arrow_forward_rounded, size: AppSizes.iconSm, color: c.fg3),
                ],
              ),
            ),
          ),
        ],
        if (apexSuggestions.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.md),
          Text(
            lang == 'ar' ? 'أسئلة GOLD APEX الحية' : 'GOLD APEX Live Prompts',
            style: text.labelLarge!.copyWith(color: c.accent),
          ),
          const SizedBox(height: AppSpacing.xs),
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xs,
            children: [
              for (final item in apexSuggestions)
                ActionChip(
                  avatar: Icon(Icons.auto_awesome_outlined, size: AppSizes.iconSm, color: c.accent),
                  label: Text(item.label),
                  onPressed: offline || noQuestionsLeft
                      ? null
                      : () {
                          AppHaptics.selection();
                          ref.read(assistantViewModelProvider.notifier).send(item.prompt);
                        },
                ),
            ],
          ),
        ],
      ],
    );
  }
}

/// كرت أداة تحت كرت تحليل الشارت، مع مسافة فوقه بس لما الأداة متاحة
class _HeadlineCheckSlot extends ConsumerWidget {
  const _HeadlineCheckSlot({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (!ref.watch(headlineCheckAvailableProvider)) return const SizedBox.shrink();
    return Padding(padding: const EdgeInsets.only(top: AppSpacing.md), child: child);
  }
}

/// عنصر بالقائمة: رسالة، "عم يكتب"، أو معاينة الصورة
sealed class _Item {
  const _Item();
}

final class _MessageItem extends _Item {
  const _MessageItem(this.message);

  final ChatMessage message;
}

final class _TypingItem extends _Item {
  const _TypingItem();
}

final class _DraftItem extends _Item {
  const _DraftItem();
}

/// المحادثة: قائمة كسولة معكوسة (آخر رسالة دايمًا تحت جنب حقل الكتابة)؛
/// الأجوبة الطويلة ما بتجمّد القائمة (بينبنى بس الظاهر)
class _Conversation extends ConsumerWidget {
  const _Conversation({required this.state});

  final AssistantState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final gutter = AppSpacing.gutter(context);
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
    final vm = ref.read(assistantViewModelProvider.notifier);
    final items = <_Item>[
      for (final m in state.messages) _MessageItem(m),
      if (state.replying) const _TypingItem(),
      // الصورة المختارة (معاينة / تحليل) أحدث شي، جنب حقل الكتابة
      if (state.draft != null) const _DraftItem(),
    ];

    return ListView.builder(
      reverse: true,
      keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.md),
      itemCount: items.length,
      itemBuilder: (_, i) {
        final item = items[items.length - 1 - i];
        final Widget child = switch (item) {
          _TypingItem() => const TypingIndicator(),
          _DraftItem() => const ChartAnalyzePanel(showAction: false),
          _MessageItem(:final message) => switch (message) {
              UserText() => UserBubble(
                  message: message,
                  now: now,
                  onRetry: state.replying ? null : () => vm.retry(message.id),
                ),
              UserImage() => UserImageBubble(message: message),
              AssistantReply() => FadeRise(child: AssistantBubble(reply: message)),
              ChartResultMessage() => FadeRise(child: ChartResultCard(message: message)),
            },
        };
        final key = switch (item) {
          _MessageItem(:final message) => ValueKey(message.id),
          _TypingItem() => const ValueKey('typing'),
          _DraftItem() => const ValueKey('draft'),
        };
        return Padding(key: key, padding: const EdgeInsets.only(top: AppSpacing.md), child: child);
      },
    );
  }
}

/// حقل الكتابة: إرفاق صورة شارت، النص، وإرسال (بيصير "Stop" وقت الجواب). فوقه
/// حصة الأسئلة من الخادم. بدون اتصال: معطّل مع سطر شرح.
class _Composer extends ConsumerStatefulWidget {
  const _Composer();

  @override
  ConsumerState<_Composer> createState() => _ComposerState();
}

class _ComposerState extends ConsumerState<_Composer> {
  final _controller = TextEditingController();

  /// openapi `ChatTurn.content` ≤ 2000
  static const int maxLength = 2000;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _send() {
    final text = _controller.text;
    if (text.trim().isEmpty) return;
    AppHaptics.selection();
    _controller.clear();
    setState(() {});
    ref.read(assistantViewModelProvider.notifier).send(text);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final replying = ref.watch(assistantViewModelProvider.select((s) => s.replying));
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    final quota = ref.watch(chatQuotaNowProvider);
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
    final noneLeft = quota?.reached ?? false;
    final canAttach = canAttachChart(ref);
    final canSend = !offline && !replying && !noneLeft && _controller.text.trim().isNotEmpty;

    return DecoratedBox(
      decoration: BoxDecoration(
        color: c.canvas,
        border: Border(top: BorderSide(color: c.hairline)),
      ),
      child: Padding(
        padding: EdgeInsetsDirectional.fromSTEB(gutter - AppSpacing.sm, AppSpacing.xs, gutter - AppSpacing.sm, AppSpacing.xs),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (offline)
              Padding(
                padding: const EdgeInsetsDirectional.fromSTEB(AppSpacing.sm, 0, AppSpacing.sm, AppSpacing.xs),
                child: Text(l10n.asstOffline, style: context.textTheme.bodySmall!.copyWith(color: c.warning)),
              )
            else if (quota != null)
              Padding(
                padding: const EdgeInsetsDirectional.fromSTEB(AppSpacing.sm, 0, AppSpacing.sm, AppSpacing.xs),
                child: QuotaLine(kind: QuotaKind.chat, quota: quota, now: now),
              ),
            Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                IconButton(
                  tooltip: l10n.asstAttach,
                  constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                  icon: Icon(Icons.add_photo_alternate_outlined, color: canAttach ? c.fg2 : c.fgDisabled),
                  onPressed: canAttach ? () => pickChartImage(context, ref) : null,
                ),
                Expanded(
                  child: TextField(
                    controller: _controller,
                    enabled: !offline,
                    minLines: 1,
                    maxLines: 4,
                    maxLength: maxLength,
                    textCapitalization: TextCapitalization.sentences,
                    textInputAction: TextInputAction.send,
                    // R7b2: اتجاه الحقل من أول حرف قوي بالمكتوب (فاضي = اتجاه الشاشة)
                    textDirection: textDirectionFor(_controller.text, Directionality.of(context)),
                    decoration: InputDecoration(hintText: l10n.asstHint, hintMaxLines: 8, counterText: ''),
                    onChanged: (_) => setState(() {}),
                    onSubmitted: (_) => canSend ? _send() : null,
                  ),
                ),
                const SizedBox(width: AppSpacing.xxs),
                if (replying)
                  IconButton(
                    tooltip: l10n.asstStop,
                    constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                    icon: Icon(Icons.stop_circle_outlined, color: c.fg),
                    onPressed: () {
                      AppHaptics.selection();
                      ref.read(assistantViewModelProvider.notifier).stop();
                    },
                  )
                else
                  IconButton.filled(
                    tooltip: l10n.asstSend,
                    constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                    style: IconButton.styleFrom(
                      backgroundColor: c.primaryAction,
                      foregroundColor: c.onPrimaryAction,
                      disabledBackgroundColor: c.pressed,
                      disabledForegroundColor: c.fgDisabled,
                    ),
                    icon: const Icon(Icons.arrow_upward_rounded),
                    onPressed: canSend ? _send : null,
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
