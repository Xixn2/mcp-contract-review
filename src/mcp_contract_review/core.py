"""Normalize complete tools/list responses and compare their caller-facing contracts."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

Schema = dict[str, Any] | bool
DIALECT = "https://json-schema.org/draft/2020-12/schema"


def load_json(text: str) -> Any:
    def reject_number(value: str) -> None:
        raise ValueError(f"invalid JSON number: {value}")

    def unique(pairs: list) -> dict:
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate JSON key: {key}")
            obj[key] = value
        return obj

    def finite(value: str) -> float:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"JSON number outside supported finite range: {value}")
        return number

    return json.loads(
        text.removeprefix("\ufeff"),
        parse_constant=reject_number,
        parse_float=finite,
        object_pairs_hook=unique,
    )


def snapshot(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise TypeError("expected a snapshot or tools/list object")
    if "snapshotVersion" in payload and (
        type(payload["snapshotVersion"]) is not int or payload["snapshotVersion"] != 1
    ):
        raise ValueError("unsupported snapshotVersion")
    data = payload.get("result", payload)
    if not isinstance(data, dict) or not isinstance(data.get("tools"), list):
        raise TypeError("expected a complete tools/list result")
    if data.get("nextCursor") is not None:
        raise ValueError("incomplete tools/list result; use capture to collect all pages")
    indexed: dict[str, dict] = {}
    for tool in data["tools"]:
        if not isinstance(tool, dict) or not isinstance(tool.get("name"), str) or not tool["name"]:
            raise ValueError("each tool needs a nonempty name")
        name = tool["name"]
        if name in indexed:
            raise ValueError(f"duplicate tool name: {name}")
        for field in ("inputSchema", "outputSchema"):
            if field == "outputSchema" and field not in tool:
                continue
            schema = tool.get(field)
            if not isinstance(schema, dict) or schema.get("type") != "object":
                raise ValueError(f"{name}.{field} must be an object schema with type=object")
            dialect = schema.get("$schema", DIALECT)
            if not isinstance(dialect, str) or dialect.rstrip("#") != DIALECT:
                raise ValueError(f"{name}.{field}: only JSON Schema draft 2020-12 is supported")
            try:
                Draft202012Validator.check_schema(schema)
            except SchemaError as error:
                raise ValueError(f"{name}.{field}: {error.message}") from error
        indexed[name] = tool
    return {"snapshotVersion": 1, "tools": [indexed[name] for name in sorted(indexed)]}


@dataclass(frozen=True)
class Change:
    severity: str
    path: str
    reason: str


ANNOTATIONS = {
    "description",
    "title",
    "examples",
    "default",
    "deprecated",
    "readOnly",
    "writeOnly",
    "$comment",
}
LIMITS = {
    "minimum": 1,
    "exclusiveMinimum": 1,
    "minLength": 1,
    "minItems": 1,
    "minProperties": 1,
    "maximum": -1,
    "exclusiveMaximum": -1,
    "maxLength": -1,
    "maxItems": -1,
    "maxProperties": -1,
}
KNOWN = (
    ANNOTATIONS
    | set(LIMITS)
    | {
        "type",
        "enum",
        "const",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "$schema",
    }
)
ALL_TYPES = {"null", "boolean", "object", "array", "number", "integer", "string"}


def types(schema: dict) -> set[str]:
    value = schema.get("type", ALL_TYPES)
    result = {value} if isinstance(value, str) else set(value)
    if "number" in result:
        result.add("integer")
    return result


def escape(name: str) -> str:
    return name.replace("~", "~0").replace("/", "~1")


def literal(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class UnresolvedSchema(ValueError):
    """The change needs a comparison beyond the supported local reference subset."""


def local_schema(root: dict) -> Schema:
    """Expand isolated local definition references with work and recursion limits."""
    remaining = 4096

    def expand(node: Schema, active: frozenset[str], depth: int) -> Schema:
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 80:
            raise UnresolvedSchema("local reference expansion limit reached")
        if isinstance(node, bool):
            return node
        unsupported = node.keys() - KNOWN - {"$defs", "$ref"}
        if unsupported:
            raise UnresolvedSchema(
                "manual schema comparison required: " + ", ".join(sorted(unsupported))
            )
        if "$ref" in node:
            ref = node["$ref"]
            prefix = "#/$defs/"
            if (
                set(node) - {"$ref"}
                or not ref.startswith(prefix)
                or "/" in ref[len(prefix) :]
                or "%" in ref
            ):
                raise UnresolvedSchema(
                    "only standalone local definition references can be expanded"
                )
            name = ref[len(prefix) :].replace("~1", "/").replace("~0", "~")
            if name in active or name not in root.get("$defs", {}):
                raise UnresolvedSchema("cyclic or unresolved definition: " + ref)
            return expand(root["$defs"][name], active | {name}, depth + 1)
        result = {k: v for k, v in node.items() if k != "$defs"}
        if "properties" in result:
            result["properties"] = {
                k: expand(v, active, depth + 1) for k, v in result["properties"].items()
            }
        for key in ("items", "additionalProperties"):
            if key in result:
                result[key] = expand(result[key], active, depth + 1)
        return result

    return expand(root, frozenset(), 0)


def compare_schema(source: Schema, target: Schema, path: str, changes: list[Change]) -> None:
    """Check whether values accepted by source continue to satisfy target."""
    if literal(source) == literal(target):
        return
    if source is False or target is True:
        return
    if target is False:
        changes.append(Change("breaking", path, "values previously permitted here can be rejected"))
        return
    if source is True:
        source = {}
    unknown = (source.keys() | target.keys()) - KNOWN
    if unknown:
        changes.append(
            Change(
                "review", path, "manual schema comparison required: " + ", ".join(sorted(unknown))
            )
        )
        return
    if any(literal(source.get(k)) != literal(target.get(k)) for k in ANNOTATIONS):
        changes.append(Change("review", path, "schema annotations changed"))
    # A finite source allows exact inclusion checks, including intersecting const and enum.
    if "const" in source or "enum" in source:

        def has_references(value: Any) -> bool:
            if isinstance(value, list):
                return any(has_references(item) for item in value)
            return isinstance(value, dict) and (
                bool(value.keys() & {"$ref", "$dynamicRef", "$schema"})
                or any(has_references(v) for v in value.values())
            )

        if has_references(source) or has_references(target):
            changes.append(
                Change("review", path, "literal comparison needs schema reference resolution")
            )
            return
        candidates = [source["const"]] if "const" in source else source["enum"]
        source_validator = Draft202012Validator(source)
        target_validator = Draft202012Validator(target)
        for value in candidates:
            if source_validator.is_valid(value) and not target_validator.is_valid(value):
                changes.append(
                    Change(
                        "breaking",
                        path,
                        "a previously allowed literal is rejected: " + literal(value),
                    )
                )
                break
        return
    if not types(source) <= types(target):
        changes.append(
            Change(
                "breaking", path + "/type", "allowed types narrowed in the compatibility direction"
            )
        )
    for k, direction in LIMITS.items():
        if k in target and (k not in source or direction * target[k] > direction * source[k]):
            changes.append(
                Change(
                    "breaking",
                    path + "/" + k,
                    "constraint tightened in the compatibility direction",
                )
            )

    def choices(s: dict) -> set[str] | None:
        if "const" in s:
            return {literal(s["const"])}
        return {literal(v) for v in s["enum"]} if "enum" in s else None

    src, dst = choices(source), choices(target)
    if dst is not None and (src is None or not src <= dst):
        changes.append(
            Change(
                "breaking", path, "allowed literal values narrowed in the compatibility direction"
            )
        )
    if "object" in types(source) & types(target):
        extra = set(target.get("required", [])) - set(source.get("required", []))
        if extra:
            changes.append(
                Change(
                    "breaking",
                    path + "/required",
                    "missing presence guarantee: " + ", ".join(sorted(extra)),
                )
            )
        a, b = source.get("properties", {}), target.get("properties", {})
        additional_a = source.get("additionalProperties", True)
        additional_b = target.get("additionalProperties", True)
        for key in sorted(a.keys() | b.keys()):
            compare_schema(
                a.get(key, additional_a),
                b.get(key, additional_b),
                path + "/properties/" + escape(key),
                changes,
            )
        compare_schema(additional_a, additional_b, path + "/additionalProperties", changes)
    if "array" in types(source) & types(target):
        compare_schema(
            source.get("items", True), target.get("items", True), path + "/items", changes
        )


def compare(before: Mapping, after: Mapping) -> list[Change]:
    old = {t["name"]: t for t in snapshot(before)["tools"]}
    new = {t["name"]: t for t in snapshot(after)["tools"]}
    changes: list[Change] = []
    for name in sorted(old.keys() | new.keys()):
        path = "/tools/" + escape(name)
        if name not in new:
            changes.append(Change("breaking", path, "tool removed"))
            continue
        if name not in old:
            changes.append(Change("compatible", path, "tool added"))
            continue
        a, b = old[name], new[name]
        for key in sorted((a.keys() | b.keys()) - {"name", "inputSchema", "outputSchema"}):
            if literal(a.get(key)) != literal(b.get(key)):
                changes.append(Change("review", path + "/" + escape(key), "tool metadata changed"))
        for key in ("inputSchema", "outputSchema"):
            if key not in a and key not in b:
                continue
            target_path = path + "/" + key
            if key not in b or key not in a:
                changes.append(
                    Change(
                        "breaking" if key not in b else "review",
                        target_path,
                        "output schema removed" if key not in b else "output schema introduced",
                    )
                )
                continue
            if literal(a[key]) == literal(b[key]):
                continue
            count = len(changes)
            source, target = (a[key], b[key]) if key == "inputSchema" else (b[key], a[key])
            try:
                compare_schema(local_schema(source), local_schema(target), target_path, changes)
            except UnresolvedSchema as error:
                changes.append(Change("review", target_path, str(error)))
            if len(changes) == count:
                changes.append(
                    Change("compatible", target_path, "no incompatible constraint change detected")
                )
    return changes
