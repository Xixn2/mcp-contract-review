import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from mcp_contract_review.cli import main
from mcp_contract_review.core import compare, snapshot

BASE = {
    "tools": [
        {
            "name": "lookup",
            "inputSchema": {
                "type": "object",
                "additionalProperties": False,
                "properties": {"q": {"type": "string"}},
            },
            "outputSchema": {
                "type": "object",
                "properties": {"q": {"type": "string"}},
                "required": ["q"],
            },
        }
    ]
}


class Contracts(unittest.TestCase):
    def change(self, key, mutate):
        candidate = deepcopy(BASE)
        mutate(candidate["tools"][0][key])
        return {c.severity for c in compare(BASE, candidate)}

    def test_input_direction(self):
        self.assertIn("breaking", self.change("inputSchema", lambda s: s.update(required=["q"])))
        self.assertEqual(
            {"compatible"},
            self.change("inputSchema", lambda s: s["properties"].update(limit={"type": "integer"})),
        )

    def test_output_direction(self):
        self.assertIn("breaking", self.change("outputSchema", lambda s: s.pop("required")))
        self.assertIn(
            "breaking",
            self.change(
                "outputSchema", lambda s: s["properties"]["q"].update(type=["null", "string"])
            ),
        )
        self.assertEqual(
            {"compatible"},
            self.change("outputSchema", lambda s: s["properties"]["q"].update(enum=["a", "b"])),
        )

    def test_open_input_property_addition_can_constrain_prior_values(self):
        old = {"tools": [{"name": "tool", "inputSchema": {"type": "object"}}]}
        new = deepcopy(old)
        new["tools"][0]["inputSchema"]["properties"] = {"limit": {"type": "integer"}}
        self.assertIn("breaking", {c.severity for c in compare(old, new)})

    def test_array_item_narrowing_and_numeric_subtyping(self):
        def obj(item):
            return {
                "tools": [
                    {
                        "name": "tool",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"p": {"type": "array", "items": {"type": item}}},
                        },
                    }
                ]
            }

        self.assertIn("breaking", {c.severity for c in compare(obj("number"), obj("integer"))})
        self.assertEqual(
            {"compatible"}, {c.severity for c in compare(obj("integer"), obj("number"))}
        )

    def test_unknown_and_annotation_edits_require_review(self):
        self.assertEqual(
            {"review"}, self.change("inputSchema", lambda s: s.update(anyOf=[{"required": ["q"]}]))
        )
        self.assertEqual(
            {"review"}, self.change("inputSchema", lambda s: s.update(description="changed"))
        )

    def test_removed_and_added_tools(self):
        self.assertEqual(["breaking"], [c.severity for c in compare(BASE, {"tools": []})])
        self.assertEqual(["compatible"], [c.severity for c in compare({"tools": []}, BASE)])

    def test_envelope_idempotence_and_order(self):
        self.assertEqual(snapshot({"result": BASE, "id": 1}), snapshot(snapshot(BASE)))
        self.assertEqual(compare(BASE, BASE), [])

    def test_invalid_and_paginated_files(self):
        for bad in (
            [],
            {"tools": [{}, {}]},
            {"tools": BASE["tools"] * 2},
            {**BASE, "nextCursor": "another"},
            {"tools": [{"name": "bad", "inputSchema": {"type": "object", "required": 123}}]},
        ):
            with self.subTest(bad=bad), self.assertRaises((TypeError, ValueError)):
                snapshot(bad)

    def test_cli_diff_and_invalid_input(self):
        self.assertEqual(main(["diff", "examples/baseline.json", "examples/candidate.json"]), 1)
        self.assertEqual(
            main(
                ["diff", "examples/baseline.json", "examples/candidate.json", "--fail-on", "never"]
            ),
            0,
        )
        self.assertEqual(main(["diff", "not-a-file", "examples/candidate.json"]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "snapshot.json"
            self.assertEqual(main(["snapshot", "examples/baseline.json", "-o", str(target)]), 0)
            self.assertEqual(json.loads(target.read_text())["snapshotVersion"], 1)
            original = target.read_bytes()
            self.assertEqual(main(["snapshot", "missing", "-o", str(target)]), 2)
            self.assertEqual(target.read_bytes(), original)

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "install [live] for stdio integration")
    def test_live_stdio_initialization_and_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "tools.json"
            run = subprocess.run(
                [
                    "mcp-contract-review",
                    "capture",
                    "--timeout",
                    "15",
                    "-o",
                    str(target),
                    "--",
                    sys.executable,
                    "examples/server.py",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=25,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(target.read_text())["tools"][0]["name"], "lookup")

    def test_intersection_of_const_and_enum_is_checked(self):
        before = deepcopy(BASE)
        old = before["tools"][0]["inputSchema"]["properties"]["q"]
        old.update(const="yes")
        after = deepcopy(before)
        after["tools"][0]["inputSchema"]["properties"]["q"].update(enum=["no"])
        self.assertIn("breaking", {c.severity for c in compare(before, after)})

    def test_equal_numeric_literals_and_boolean_values(self):
        def obj(value):
            return {
                "tools": [
                    {
                        "name": "t",
                        "inputSchema": {"type": "object", "properties": {"n": {"const": value}}},
                    }
                ]
            }

        self.assertEqual({"compatible"}, {c.severity for c in compare(obj(1), obj(1.0))})
        self.assertIn("breaking", {c.severity for c in compare(obj(1), obj(True))})

    def test_repeated_keys_and_nonfinite_numbers_in_files(self):
        from mcp_contract_review.core import load_json

        for value in ['{"tools":[],"tools":[]}', '{"extra":NaN}']:
            with self.assertRaises(ValueError):
                load_json(value)

    def test_local_reference_change_is_classified_and_cycles_go_to_review(self):
        defs = {"term": {"type": "string"}}
        contract = {
            "tools": [
                {
                    "name": "find",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"q": {"$ref": "#/$defs/term"}},
                        "$defs": defs,
                    },
                }
            ]
        }
        after = deepcopy(contract)
        target = after["tools"][0]["inputSchema"]["$defs"]
        target["term"]["minLength"] = 3
        self.assertIn("breaking", {c.severity for c in compare(contract, after)})
        target["term"] = {"$ref": "#/$defs/term"}
        self.assertEqual({"review"}, {c.severity for c in compare(contract, after)})

    def test_windows_bom_and_numeric_overflow(self):
        from mcp_contract_review.core import load_json

        self.assertEqual(load_json('\ufeff{"term":"한글"}'), {"term": "한글"})
        with self.assertRaises(ValueError):
            load_json('{"maximum":1e9999}')
