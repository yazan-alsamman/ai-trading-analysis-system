import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';
import '../models/workspace.dart';
import '../view_models/workspace_sync_view_model.dart';

/// MOBILE-WORKSPACES: سطر صغير بـ sheet المؤشرات «مساحة العمل: <الاسم>» → قائمة
/// مساحات المستخدم بالاسم. المزامنة مش شغّالة (ما في حساب، بلا اتصال، 503) =
/// ما بيطلع شي.
class WorkspacePickerTile extends ConsumerWidget {
  const WorkspacePickerTile({super.key, required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final sync = ref.watch(workspaceSyncProvider(symbol));
    if (!sync.available) return const SizedBox.shrink();
    final l10n = AppLocalizations.of(context)!;
    return ListTile(
      contentPadding: EdgeInsets.zero,
      leading: Icon(Icons.dashboard_customize_outlined, color: context.colors.fg2),
      title: Text(l10n.workspaceLabel(sync.activeName ?? ''), style: context.textTheme.titleSmall),
      trailing: const Icon(Icons.expand_more_rounded),
      onTap: () => showWorkspacePicker(context, symbol: symbol),
    );
  }
}

Future<void> showWorkspacePicker(BuildContext context, {required String symbol}) {
  AppHaptics.light();
  return showModalBottomSheet<void>(
    useRootNavigator: true,
    context: context,
    sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    useSafeArea: true,
    showDragHandle: true,
    isScrollControlled: true,
    builder: (_) => WorkspacePickerSheet(symbol: symbol),
  );
}

class WorkspacePickerSheet extends ConsumerWidget {
  const WorkspacePickerSheet({super.key, required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    final sync = ref.watch(workspaceSyncProvider(symbol));

    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          Semantics(header: true, child: Text(l10n.workspacePickerTitle, style: text.titleLarge)),
          const SizedBox(height: AppSpacing.xs),
          for (final WorkspaceSummary w in sync.workspaces)
            ListTile(
              contentPadding: EdgeInsets.zero,
              selected: w.id == sync.activeId,
              title: Text(w.name, style: text.titleSmall),
              subtitle: w.isDefault ? Text(l10n.workspaceDefault, style: text.bodySmall) : null,
              trailing: w.id == sync.activeId ? Icon(Icons.check_rounded, color: context.colors.accent) : null,
              onTap: () {
                AppHaptics.selection();
                ref.read(workspaceSyncProvider(symbol).notifier).select(w.id).ignore();
                Navigator.of(context).pop();
              },
            ),
          const SizedBox(height: AppSpacing.xs),
          Text(l10n.workspacePickerNote, style: text.bodySmall),
        ],
      ),
    );
  }
}
