# Galvana offline scenario MCP

`describe_offline_demo` returns the runnable command and declared inputs for the fixed
[offline simulation starter](../../README.md#offline-simulation-starter). A client can check the
mesh dimensions, nominal workload, output cadence, and frame units before running the simulation
with that command. Nominal counts describe the requested settings. The starter's regression test
checks the actual time-stepping output.

Set up the standalone environment from the repository root with Python 3.11 and
[uv](https://docs.astral.sh/uv/):

```sh
uv sync --locked --project scripts/mcp-server --python 3.11
uv run --offline --locked --project scripts/mcp-server python scripts/mcp-server/server.py
```

Use absolute paths to the project directory and `server.py` when configuring an MCP client.
The tool takes an empty object and reads the checked-in scenario through local stdio.

Run the contract and stdio tests from the same environment:

```sh
uv run --offline --locked --project scripts/mcp-server python -m unittest discover -s scripts/mcp-server
```
