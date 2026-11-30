# MCP Contract Review

Compare the tools advertised by two Model Context Protocol server versions. Capture a trusted stdio server or normalize saved `tools/list` responses, then review changes with stable JSON paths and CI exit codes.

## Try the example

From a source checkout with Python 3.10+:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install '.[live]'
mcp-contract-review diff examples/baseline.json examples/candidate.json
```

The example exits 1. It finds a newly required input (`locale`) and an output field (`id`) that now permits null. For offline comparison, installing with `pip install .` is sufficient.

## Capture and compare

```sh
mcp-contract-review capture -o baseline.json -- python examples/server.py
mcp-contract-review snapshot examples/candidate.json -o candidate.json
mcp-contract-review diff baseline.json candidate.json --json --fail-on review
```

Capture launches the supplied executable, negotiates the session with the official Python MCP client and follows all `tools/list` pages. It never calls an advertised tool. The executable runs with the permissions of the shell user. Use `--timeout SECONDS` before `--` to bound collection. Capture accepts local stdio commands. For other transports, export the complete list using your client and pass it to `snapshot`.

`snapshot` accepts a complete JSON-RPC result, a plain object containing `tools`, or a version 1 snapshot. Pass `-` to read stdin. It validates top-level input/output schemas, rejects partial pages and duplicate names, sorts tools and object keys, and atomically replaces an output file after validation succeeds.

## How compatibility is assessed

An updated server must continue to accept inputs that callers could send before. Its new outputs should stay inside the old output contract. The checker compares inputs from baseline to candidate and outputs in the opposite direction.

| Classification | Examples |
| --- | --- |
| breaking | Removed tool, narrower input type, newly required input, removed output guarantee or broadened output type. |
| review | Changed description or metadata, introduction of an output schema, or a changed schema involving an unsupported keyword. |
| compatible | Added tool, widened input, or tightened output under the supported rules. |

Supported checks cover property presence, open/closed objects, additional property schemas, nested array items, types, literal choices and simple bounds in JSON Schema 2020-12. Adding a named constraint to an open input object can break callers that previously used that arbitrary key. Complex schema composition, references and patterns require review. The checker compares constraints conservatively. Equivalent formulations or redundant constraints can be flagged. It does not prove full JSON Schema equivalence or assess a tool's runtime behavior.

The default CI threshold is `breaking`. Use `--fail-on review` to block both reviews and breaking changes or `--fail-on never` for an informational report. Exit codes are 0 for a completed comparison below threshold, 1 for changes meeting the threshold and 2 for invalid input or capture failure.

## Development

```sh
python -m pip install -e '.[dev,live]'
ruff check .
ruff format --check .
mypy src
python -m unittest discover -s tests -v
python -m build
```

For a rule change, include before/after tool definitions and tests for both input and output directions. The integration test starts the bundled stdio server and inspects its advertised tool.

[MCP tools specification](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) · [MIT license](LICENSE)
