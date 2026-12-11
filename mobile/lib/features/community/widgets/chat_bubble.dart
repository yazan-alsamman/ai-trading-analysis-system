import 'package:flutter/material.dart';

import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../l10n/app_localizations.dart';
import '../models/chat_message.dart';

/// فقاعة رسالة بمحادثة خبير (R6c، خادم حقيقي): رسالتك بآخر السطر، رسالة الطرف
/// التاني بأولو (بالعربي بينعكسوا). تحت النص الوقت + "Edited"، وحالة رسالتك
/// (أيقونة + كلمة: Sending / Sent / Read / Not sent). محذوفة = "Message deleted".
/// عقدة semantics وحدة لكل فقاعة ("<name>, 14:05: … Sent"). ضغطة طويلة على
/// رسالتك = خيارات (تعديل / حذف). ما انبعتت: "Try again" تحتها.
class ChatBubble extends StatelessWidget {
  const ChatBubble({
    super.key,
    required this.message,
    required this.otherName,
    this.read = false,
    this.onRetry,
    this.onOptions,
  });

  final ChatMessage message;

  /// اسم الطرف التاني (الخبير، أو المشترك بلوحة الخبير)
  final String otherName;

  /// الطرف التاني قرأها ("Read" بدل "Sent"؛ آخر رسالة إلك بس)
  final bool read;
  final VoidCallback? onRetry;

  /// ضغطة طويلة: تعديل / حذف (null = ما في خيارات)
  final VoidCallback? onOptions;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final mine = message.fromMe;
    final time = Formatters.clock(message.createdAt.toLocal());
    final failed = message.status == ChatMessageStatus.failed;
    final deleted = message.deleted;
    final (statusIcon, statusWord, statusColor) = switch (message.status) {
      ChatMessageStatus.sending => (Icons.schedule_rounded, l10n.chatSending, c.fg3),
      ChatMessageStatus.sent when read => (Icons.done_all_rounded, l10n.chatRead, c.fg2),
      ChatMessageStatus.sent => (Icons.done_rounded, l10n.chatSent, c.fg3),
      ChatMessageStatus.failed => (Icons.error_outline_rounded, l10n.chatNotSent, c.danger),
    };
    final body = deleted ? l10n.chatDeleted : message.body;
    final spokenBody = message.edited ? '$body. ${l10n.chatEdited}' : body;
    const big = Radius.circular(AppRadii.lg);
    const small = Radius.circular(AppRadii.xs);

    final bubble = Semantics(
      container: true,
      label: mine
          ? l10n.chatMessageMine(time, spokenBody, deleted ? '' : statusWord).replaceFirst(RegExp(r'\. $'), '')
          : l10n.chatMessageTheirs(otherName, time, spokenBody),
      onLongPressHint: onOptions == null ? null : l10n.chatMessageOptions,
      onLongPress: onOptions,
      excludeSemantics: true,
      child: GestureDetector(
        onLongPress: onOptions,
        child: DecoratedBox(
          decoration: BoxDecoration(
            color: deleted ? c.inset : (mine ? c.selected : c.card),
            borderRadius: BorderRadiusDirectional.only(
              topStart: big,
              topEnd: big,
              bottomStart: mine ? big : small,
              bottomEnd: mine ? small : big,
            ),
            border: Border.all(color: failed ? c.danger : c.hairline),
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                if (deleted)
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(Icons.block_rounded, size: AppSizes.iconSm, color: c.fg3),
                      const SizedBox(width: AppSpacing.xxs),
                      Flexible(
                        child: Text(body, style: text.bodyMedium!.copyWith(color: c.fg2, fontStyle: FontStyle.italic)),
                      ),
                    ],
                  )
                else
                  Text(body, style: text.bodyLarge),
                const SizedBox(height: AppSpacing.xxs),
                Wrap(
                  spacing: AppSpacing.xxs,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(time, style: text.bodySmall),
                    if (message.edited) Text('· ${l10n.chatEdited}', style: text.bodySmall),
                    if (mine && !deleted) ...[
                      Icon(statusIcon, size: AppSizes.iconSm, color: statusColor),
                      Text(statusWord, style: text.bodySmall!.copyWith(color: failed ? c.danger : null)),
                    ],
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );

    return Align(
      alignment: mine ? AlignmentDirectional.centerEnd : AlignmentDirectional.centerStart,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * 0.82),
        child: Column(
          crossAxisAlignment: mine ? CrossAxisAlignment.end : CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            bubble,
            if (failed && onRetry != null)
              AppButton.ghost(label: l10n.tryAgain, icon: Icons.refresh_rounded, compact: true, onPressed: onRetry),
          ],
        ),
      ),
    );
  }
}
