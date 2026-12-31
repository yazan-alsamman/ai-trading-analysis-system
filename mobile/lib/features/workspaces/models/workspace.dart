import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-WORKSPACES: مساحات العمل المحفوظة عالخادم (docs/workspaces.md)
// ═══════════════════════════════════════════════════════════
//
// التطبيق ذهب بس: بيقرا من أول لوحة الإطار ونوع الرسم والمؤشرات يلي بيعرفها،
// وبيكتب نفس الحقول بس. الـ state بيضل JSON خام ([Workspace.state]) حتى كل شي
// تاني (رسومات الويب، اللوحات التانية، قائمة المتابعة، حقول مش معروفة) يرجع
// للخادم متل ما هو بالضبط.

/// `WorkspaceSummary` (عنصر من `GET /me/workspaces`، بترتيب التبويبات)
@immutable
final class WorkspaceSummary {
  const WorkspaceSummary({
    required this.id,
    required this.name,
    required this.isDefault,
    required this.version,
    this.position = 0,
  });

  final String id;
  final String name;
  final bool isDefault;
  final int version;
  final int position;

  /// عنصر ناقص (بلا id أو اسم) → null (بينرمى)
  static WorkspaceSummary? fromJson(Json json) {
    final id = json.string('id')?.trim();
    final name = json.string('name')?.trim();
    if (id == null || id.isEmpty || name == null || name.isEmpty) return null;
    return WorkspaceSummary(
      id: id,
      name: name,
      isDefault: json.boolean('is_default') ?? false,
      version: json.integer('version') ?? 1,
      position: json.integer('position') ?? 0,
    );
  }

  @override
  bool operator ==(Object other) =>
      other is WorkspaceSummary &&
      other.id == id &&
      other.name == name &&
      other.isDefault == isDefault &&
      other.version == version &&
      other.position == position;

  @override
  int get hashCode => Object.hash(id, name, isDefault, version, position);
}

/// `WorkspaceRead`: الملخّص + الـ `state` الخام كامل
@immutable
final class Workspace {
  const Workspace({
    required this.id,
    required this.name,
    required this.isDefault,
    required this.version,
    required this.state,
  });

  final String id;
  final String name;
  final bool isDefault;

  /// النسخة يلي لازم تنبعت مع الـ PUT (409 إذا تغيّرت عالخادم)
  final int version;

  /// الـ state متل ما وصل (ولا حقل بينحذف أو بيتغيّر غير يلي بيملكهن التطبيق)
  final Map<String, Object?> state;

  /// بلا id أو نسخة أو state → null
  static Workspace? fromJson(Object? raw) {
    final json = Json.from(raw);
    if (json == null) return null;
    final id = json.string('id')?.trim();
    final version = json.integer('version');
    final state = json.raw['state'];
    if (id == null || id.isEmpty || version == null || state is! Map) return null;
    return Workspace(
      id: id,
      name: json.string('name')?.trim() ?? '',
      isDefault: json.boolean('is_default') ?? false,
      version: version,
      state: deepCopyJson(state) as Map<String, Object?>,
    );
  }

  WorkspaceSummary get summary => WorkspaceSummary(id: id, name: name, isDefault: isDefault, version: version);
}

/// نسخة عميقة لـ JSON (Map / List / قيم) بمفاتيح نصية - التعديل ما بيلمس الأصل
Object? deepCopyJson(Object? value) => switch (value) {
      Map() => <String, Object?>{for (final e in value.entries) '${e.key}': deepCopyJson(e.value)},
      List() => [for (final item in value) deepCopyJson(item)],
      _ => value,
    };
