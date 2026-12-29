// GENERATED CODE - DO NOT MODIFY BY HAND

part of 'trader_reports_database.dart';

// ignore_for_file: type=lint
class $SavedTraderReportsTable extends SavedTraderReports with TableInfo<$SavedTraderReportsTable, SavedTraderReportRow> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $SavedTraderReportsTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _idMeta = const VerificationMeta('id');
  @override
  late final GeneratedColumn<String> id = GeneratedColumn<String>('id', aliasedName, false, type: DriftSqlType.string, requiredDuringInsert: true);
  static const VerificationMeta _ownerMeta = const VerificationMeta('owner');
  @override
  late final GeneratedColumn<String> owner = GeneratedColumn<String>('owner', aliasedName, false, type: DriftSqlType.string, requiredDuringInsert: true);
  static const VerificationMeta _createdAtMeta = const VerificationMeta('createdAt');
  @override
  late final GeneratedColumn<int> createdAt = GeneratedColumn<int>('created_at', aliasedName, false, type: DriftSqlType.int, requiredDuringInsert: true);
  static const VerificationMeta _periodFromMeta = const VerificationMeta('periodFrom');
  @override
  late final GeneratedColumn<int> periodFrom = GeneratedColumn<int>('period_from', aliasedName, true, type: DriftSqlType.int, requiredDuringInsert: false);
  static const VerificationMeta _periodToMeta = const VerificationMeta('periodTo');
  @override
  late final GeneratedColumn<int> periodTo = GeneratedColumn<int>('period_to', aliasedName, true, type: DriftSqlType.int, requiredDuringInsert: false);
  static const VerificationMeta _finalScoreMeta = const VerificationMeta('finalScore');
  @override
  late final GeneratedColumn<double> finalScore =
      GeneratedColumn<double>('final_score', aliasedName, true, type: DriftSqlType.double, requiredDuringInsert: false);
  static const VerificationMeta _gradeMeta = const VerificationMeta('grade');
  @override
  late final GeneratedColumn<String> grade = GeneratedColumn<String>('grade', aliasedName, true, type: DriftSqlType.string, requiredDuringInsert: false);
  static const VerificationMeta _traderTypeMeta = const VerificationMeta('traderType');
  @override
  late final GeneratedColumn<String> traderType =
      GeneratedColumn<String>('trader_type', aliasedName, true, type: DriftSqlType.string, requiredDuringInsert: false);
  static const VerificationMeta _withheldMeta = const VerificationMeta('withheld');
  @override
  late final GeneratedColumn<bool> withheld = GeneratedColumn<bool>('withheld', aliasedName, false,
      type: DriftSqlType.bool,
      requiredDuringInsert: false,
      defaultConstraints: GeneratedColumn.constraintIsAlways('CHECK ("withheld" IN (0, 1))'),
      defaultValue: const Constant(false));
  static const VerificationMeta _engineVersionMeta = const VerificationMeta('engineVersion');
  @override
  late final GeneratedColumn<String> engineVersion =
      GeneratedColumn<String>('engine_version', aliasedName, false, type: DriftSqlType.string, requiredDuringInsert: false, defaultValue: const Constant(''));
  static const VerificationMeta _jsonMeta = const VerificationMeta('json');
  @override
  late final GeneratedColumn<String> json = GeneratedColumn<String>('json', aliasedName, false, type: DriftSqlType.string, requiredDuringInsert: true);
  @override
  List<GeneratedColumn> get $columns => [id, owner, createdAt, periodFrom, periodTo, finalScore, grade, traderType, withheld, engineVersion, json];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'saved_trader_reports';
  @override
  VerificationContext validateIntegrity(Insertable<SavedTraderReportRow> instance, {bool isInserting = false}) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('id')) {
      context.handle(_idMeta, id.isAcceptableOrUnknown(data['id']!, _idMeta));
    } else if (isInserting) {
      context.missing(_idMeta);
    }
    if (data.containsKey('owner')) {
      context.handle(_ownerMeta, owner.isAcceptableOrUnknown(data['owner']!, _ownerMeta));
    } else if (isInserting) {
      context.missing(_ownerMeta);
    }
    if (data.containsKey('created_at')) {
      context.handle(_createdAtMeta, createdAt.isAcceptableOrUnknown(data['created_at']!, _createdAtMeta));
    } else if (isInserting) {
      context.missing(_createdAtMeta);
    }
    if (data.containsKey('period_from')) {
      context.handle(_periodFromMeta, periodFrom.isAcceptableOrUnknown(data['period_from']!, _periodFromMeta));
    }
    if (data.containsKey('period_to')) {
      context.handle(_periodToMeta, periodTo.isAcceptableOrUnknown(data['period_to']!, _periodToMeta));
    }
    if (data.containsKey('final_score')) {
      context.handle(_finalScoreMeta, finalScore.isAcceptableOrUnknown(data['final_score']!, _finalScoreMeta));
    }
    if (data.containsKey('grade')) {
      context.handle(_gradeMeta, grade.isAcceptableOrUnknown(data['grade']!, _gradeMeta));
    }
    if (data.containsKey('trader_type')) {
      context.handle(_traderTypeMeta, traderType.isAcceptableOrUnknown(data['trader_type']!, _traderTypeMeta));
    }
    if (data.containsKey('withheld')) {
      context.handle(_withheldMeta, withheld.isAcceptableOrUnknown(data['withheld']!, _withheldMeta));
    }
    if (data.containsKey('engine_version')) {
      context.handle(_engineVersionMeta, engineVersion.isAcceptableOrUnknown(data['engine_version']!, _engineVersionMeta));
    }
    if (data.containsKey('json')) {
      context.handle(_jsonMeta, json.isAcceptableOrUnknown(data['json']!, _jsonMeta));
    } else if (isInserting) {
      context.missing(_jsonMeta);
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {id};
  @override
  SavedTraderReportRow map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return SavedTraderReportRow(
      id: attachedDatabase.typeMapping.read(DriftSqlType.string, data['${effectivePrefix}id'])!,
      owner: attachedDatabase.typeMapping.read(DriftSqlType.string, data['${effectivePrefix}owner'])!,
      createdAt: attachedDatabase.typeMapping.read(DriftSqlType.int, data['${effectivePrefix}created_at'])!,
      periodFrom: attachedDatabase.typeMapping.read(DriftSqlType.int, data['${effectivePrefix}period_from']),
      periodTo: attachedDatabase.typeMapping.read(DriftSqlType.int, data['${effectivePrefix}period_to']),
      finalScore: attachedDatabase.typeMapping.read(DriftSqlType.double, data['${effectivePrefix}final_score']),
      grade: attachedDatabase.typeMapping.read(DriftSqlType.string, data['${effectivePrefix}grade']),
      traderType: attachedDatabase.typeMapping.read(DriftSqlType.string, data['${effectivePrefix}trader_type']),
      withheld: attachedDatabase.typeMapping.read(DriftSqlType.bool, data['${effectivePrefix}withheld'])!,
      engineVersion: attachedDatabase.typeMapping.read(DriftSqlType.string, data['${effectivePrefix}engine_version'])!,
      json: attachedDatabase.typeMapping.read(DriftSqlType.string, data['${effectivePrefix}json'])!,
    );
  }

  @override
  $SavedTraderReportsTable createAlias(String alias) {
    return $SavedTraderReportsTable(attachedDatabase, alias);
  }
}

