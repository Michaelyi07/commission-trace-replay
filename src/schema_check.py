# -*- coding: utf-8 -*-
"""Dependency-free validator for the JSON Schema subset used by trace_schema.json.

Supports: type, required, properties, additionalProperties, items, enum,
minimum, minLength, minItems. Enough for this schema; avoids third-party deps.
"""
from __future__ import annotations

import json
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "trace_schema.json"

TYPE_MAP = {
    "object": dict, "array": list, "string": str,
    "integer": int, "number": (int, float), "boolean": bool, "null": type(None),
}


def load_schema(path=None) -> dict:
    return json.loads((path or SCHEMA_PATH).read_text(encoding="utf-8"))


def validate(instance, schema: dict, path: str = "$") -> list[str]:
    errors: list[str] = []
    typ = schema.get("type")
    if typ:
        expected = TYPE_MAP.get(typ)
        ok = expected is not None and isinstance(instance, expected)
        # bool is a subclass of int in Python; exclude it for integer/number.
        if typ in ("integer", "number") and isinstance(instance, bool):
            ok = False
        if not ok:
            return [f"{path}: expected type {typ}, got {type(instance).__name__}"]
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value {instance!r} not in enum {schema['enum']}")
    if "minimum" in schema and isinstance(instance, (int, float)) and instance < schema["minimum"]:
        errors.append(f"{path}: value {instance} < minimum {schema['minimum']}")
    if "minLength" in schema and isinstance(instance, str) and len(instance) < schema["minLength"]:
        errors.append(f"{path}: string shorter than minLength {schema['minLength']}")
    if "minItems" in schema and isinstance(instance, list) and len(instance) < schema["minItems"]:
        errors.append(f"{path}: list shorter than minItems {schema['minItems']}")
    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}: missing required key {key}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in props:
                    errors.append(f"{path}: unexpected key {key}")
        for key, sub in props.items():
            if key in instance:
                errors.extend(validate(instance[key], sub, f"{path}.{key}"))
    if isinstance(instance, list) and "items" in schema:
        for i, item in enumerate(instance):
            errors.extend(validate(item, schema["items"], f"{path}[{i}]"))
    return errors


def validate_trace(trace: dict, schema: dict | None = None) -> list[str]:
    return validate(trace, schema or load_schema())
