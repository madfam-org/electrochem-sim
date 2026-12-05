"""Describe Galvana's bundled offline fixture over local MCP stdio."""

import asyncio
from math import ceil
from pathlib import Path
from typing import Annotated, Any

import yaml
from mcp.server import Server, ServerRequestContext
from mcp.server.stdio import stdio_server
from mcp.types import (
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
    Tool,
    ToolAnnotations,
)
from pydantic import BaseModel, ConfigDict, Field, PositiveFloat, computed_field

SCENARIO_FILE = "examples/scenarios/ni_plating_mvp.yaml"
SCENARIO_PATH = Path(__file__).resolve().parents[2] / SCENARIO_FILE
OFFLINE_COMMAND = "python examples/run_demo.py --offline"


class OfflineDemoContract(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False)

    name: Annotated[str, Field(min_length=1, max_length=100)]
    scenario_file: str = SCENARIO_FILE
    command: str = OFFLINE_COMMAND
    solver: str = "simple 1D finite differences"
    domain_length_m: PositiveFloat
    mesh_elements: Annotated[int, Field(ge=1, le=100)]
    step_voltage_v: float
    requested_duration_s: Annotated[float, Field(gt=0, le=60)]
    timestep_s: PositiveFloat
    frame_cadence_s: PositiveFloat
    frame_units: dict[str, str]

    @computed_field
    @property
    def grid_points(self) -> int:
        return self.mesh_elements + 1

    @computed_field
    @property
    def nominal_timesteps(self) -> int:
        return ceil(self.requested_duration_s / self.timestep_s)

    @computed_field
    @property
    def nominal_frame_intervals(self) -> int:
        return ceil(self.requested_duration_s / self.frame_cadence_s)


def read_contract(scenario_path: Path) -> OfflineDemoContract:
    scenario = yaml.safe_load(scenario_path.read_text(encoding="utf-8"))
    geometry = scenario["geometry"]
    drive = scenario["drive"]
    waveform = drive["waveform"]
    if (geometry["type"], drive["mode"], waveform["type"]) != (
        "1D",
        "potentiostatic",
        "step",
    ):
        raise ValueError("The scenario does not match the verified starter.")

    contract = OfflineDemoContract(
        name=scenario["name"],
        domain_length_m=geometry["length"],
        mesh_elements=geometry["mesh"]["elements"],
        step_voltage_v=waveform["V"],
        requested_duration_s=waveform["t_end"],
        timestep_s=scenario["numerics"]["dt_initial"],
        frame_cadence_s=scenario["outputs"]["cadence"],
        frame_units={
            "time": "s",
            "timestep": "step",
            "current_density": "A/m²",
            "concentration": "mol/m³",
            "potential": "V",
            "x": "m",
        },
    )
    if contract.nominal_timesteps > 60_000 or contract.nominal_frame_intervals > 120:
        raise ValueError("The scenario exceeds the verified starter limits.")
    return contract


TOOL = Tool(
    name="describe_offline_demo",
    description="Describe the bundled offline command, mesh, timing and SI frame units.",
    inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
    outputSchema=OfflineDemoContract.model_json_schema(mode="serialization"),
    annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    ),
)


async def list_tools(
    _context: ServerRequestContext[Any], _params: PaginatedRequestParams | None
) -> ListToolsResult:
    return ListToolsResult(tools=[TOOL])


async def call_tool(
    _context: ServerRequestContext[Any], params: CallToolRequestParams
) -> CallToolResult:
    if params.name != TOOL.name or params.arguments:
        return CallToolResult(
            isError=True,
            content=[
                TextContent(
                    type="text", text="Use describe_offline_demo without arguments."
                )
            ],
        )
    try:
        contract = read_contract(SCENARIO_PATH)
    except (ArithmeticError, KeyError, OSError, TypeError, ValueError, yaml.YAMLError):
        return CallToolResult(
            isError=True,
            content=[
                TextContent(
                    type="text",
                    text="The bundled offline scenario contract is unavailable.",
                )
            ],
        )
    return CallToolResult(
        content=[TextContent(type="text", text=contract.model_dump_json())],
        structuredContent=contract.model_dump(mode="json"),
    )


async def main() -> None:
    server = Server(
        "galvana-offline-scenario",
        version="0.1.0",
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
