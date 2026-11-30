# MCP Contract Review

English · [한국어](README.ko.md)

Compare the tools advertised by two Model Context Protocol server versions. Capture a trusted stdio server or normalize saved `tools/list` responses, then review changes with stable JSON paths and CI exit codes.

Use it in a server release review when existing clients already depend on a tool. In the bundled lookup example, an old client can send just `term` and treat the returned `id` as a string. The candidate requires `locale` and permits a null `id`. Both changes can break that client.

## Get the source or install a release

To run the examples below, clone the repository and work from its root.

```sh
git clone https://github.com/Xixn2/mcp-contract-review.git
cd mcp-contract-review
```

To install the packaged tool in another project, download `mcp_contract_review-0.2.0-py3-none-any.whl` from [Releases](https://github.com/Xixn2/mcp-contract-review/releases) and run this command in the download directory. Use Python 3.10 or later in a virtual environment.

```sh
python -m pip install mcp_contract_review-0.2.0-py3-none-any.whl
```

## Read the example report

The [baseline](examples/baseline.json) and [candidate](examples/candidate.json) describe one `lookup` tool. In the first line below, a request that used to work now needs another field. In the second, an existing caller that expects a string can receive null.

```text
BREAKING /tools/lookup/inputSchema/required — missing presence guarantee: locale
BREAKING /tools/lookup/outputSchema/properties/id/type — allowed types narrowed in the compatibility direction
```

## Try the example

From a source checkout with Python 3.10+:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install '.[live]'
mcp-contract-review diff examples/baseline.json examples/candidate.json
```

On Windows PowerShell activate the environment with `.\.venv\Scripts\Activate.ps1`. You can also invoke `.\.venv\Scripts\python.exe -m pip` directly.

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

Supported checks cover property presence, open/closed objects, additional property schemas, nested array items, types, literal choices and simple bounds in JSON Schema 2020-12. Adding a named constraint to an open input object can break callers that previously used that arbitrary key. Standalone local references to entries in `$defs` are expanded with depth and work limits. Cycles, external references, complex schema composition and patterns require review. Finite enum or const values are checked against the actual target constraints. The checker compares constraints conservatively. Equivalent formulations or redundant constraints can be flagged. It does not prove full JSON Schema equivalence or assess a tool's runtime behavior.

The default CI threshold is `breaking`. Use `--fail-on review` to block both reviews and breaking changes or `--fail-on never` for an informational report. Exit codes are 0 for a completed comparison below threshold, 1 for changes meeting the threshold and 2 for invalid input or capture failure.

## Compare in a browser

```sh
mcp-contract-review web
mcp-contract-review web --baseline baseline.json --candidate candidate.json
mcp-contract-review web --baseline baseline.json --server python examples/server.py
```

Open the printed address (default port 8766). Paste JSON, choose local files, or start the host with an explicit baseline and candidate. The optional stdio command is selected by the host operator and captured once at startup. The browser runs the same comparison through an HTML form. Pasting works with JavaScript disabled.

For another device on the same trusted network, start `mcp-contract-review web --bind 0.0.0.0` and visit the host computer's LAN IP and port. The host receives the submitted JSON. People who can reach the service can read its preloaded sample or snapshot. The default listens only on loopback. For shared deployments, put TLS and access control at the proxy. Use Ctrl+C to stop the host.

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

[MCP tools specification](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) · [MIT license](LICENSE) · [한국어 라이선스 안내](LICENSE.ko.md)