class SavedTraderReportRow extends DataClass implements Insertable<SavedTraderReportRow> {
  /// UUID v4
  final String id;

  /// معرّف الحساب الداخل (تقارير حساب ما بتبيّن لحساب تاني)
  final String owner;
  final int createdAt;

  /// أول وآخر صفقة بالتقرير (ms UTC، تاريخ بس)
  final int? periodFrom;
  final int? periodTo;
  final double? finalScore;
  final String? grade;

  /// نمط المتداول كما بعته المحرّك (`top_type`؛ الترجمة بالواجهة)
  final String? traderType;
  final bool withheld;
  final String engineVersion;

  /// JSON التقرير المقصوص
  final String json;
  const SavedTraderReportRow(
      {required this.id,
      required this.owner,
      required this.createdAt,
      this.periodFrom,
      this.periodTo,
      this.finalScore,
      this.grade,
      this.traderType,
      required this.withheld,
      required this.engineVersion,
      required this.json});
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    map['id'] = Variable<String>(id);
    map['owner'] = Variable<String>(owner);
    map['created_at'] = Variable<int>(createdAt);
    if (!nullToAbsent || periodFrom != null) {
      map['period_from'] = Variable<int>(periodFrom);
    }
    if (!nullToAbsent || periodTo != null) {
      map['period_to'] = Variable<int>(periodTo);
    }
    if (!nullToAbsent || finalScore != null) {
      map['final_score'] = Variable<double>(finalScore);
    }
    if (!nullToAbsent || grade != null) {
      map['grade'] = Variable<String>(grade);
    }
    if (!nullToAbsent || traderType != null) {
      map['trader_type'] = Variable<String>(traderType);
    }
    map['withheld'] = Variable<bool>(withheld);
    map['engine_version'] = Variable<String>(engineVersion);
    map['json'] = Variable<String>(json);
    return map;
  }

  SavedTraderReportsCompanion toCompanion(bool nullToAbsent) {
    return SavedTraderReportsCompanion(
      id: Value(id),
      owner: Value(owner),
      createdAt: Value(createdAt),
      periodFrom: periodFrom == null && nullToAbsent ? const Value.absent() : Value(periodFrom),
      periodTo: periodTo == null && nullToAbsent ? const Value.absent() : Value(periodTo),
      finalScore: finalScore == null && nullToAbsent ? const Value.absent() : Value(finalScore),
      grade: grade == null && nullToAbsent ? const Value.absent() : Value(grade),
      traderType: traderType == null && nullToAbsent ? const Value.absent() : Value(traderType),
      withheld: Value(withheld),
      engineVersion: Value(engineVersion),
      json: Value(json),
    );
  }

  factory SavedTraderReportRow.fromJson(Map<String, dynamic> json, {ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return SavedTraderReportRow(
      id: serializer.fromJson<String>(json['id']),
      owner: serializer.fromJson<String>(json['owner']),
      createdAt: serializer.fromJson<int>(json['createdAt']),
      periodFrom: serializer.fromJson<int?>(json['periodFrom']),
      periodTo: serializer.fromJson<int?>(json['periodTo']),
      finalScore: serializer.fromJson<double?>(json['finalScore']),
      grade: serializer.fromJson<String?>(json['grade']),
      traderType: serializer.fromJson<String?>(json['traderType']),
      withheld: serializer.fromJson<bool>(json['withheld']),
      engineVersion: serializer.fromJson<String>(json['engineVersion']),
      json: serializer.fromJson<String>(json['json']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'id': serializer.toJson<String>(id),
      'owner': serializer.toJson<String>(owner),
      'createdAt': serializer.toJson<int>(createdAt),
      'periodFrom': serializer.toJson<int?>(periodFrom),
      'periodTo': serializer.toJson<int?>(periodTo),
      'finalScore': serializer.toJson<double?>(finalScore),
      'grade': serializer.toJson<String?>(grade),
      'traderType': serializer.toJson<String?>(traderType),
      'withheld': serializer.toJson<bool>(withheld),
      'engineVersion': serializer.toJson<String>(engineVersion),
      'json': serializer.toJson<String>(json),
    };
  }

  SavedTraderReportRow copyWith(
          {String? id,
          String? owner,
          int? createdAt,
          Value<int?> periodFrom = const Value.absent(),
          Value<int?> periodTo = const Value.absent(),
          Value<double?> finalScore = const Value.absent(),
          Value<String?> grade = const Value.absent(),
          Value<String?> traderType = const Value.absent(),
          bool? withheld,
          String? engineVersion,
          String? json}) =>
      SavedTraderReportRow(
        id: id ?? this.id,
        owner: owner ?? this.owner,
        createdAt: createdAt ?? this.createdAt,
        periodFrom: periodFrom.present ? periodFrom.value : this.periodFrom,
        periodTo: periodTo.present ? periodTo.value : this.periodTo,
        finalScore: finalScore.present ? finalScore.value : this.finalScore,
        grade: grade.present ? grade.value : this.grade,
        traderType: traderType.present ? traderType.value : this.traderType,
        withheld: withheld ?? this.withheld,
        engineVersion: engineVersion ?? this.engineVersion,
        json: json ?? this.json,
      );
  SavedTraderReportRow copyWithCompanion(SavedTraderReportsCompanion data) {
    return SavedTraderReportRow(
      id: data.id.present ? data.id.value : this.id,
      owner: data.owner.present ? data.owner.value : this.owner,
      createdAt: data.createdAt.present ? data.createdAt.value : this.createdAt,
      periodFrom: data.periodFrom.present ? data.periodFrom.value : this.periodFrom,
      periodTo: data.periodTo.present ? data.periodTo.value : this.periodTo,
      finalScore: data.finalScore.present ? data.finalScore.value : this.finalScore,
      grade: data.grade.present ? data.grade.value : this.grade,
      traderType: data.traderType.present ? data.traderType.value : this.traderType,
      withheld: data.withheld.present ? data.withheld.value : this.withheld,
      engineVersion: data.engineVersion.present ? data.engineVersion.value : this.engineVersion,
      json: data.json.present ? data.json.value : this.json,
    );
  }

  @override
  String toString() {
    return (StringBuffer('SavedTraderReportRow(')
          ..write('id: $id, ')
          ..write('owner: $owner, ')
          ..write('createdAt: $createdAt, ')
          ..write('periodFrom: $periodFrom, ')
          ..write('periodTo: $periodTo, ')
          ..write('finalScore: $finalScore, ')
          ..write('grade: $grade, ')
          ..write('traderType: $traderType, ')
          ..write('withheld: $withheld, ')
          ..write('engineVersion: $engineVersion, ')
          ..write('json: $json')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode => Object.hash(id, owner, createdAt, periodFrom, periodTo, finalScore, grade, traderType, withheld, engineVersion, json);
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is SavedTraderReportRow &&
          other.id == this.id &&
          other.owner == this.owner &&
          other.createdAt == this.createdAt &&
          other.periodFrom == this.periodFrom &&
          other.periodTo == this.periodTo &&
          other.finalScore == this.finalScore &&
          other.grade == this.grade &&
          other.traderType == this.traderType &&
          other.withheld == this.withheld &&
          other.engineVersion == this.engineVersion &&
          other.json == this.json);
}

class SavedTraderReportsCompanion extends UpdateCompanion<SavedTraderReportRow> {
  final Value<String> id;
  final Value<String> owner;
  final Value<int> createdAt;
  final Value<int?> periodFrom;
  final Value<int?> periodTo;
  final Value<double?> finalScore;
  final Value<String?> grade;
  final Value<String?> traderType;
  final Value<bool> withheld;
  final Value<String> engineVersion;
  final Value<String> json;
  final Value<int> rowid;
  const SavedTraderReportsCompanion({
    this.id = const Value.absent(),
    this.owner = const Value.absent(),
    this.createdAt = const Value.absent(),
    this.periodFrom = const Value.absent(),
    this.periodTo = const Value.absent(),
    this.finalScore = const Value.absent(),
    this.grade = const Value.absent(),
    this.traderType = const Value.absent(),
    this.withheld = const Value.absent(),
    this.engineVersion = const Value.absent(),
    this.json = const Value.absent(),
    this.rowid = const Value.absent(),
  });
  SavedTraderReportsCompanion.insert({
    required String id,
    required String owner,
    required int createdAt,
    this.periodFrom = const Value.absent(),
    this.periodTo = const Value.absent(),
    this.finalScore = const Value.absent(),
    this.grade = const Value.absent(),
    this.traderType = const Value.absent(),
    this.withheld = const Value.absent(),
    this.engineVersion = const Value.absent(),
    required String json,
    this.rowid = const Value.absent(),
  })  : id = Value(id),
        owner = Value(owner),
        createdAt = Value(createdAt),
        json = Value(json);
  static Insertable<SavedTraderReportRow> custom({
    Expression<String>? id,
    Expression<String>? owner,
    Expression<int>? createdAt,
    Expression<int>? periodFrom,
    Expression<int>? periodTo,
    Expression<double>? finalScore,
    Expression<String>? grade,
    Expression<String>? traderType,
    Expression<bool>? withheld,
    Expression<String>? engineVersion,
    Expression<String>? json,
    Expression<int>? rowid,
  }) {
    return RawValuesInsertable({
      if (id != null) 'id': id,
      if (owner != null) 'owner': owner,
      if (createdAt != null) 'created_at': createdAt,
      if (periodFrom != null) 'period_from': periodFrom,
      if (periodTo != null) 'period_to': periodTo,
      if (finalScore != null) 'final_score': finalScore,
      if (grade != null) 'grade': grade,
      if (traderType != null) 'trader_type': traderType,
      if (withheld != null) 'withheld': withheld,
      if (engineVersion != null) 'engine_version': engineVersion,
      if (json != null) 'json': json,
      if (rowid != null) 'rowid': rowid,
    });
  }

  SavedTraderReportsCompanion copyWith(
      {Value<String>? id,
      Value<String>? owner,
      Value<int>? createdAt,
      Value<int?>? periodFrom,
      Value<int?>? periodTo,
      Value<double?>? finalScore,
      Value<String?>? grade,
      Value<String?>? traderType,
      Value<bool>? withheld,
      Value<String>? engineVersion,
      Value<String>? json,
      Value<int>? rowid}) {
    return SavedTraderReportsCompanion(
      id: id ?? this.id,
      owner: owner ?? this.owner,
      createdAt: createdAt ?? this.createdAt,
      periodFrom: periodFrom ?? this.periodFrom,
      periodTo: periodTo ?? this.periodTo,
      finalScore: finalScore ?? this.finalScore,
      grade: grade ?? this.grade,
      traderType: traderType ?? this.traderType,
      withheld: withheld ?? this.withheld,
      engineVersion: engineVersion ?? this.engineVersion,
      json: json ?? this.json,
      rowid: rowid ?? this.rowid,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (id.present) {
      map['id'] = Variable<String>(id.value);
    }
    if (owner.present) {
      map['owner'] = Variable<String>(owner.value);
    }
    if (createdAt.present) {
      map['created_at'] = Variable<int>(createdAt.value);
    }
    if (periodFrom.present) {
      map['period_from'] = Variable<int>(periodFrom.value);
    }
    if (periodTo.present) {
      map['period_to'] = Variable<int>(periodTo.value);
    }
    if (finalScore.present) {
      map['final_score'] = Variable<double>(finalScore.value);
    }
    if (grade.present) {
      map['grade'] = Variable<String>(grade.value);
    }
    if (traderType.present) {
      map['trader_type'] = Variable<String>(traderType.value);
    }
    if (withheld.present) {
      map['withheld'] = Variable<bool>(withheld.value);
    }
    if (engineVersion.present) {
      map['engine_version'] = Variable<String>(engineVersion.value);
    }
    if (json.present) {
      map['json'] = Variable<String>(json.value);
    }
    if (rowid.present) {
      map['rowid'] = Variable<int>(rowid.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('SavedTraderReportsCompanion(')
          ..write('id: $id, ')
          ..write('owner: $owner, ')
          ..write('createdAt: $createdAt, ')
          ..write('periodFrom: $periodFrom, ')
          ..write('periodTo: $periodTo, ')
          ..write('finalScore: $finalScore, ')
          ..write('grade: $grade, ')
          ..write('traderType: $traderType, ')
          ..write('withheld: $withheld, ')
          ..write('engineVersion: $engineVersion, ')
          ..write('json: $json, ')
          ..write('rowid: $rowid')
          ..write(')'))
        .toString();
  }
}

abstract class _$TraderReportsDatabase extends GeneratedDatabase {
  _$TraderReportsDatabase(QueryExecutor e) : super(e);
  $TraderReportsDatabaseManager get managers => $TraderReportsDatabaseManager(this);
  late final $SavedTraderReportsTable savedTraderReports = $SavedTraderReportsTable(this);
  @override
  Iterable<TableInfo<Table, Object?>> get allTables => allSchemaEntities.whereType<TableInfo<Table, Object?>>();
  @override
  List<DatabaseSchemaEntity> get allSchemaEntities => [savedTraderReports];
}

typedef $$SavedTraderReportsTableCreateCompanionBuilder = SavedTraderReportsCompanion Function({
  required String id,
  required String owner,
  required int createdAt,
  Value<int?> periodFrom,
  Value<int?> periodTo,
  Value<double?> finalScore,
  Value<String?> grade,
  Value<String?> traderType,
  Value<bool> withheld,
  Value<String> engineVersion,
  required String json,
  Value<int> rowid,
});
typedef $$SavedTraderReportsTableUpdateCompanionBuilder = SavedTraderReportsCompanion Function({
  Value<String> id,
  Value<String> owner,
  Value<int> createdAt,
  Value<int?> periodFrom,
  Value<int?> periodTo,
  Value<double?> finalScore,
  Value<String?> grade,
  Value<String?> traderType,
  Value<bool> withheld,
  Value<String> engineVersion,
  Value<String> json,
  Value<int> rowid,
});

class $$SavedTraderReportsTableFilterComposer extends Composer<_$TraderReportsDatabase, $SavedTraderReportsTable> {
  $$SavedTraderReportsTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<String> get id => $composableBuilder(column: $table.id, builder: (column) => ColumnFilters(column));

  ColumnFilters<String> get owner => $composableBuilder(column: $table.owner, builder: (column) => ColumnFilters(column));

  ColumnFilters<int> get createdAt => $composableBuilder(column: $table.createdAt, builder: (column) => ColumnFilters(column));

  ColumnFilters<int> get periodFrom => $composableBuilder(column: $table.periodFrom, builder: (column) => ColumnFilters(column));

  ColumnFilters<int> get periodTo => $composableBuilder(column: $table.periodTo, builder: (column) => ColumnFilters(column));

  ColumnFilters<double> get finalScore => $composableBuilder(column: $table.finalScore, builder: (column) => ColumnFilters(column));

  ColumnFilters<String> get grade => $composableBuilder(column: $table.grade, builder: (column) => ColumnFilters(column));

  ColumnFilters<String> get traderType => $composableBuilder(column: $table.traderType, builder: (column) => ColumnFilters(column));

  ColumnFilters<bool> get withheld => $composableBuilder(column: $table.withheld, builder: (column) => ColumnFilters(column));

  ColumnFilters<String> get engineVersion => $composableBuilder(column: $table.engineVersion, builder: (column) => ColumnFilters(column));

  ColumnFilters<String> get json => $composableBuilder(column: $table.json, builder: (column) => ColumnFilters(column));
}

class $$SavedTraderReportsTableOrderingComposer extends Composer<_$TraderReportsDatabase, $SavedTraderReportsTable> {
  $$SavedTraderReportsTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<String> get id => $composableBuilder(column: $table.id, builder: (column) => ColumnOrderings(column));

  ColumnOrderings<String> get owner => $composableBuilder(column: $table.owner, builder: (column) => ColumnOrderings(column));

  ColumnOrderings<int> get createdAt => $composableBuilder(column: $table.createdAt, builder: (column) => ColumnOrderings(column));

  ColumnOrderings<int> get periodFrom => $composableBuilder(column: $table.periodFrom, builder: (column) => ColumnOrderings(column));

  ColumnOrderings<int> get periodTo => $composableBuilder(column: $table.periodTo, builder: (column) => ColumnOrderings(column));

  ColumnOrderings<double> get finalScore => $composableBuilder(column: $table.finalScore, builder: (column) => ColumnOrderings(column));

  ColumnOrderings<String> get grade => $composableBuilder(column: $table.grade, builder: (column) => ColumnOrderings(column));

  ColumnOrderings<String> get traderType => $composableBuilder(column: $table.traderType, builder: (column) => ColumnOrderings(column));

  ColumnOrderings<bool> get withheld => $composableBuilder(column: $table.withheld, builder: (column) => ColumnOrderings(column));

  ColumnOrderings<String> get engineVersion => $composableBuilder(column: $table.engineVersion, builder: (column) => ColumnOrderings(column));

  ColumnOrderings<String> get json => $composableBuilder(column: $table.json, builder: (column) => ColumnOrderings(column));
}

class $$SavedTraderReportsTableAnnotationComposer extends Composer<_$TraderReportsDatabase, $SavedTraderReportsTable> {
  $$SavedTraderReportsTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<String> get id => $composableBuilder(column: $table.id, builder: (column) => column);

  GeneratedColumn<String> get owner => $composableBuilder(column: $table.owner, builder: (column) => column);

  GeneratedColumn<int> get createdAt => $composableBuilder(column: $table.createdAt, builder: (column) => column);

  GeneratedColumn<int> get periodFrom => $composableBuilder(column: $table.periodFrom, builder: (column) => column);

  GeneratedColumn<int> get periodTo => $composableBuilder(column: $table.periodTo, builder: (column) => column);

  GeneratedColumn<double> get finalScore => $composableBuilder(column: $table.finalScore, builder: (column) => column);

  GeneratedColumn<String> get grade => $composableBuilder(column: $table.grade, builder: (column) => column);

  GeneratedColumn<String> get traderType => $composableBuilder(column: $table.traderType, builder: (column) => column);

  GeneratedColumn<bool> get withheld => $composableBuilder(column: $table.withheld, builder: (column) => column);

  GeneratedColumn<String> get engineVersion => $composableBuilder(column: $table.engineVersion, builder: (column) => column);

  GeneratedColumn<String> get json => $composableBuilder(column: $table.json, builder: (column) => column);
}

class $$SavedTraderReportsTableTableManager extends RootTableManager<
    _$TraderReportsDatabase,
    $SavedTraderReportsTable,
    SavedTraderReportRow,
    $$SavedTraderReportsTableFilterComposer,
    $$SavedTraderReportsTableOrderingComposer,
    $$SavedTraderReportsTableAnnotationComposer,
    $$SavedTraderReportsTableCreateCompanionBuilder,
    $$SavedTraderReportsTableUpdateCompanionBuilder,
    (SavedTraderReportRow, BaseReferences<_$TraderReportsDatabase, $SavedTraderReportsTable, SavedTraderReportRow>),
    SavedTraderReportRow,
    PrefetchHooks Function()> {
  $$SavedTraderReportsTableTableManager(_$TraderReportsDatabase db, $SavedTraderReportsTable table)
      : super(TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () => $$SavedTraderReportsTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () => $$SavedTraderReportsTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () => $$SavedTraderReportsTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback: ({
            Value<String> id = const Value.absent(),
            Value<String> owner = const Value.absent(),
            Value<int> createdAt = const Value.absent(),
            Value<int?> periodFrom = const Value.absent(),
            Value<int?> periodTo = const Value.absent(),
            Value<double?> finalScore = const Value.absent(),
            Value<String?> grade = const Value.absent(),
            Value<String?> traderType = const Value.absent(),
            Value<bool> withheld = const Value.absent(),
            Value<String> engineVersion = const Value.absent(),
            Value<String> json = const Value.absent(),
            Value<int> rowid = const Value.absent(),
          }) =>
              SavedTraderReportsCompanion(
            id: id,
            owner: owner,
            createdAt: createdAt,
            periodFrom: periodFrom,
            periodTo: periodTo,
            finalScore: finalScore,
            grade: grade,
            traderType: traderType,
            withheld: withheld,
            engineVersion: engineVersion,
            json: json,
            rowid: rowid,
          ),
          createCompanionCallback: ({
            required String id,
            required String owner,
            required int createdAt,
            Value<int?> periodFrom = const Value.absent(),
            Value<int?> periodTo = const Value.absent(),
            Value<double?> finalScore = const Value.absent(),
            Value<String?> grade = const Value.absent(),
            Value<String?> traderType = const Value.absent(),
            Value<bool> withheld = const Value.absent(),
            Value<String> engineVersion = const Value.absent(),
            required String json,
            Value<int> rowid = const Value.absent(),
          }) =>
              SavedTraderReportsCompanion.insert(
            id: id,
            owner: owner,
            createdAt: createdAt,
            periodFrom: periodFrom,
            periodTo: periodTo,
            finalScore: finalScore,
            grade: grade,
            traderType: traderType,
            withheld: withheld,
            engineVersion: engineVersion,
            json: json,
            rowid: rowid,
          ),
          withReferenceMapper: (p0) => p0.map((e) => (e.readTable(table), BaseReferences(db, table, e))).toList(),
          prefetchHooksCallback: null,
        ));
}

typedef $$SavedTraderReportsTableProcessedTableManager = ProcessedTableManager<
    _$TraderReportsDatabase,
    $SavedTraderReportsTable,
    SavedTraderReportRow,
    $$SavedTraderReportsTableFilterComposer,
    $$SavedTraderReportsTableOrderingComposer,
    $$SavedTraderReportsTableAnnotationComposer,
    $$SavedTraderReportsTableCreateCompanionBuilder,
    $$SavedTraderReportsTableUpdateCompanionBuilder,
    (SavedTraderReportRow, BaseReferences<_$TraderReportsDatabase, $SavedTraderReportsTable, SavedTraderReportRow>),
    SavedTraderReportRow,
    PrefetchHooks Function()>;

class $TraderReportsDatabaseManager {
  final _$TraderReportsDatabase _db;
  $TraderReportsDatabaseManager(this._db);
  $$SavedTraderReportsTableTableManager get savedTraderReports => $$SavedTraderReportsTableTableManager(_db, _db.savedTraderReports);
}
