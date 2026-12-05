import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from textwrap import dedent

import yaml
from mcp import Client, StdioServerParameters
from server import OFFLINE_COMMAND, SCENARIO_PATH, read_contract


class ScenarioContractTests(unittest.TestCase):
    def test_projection_matches_the_runnable_yaml(self):
        source = yaml.safe_load(SCENARIO_PATH.read_text(encoding="utf-8"))
        result = read_contract(SCENARIO_PATH)
        self.assertEqual(result.name, source["name"])
        self.assertEqual(result.domain_length_m, source["geometry"]["length"])
        self.assertEqual(result.mesh_elements, source["geometry"]["mesh"]["elements"])
        self.assertEqual(result.step_voltage_v, source["drive"]["waveform"]["V"])
        self.assertEqual(
            result.requested_duration_s, source["drive"]["waveform"]["t_end"]
        )
        self.assertEqual(result.timestep_s, source["numerics"]["dt_initial"])
        self.assertEqual(result.frame_cadence_s, source["outputs"]["cadence"])
        self.assertEqual(result.grid_points, 101)
        self.assertEqual(result.nominal_timesteps, 60_000)
        self.assertEqual(result.nominal_frame_intervals, 120)
        self.assertEqual(result.command, OFFLINE_COMMAND)
        project = SCENARIO_PATH.parents[2]
        self.assertEqual(
            result.scenario_file, SCENARIO_PATH.relative_to(project).as_posix()
        )
        self.assertIn(
            f"\n{result.command}\n", (project / "README.md").read_text(encoding="utf-8")
        )
        self.assertEqual(
            result.frame_units,
            {
                "time": "s",
                "timestep": "step",
                "current_density": "A/m²",
                "concentration": "mol/m³",
                "potential": "V",
                "x": "m",
            },
        )

    def test_refuses_an_out_of_bounds_fixture(self):
        source = yaml.safe_load(SCENARIO_PATH.read_text(encoding="utf-8"))
        source["numerics"]["dt_initial"] = 0.00001
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "scenario.yaml"
            path.write_text(yaml.safe_dump(source), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "verified starter limits"):
                read_contract(path)


class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_reads_a_bounded_contract_without_network_or_solver_imports(self):
        guard = dedent(
            """
            import runpy
            import socket
            import sys

            def blocked(*args, **kwargs):
                raise AssertionError("the stdio server attempted network I/O")

            socket.create_connection = blocked
            socket.getaddrinfo = blocked
            socket.socket.bind = blocked
            socket.socket.connect = blocked
            socket.socket.connect_ex = blocked
            socket.socket.sendto = blocked
            runpy.run_path(sys.argv[1], run_name="__main__")
            """
        )
        self.assertNotIn("numpy", sys.modules)
        self.assertNotIn("scipy", sys.modules)
        with tempfile.TemporaryDirectory() as scratch:
            params = StdioServerParameters(
                command=sys.executable,
                args=[
                    "-B",
                    "-I",
                    "-c",
                    guard,
                    str(Path(__file__).resolve().with_name("server.py")),
                ],
                cwd=scratch,
            )
            async with asyncio.timeout(10):
                async with Client(params, mode="legacy") as client:
                    tools = (await client.list_tools()).tools
                    self.assertEqual(
                        [tool.name for tool in tools], ["describe_offline_demo"]
                    )
                    self.assertTrue(tools[0].annotations.read_only_hint)
                    self.assertFalse(tools[0].input_schema["additionalProperties"])
                    result = await client.call_tool("describe_offline_demo", {})
                    self.assertFalse(result.is_error)
                    self.assertEqual(
                        result.structured_content,
                        read_contract(SCENARIO_PATH).model_dump(),
                    )
                    for name, arguments in (
                        ("describe_offline_demo", {"scenario_file": "/tmp/other.yaml"}),
                        ("run_simulation", {}),
                    ):
                        refusal = await client.call_tool(name, arguments)
                        self.assertTrue(refusal.is_error)
            self.assertEqual(list(Path(scratch).iterdir()), [])
