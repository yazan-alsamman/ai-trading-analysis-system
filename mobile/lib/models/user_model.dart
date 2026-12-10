/// دور المستخدم بالمنصة (`UserRole` بالـ openapi). الحساب الجديد دايمًا متداول،
/// والمحلل والخبير والمدير بيعطيهن المدير من لوحة الويب. R6b (D6 1): المحلل دور
/// حقيقي بالتطبيق؛ دور مش معروف أو ناقص = متداول.
enum UserRole { trader, analyst, expert, admin }

/// `role` من الخادم (أو الجلسة المحفوظة) → [UserRole]. مش معروف / ناقص = متداول.
UserRole userRoleFromApi(Object? value) => switch (value) {
      'analyst' => UserRole.analyst,
      'expert' => UserRole.expert,
      'admin' => UserRole.admin,
      _ => UserRole.trader,
    };

/// نموذج بيانات المستخدم المعتمد
/// 
/// هذا الكلاس immutable (غير قابل للتعديل)
/// يمثل مستخدم مسجل في التطبيق
final class UserModel {
  // ═══════════════════════════════════════════════════════════
  // Constructor
  // ═══════════════════════════════════════════════════════════
  
  const UserModel({
    required this.id,
    required this.email,
    this.displayName,
    this.avatarUrl,
    this.createdAt,
    this.role = UserRole.trader,
    this.phoneE164,
    this.phoneVerifiedAt,
  });
  
  // ═══════════════════════════════════════════════════════════
  // Properties - الخصائص
  // ═══════════════════════════════════════════════════════════
  
  /// معرف المستخدم الفريد
  final String id;
  
  /// البريد الإلكتروني
  final String email;
  
  /// الاسم المعروض (اختياري)
  final String? displayName;
  
  /// رابط صورة المستخدم (اختياري)
  final String? avatarUrl;
  
  /// تاريخ إنشاء الحساب (اختياري)
  final DateTime? createdAt;

  /// الدور (متداول / محلل / خبير / مدير)
  final UserRole role;

  /// رقم واتساب (E.164، `phone_e164`) - بيتعبّى بس بعد التحقق بالرمز (R3)
  final String? phoneE164;

  /// وقت التحقق من الرقم (`phone_verified_at`)
  final DateTime? phoneVerifiedAt;

  /// الرقم متحقَّق منه؟
  bool get hasVerifiedPhone => phoneE164 != null && phoneVerifiedAt != null;
  
  // ═══════════════════════════════════════════════════════════
  // JSON Serialization - التحويل من وإلى JSON
  // ═══════════════════════════════════════════════════════════
  
  /// إنشاء UserModel من JSON
  factory UserModel.fromJson(Map<String, dynamic> json) => UserModel(
        id: json['id'] as String,
        email: json['email'] as String,
        displayName: json['displayName'] as String?,
        avatarUrl: json['avatarUrl'] as String?,
        createdAt: json['createdAt'] != null
            ? DateTime.parse(json['createdAt'] as String)
            : null,
        role: userRoleFromApi(json['role']),
        phoneE164: json['phoneE164'] as String?,
        phoneVerifiedAt: json['phoneVerifiedAt'] != null ? DateTime.tryParse(json['phoneVerifiedAt'] as String) : null,
      );
  
  /// تحويل UserModel إلى JSON
  Map<String, dynamic> toJson() => {
        'id': id,
        'email': email,
        if (displayName != null) 'displayName': displayName,
        if (avatarUrl != null) 'avatarUrl': avatarUrl,
        if (createdAt != null) 'createdAt': createdAt!.toIso8601String(),
        'role': role.name,
        if (phoneE164 != null) 'phoneE164': phoneE164,
        if (phoneVerifiedAt != null) 'phoneVerifiedAt': phoneVerifiedAt!.toUtc().toIso8601String(),
      };
  
  // ═══════════════════════════════════════════════════════════
  // Copy With - إنشاء نسخة مع تعديلات
  // ═══════════════════════════════════════════════════════════
  
  /// إنشاء نسخة جديدة مع تعديل بعض الخصائص
  UserModel copyWith({
    String? id,
    String? email,
    String? displayName,
    String? avatarUrl,
    DateTime? createdAt,
    UserRole? role,
    String? phoneE164,
    DateTime? phoneVerifiedAt,
    bool clearPhone = false,
  }) {
    return UserModel(
      id: id ?? this.id,
      email: email ?? this.email,
      displayName: displayName ?? this.displayName,
      avatarUrl: avatarUrl ?? this.avatarUrl,
      createdAt: createdAt ?? this.createdAt,
      role: role ?? this.role,
      phoneE164: clearPhone ? null : phoneE164 ?? this.phoneE164,
      phoneVerifiedAt: clearPhone ? null : phoneVerifiedAt ?? this.phoneVerifiedAt,
    );
  }
  
  // ═══════════════════════════════════════════════════════════
  // Override Methods - تجاوز الدوال الأساسية
  // ═══════════════════════════════════════════════════════════
  
  @override
  String toString() => 'UserModel(id: $id, email: $email, displayName: $displayName)';
  
  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is UserModel && other.id == id && other.email == email;
  }
  
  @override
  int get hashCode => Object.hash(id, email);
}
