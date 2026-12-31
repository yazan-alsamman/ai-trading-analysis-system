import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/markdown_text.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/settings_group.dart';
import '../../../l10n/app_localizations.dart';
import '../../community/models/expert.dart';
import '../../community/widgets/expert_card.dart';
import '../models/studio_models.dart';
import '../view_models/studio_view_models.dart';
import '../widgets/studio_widgets.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-EXPERT-STUDIO: «الملف التعريفي» (`GET/PUT /me/expert-profile`)
// ═══════════════════════════════════════════════════════════
//
// 404 = ما في ملف: حالة فاضية + «إنشاء الملف التعريفي» بتفتح نفس النموذج فاضي
// (أول PUT بيعمله). الـ PUT بيستبدل كل الحقول، فمنبعتها كلها. 422 → الرسالة تحت
// الحقل (آخر جزء من `loc`) + سطر عام.

class StudioProfileScreen extends ConsumerStatefulWidget {
  const StudioProfileScreen({super.key});

  @override
  ConsumerState<StudioProfileScreen> createState() => _StudioProfileScreenState();
}

class _StudioProfileScreenState extends ConsumerState<StudioProfileScreen> {
  final _formKey = GlobalKey<FormState>();
  final _headline = TextEditingController();
  final _bio = TextEditingController();
  final _hint = TextEditingController();
  Set<String> _markets = {};
  Set<String> _languages = {};
  bool _chat = true;
  bool _listed = true;

  /// النموذج معبّى (من الخادم، أو فاضي بعد «إنشاء»)
  bool _ready = false;
  bool _creating = false;
  bool _dirty = false;
  bool _saving = false;
  bool _preview = false;
  Map<String, String> _fieldErrors = const {};

  @override
  void initState() {
    super.initState();
    for (final c in [_headline, _bio, _hint]) {
      c.addListener(_changed);
    }
  }

  @override
  void dispose() {
    _headline.dispose();
    _bio.dispose();
    _hint.dispose();
    super.dispose();
  }

  void _changed() {
    if (!_ready) return;
    setState(() {
      _dirty = true;
      _fieldErrors = const {};
    });
  }

  void _fill(ExpertOwnProfile p) {
    _ready = false;
    _headline.text = p.headline;
    _bio.text = p.bio;
    _hint.text = p.responseTimeHint ?? '';
    _markets = {...p.markets};
    _languages = {...p.languages};
    _chat = p.chatEnabled;
    _listed = p.isListed;
    _ready = true;
    _dirty = false;
  }

  ExpertOwnProfile get _draft => ExpertOwnProfile(
        headline: _headline.text,
        bio: _bio.text,
        markets: [for (final m in kExpertMarkets) if (_markets.contains(m)) m],
        languages: [for (final l in kExpertLanguages) if (_languages.contains(l)) l],
        chatEnabled: _chat,
        responseTimeHint: _hint.text,
        isListed: _listed,
      );

  Future<void> _save() async {
    final l10n = AppLocalizations.of(context)!;
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() => _saving = true);
    try {
      final saved = await ref.read(studioProfileProvider.notifier).save(_draft);
      if (!mounted) return;
      setState(() {
        _fill(saved);
        _creating = false;
      });
      showStudioSnack(context, l10n.studioSaved);
    } on Object catch (e) {
      if (!mounted) return;
      setState(() => _fieldErrors = e is ApiException ? e.fieldErrors : const {});
      showStudioSnack(context, studioErrorText(l10n, e));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  void _toggle(Set<String> set, String code) {
    setState(() {
      if (!set.remove(code)) set.add(code);
      _dirty = true;
    });
  }

  String? _lengthError(String? v, int max, {bool required = false}) {
    final l10n = AppLocalizations.of(context)!;
    final text = v?.trim() ?? '';
    if (required && text.isEmpty) return l10n.studioHeadlineRequired;
    if (text.length > max) return l10n.studioTooLong('$max');
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final profile = ref.watch(studioProfileProvider);

    // أول قراءة ناجحة بتعبّي النموذج (السحب ما بيمسح تعديلات المستخدم)
    final loaded = profile.valueOrNull;
    if (!_ready && loaded != null) _fill(loaded);

    final Widget body;
    if (_ready || _creating) {
      body = _form(context);
    } else if (profile.isLoading) {
      body = const LoadingRegion(child: Column(children: [Skeleton(height: AppSizes.buttonHeight), SizedBox(height: AppSpacing.md), Skeleton(height: AppSizes.buttonHeight * 3)]));
    } else if (profile.hasError) {
      body = StudioLoadProblem(error: profile.error!, onRetry: () => ref.invalidate(studioProfileProvider));
    } else {
      body = EmptyState(
        illustrated: true,
        icon: Icons.badge_outlined,
        title: l10n.studioNoProfileTitle,
        message: l10n.studioNoProfileBody,
        actionLabel: l10n.studioCreateProfile,
        onAction: () => setState(() {
          _fill(const ExpertOwnProfile());
          _creating = true;
        }),
      );
    }

    return PopScope(
      canPop: !_dirty || _saving,
      onPopInvokedWithResult: (didPop, _) async {
        if (didPop) return;
        if (await confirmStudioDiscard(context) && context.mounted) {
          setState(() => _dirty = false);
          Navigator.of(context).pop();
        }
      },
      child: Scaffold(
        body: SafeArea(
          bottom: false,
          child: ListView(
            padding: const EdgeInsets.only(bottom: AppSpacing.xxl),
            children: [
              PageHeader(title: _creating ? l10n.studioCreateProfile : l10n.studioProfile, back: const PageBackButton()),
              Padding(padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, 0), child: body),
            ],
          ),
        ),
      ),
    );
  }

