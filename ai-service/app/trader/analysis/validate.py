"""A small JSON Schema validator (draft 2020-12 subset): type, enum, const, required,
properties, additionalProperties, items, prefixItems-free arrays, minimum, $ref into $defs,
anyOf, oneOf. Enough for ``schema/report_v1.schema.json``, ``report_v2.schema.json`` and
``report_v3.schema.json``; no outside library is needed."""

import json
from pathlib import Path

SCHEMA_PATH = Path(__file__).parent / "schema" / "report_v1.schema.json"
SCHEMA_V2_PATH = Path(__file__).parent / "schema" / "report_v2.schema.json"
SCHEMA_V3_PATH = Path(__file__).parent / "schema" / "report_v3.schema.json"
TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


def load_schema(version: str = "1") -> dict:
    path = {"2": SCHEMA_V2_PATH, "3": SCHEMA_V3_PATH}.get(version, SCHEMA_PATH)
    return json.loads(path.read_text(encoding="utf-8"))


def _is(value, kind: str) -> bool:
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return isinstance(value, int | float) and not isinstance(value, bool)
    return isinstance(value, TYPES[kind]) and not (kind != "boolean" and isinstance(value, bool))


def errors(value, schema: dict, root: dict | None = None, path: str = "$") -> list[str]:
    root = root or schema
    if "$ref" in schema:
        target = root
        for part in schema["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        return errors(value, target, root, path)
    found: list[str] = []
    kinds = schema.get("type")
    if kinds is not None:
        kinds = [kinds] if isinstance(kinds, str) else kinds
        if not any(_is(value, k) for k in kinds):
            return [f"{path}: expected {'/'.join(kinds)}, got {type(value).__name__}"]
    if "const" in schema and value != schema["const"]:
        found.append(f"{path}: expected {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        found.append(f"{path}: {value!r} is not one of {schema['enum']}")
    if "minimum" in schema and _is(value, "number") and value < schema["minimum"]:
        found.append(f"{path}: below {schema['minimum']}")
    if "anyOf" in schema and not any(not errors(value, s, root, path) for s in schema["anyOf"]):
        found.append(f"{path}: matches none of the allowed shapes")
    if "oneOf" in schema:
        matching = sum(not errors(value, s, root, path) for s in schema["oneOf"])
        if matching != 1:
            found.append(f"{path}: matches {matching} of the exclusive shapes")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        found += [f"{path}: missing {k}" for k in schema.get("required", []) if k not in value]
        for key, item in value.items():
            if key in properties:
                found += errors(item, properties[key], root, f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                found.append(f"{path}: unexpected {key}")
            elif isinstance(schema.get("additionalProperties"), dict):
                found += errors(item, schema["additionalProperties"], root, f"{path}.{key}")
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            found += errors(item, schema["items"], root, f"{path}[{index}]")
    return found


def validate_report(report: dict, version: str = "1") -> list[str]:
    """The problems of a report against schema v1, v2 or v3 (empty: valid)."""
    return errors(report, load_schema(version))