  Widget _form(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    return Form(
      key: _formKey,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          AppTextField(
            label: l10n.studioHeadline,
            hint: l10n.studioHeadlineHint,
            controller: _headline,
            enabled: !_saving,
            errorText: _fieldErrors['headline'],
            textInputAction: TextInputAction.next,
            validator: (v) => _lengthError(v, kExpertHeadlineMax, required: true),
          ),
          const SizedBox(height: AppSpacing.xxs),
          StudioCounter(count: _headline.text.trim().length, max: kExpertHeadlineMax),
          const SizedBox(height: AppSpacing.md),
          Row(
            children: [
              Expanded(child: Text(l10n.studioBio, style: text.titleSmall)),
              TextButton.icon(
                style: TextButton.styleFrom(minimumSize: const Size(AppSizes.minTap, AppSizes.minTap)),
                onPressed: () => setState(() => _preview = !_preview),
                icon: Icon(_preview ? Icons.edit_outlined : Icons.visibility_outlined),
                label: Text(_preview ? l10n.studioEditText : l10n.studioPreview),
              ),
            ],
          ),
          if (_preview)
            Container(
              constraints: const BoxConstraints(minHeight: AppSizes.buttonHeight * 2),
              padding: const EdgeInsets.all(AppSpacing.sm),
              decoration: BoxDecoration(
                color: context.colors.inset,
                borderRadius: BorderRadius.circular(AppRadii.md),
              ),
              child: _bio.text.trim().isEmpty
                  ? Text(l10n.studioBioEmpty, style: text.bodyMedium)
                  : MarkdownText(_bio.text, style: text.bodyMedium),
            )
          else
            AppTextField(
              label: l10n.studioBio,
              hint: l10n.studioBioHint,
              controller: _bio,
              enabled: !_saving,
              errorText: _fieldErrors['bio'],
              maxLines: 12,
              minLines: 5,
              keyboardType: TextInputType.multiline,
              validator: (v) => _lengthError(v, kExpertBioMax),
            ),
          const SizedBox(height: AppSpacing.xxs),
          StudioCounter(count: _bio.text.trim().length, max: kExpertBioMax),
          const SizedBox(height: AppSpacing.md),
          Text(l10n.studioMarkets, style: text.titleSmall),
          const SizedBox(height: AppSpacing.xs),
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xs,
            children: [
              for (final code in kExpertMarkets)
                if (ExpertMarket.fromApi(code) case final market?)
                  FilterChip(
                    label: Text(expertMarketName(l10n, market)),
                    selected: _markets.contains(code),
                    materialTapTargetSize: MaterialTapTargetSize.padded,
                    onSelected: _saving ? null : (_) => _toggle(_markets, code),
                  ),
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          Text(l10n.studioLanguages, style: text.titleSmall),
          const SizedBox(height: AppSpacing.xs),
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xs,
            children: [
              for (final code in kExpertLanguages)
                if (ExpertLanguage.fromApi(code) case final language?)
                  FilterChip(
                    label: Text(expertLanguageName(l10n, language)),
                    selected: _languages.contains(code),
                    materialTapTargetSize: MaterialTapTargetSize.padded,
                    onSelected: _saving ? null : (_) => _toggle(_languages, code),
                  ),
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          AppTextField(
            label: l10n.studioResponseHint,
            hint: l10n.studioResponseHintHint,
            controller: _hint,
            enabled: !_saving,
            errorText: _fieldErrors['response_time_hint'],
            validator: (v) => _lengthError(v, kExpertResponseHintMax),
          ),
          const SizedBox(height: AppSpacing.md),
          SettingsGroup(
            children: [
              SettingsSwitchTile(
                icon: Icons.chat_bubble_outline_rounded,
                title: l10n.studioChatEnabled,
                subtitle: l10n.studioChatEnabledHint,
                value: _chat,
                onChanged: _saving ? null : (v) => setState(() {
                          _chat = v;
                          _dirty = true;
                        }),
              ),
              SettingsSwitchTile(
                icon: Icons.visibility_outlined,
                title: l10n.studioListed,
                subtitle: l10n.studioListedHint,
                value: _listed,
                onChanged: _saving ? null : (v) => setState(() {
                          _listed = v;
                          _dirty = true;
                        }),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.xl),
          AppButton(
            label: _creating ? l10n.studioCreateProfile : l10n.studioSave,
            expand: true,
            loading: _saving,
            onPressed: _dirty || _creating ? _save : null,
          ),
        ],
      ),
    );
  }
}
