"""MythxEngine protoAgent plugin — design a survival band from parts, test it.

Two tools turn the agent into a creature designer:
  - `mythx_part_catalog` — the parts you can buy (body + behavior), their costs,
    and the budget. The design space.
  - `mythx_draft_and_run` — submit a band (BandRoster JSON); the host validates
    the build against the budget, then runs it autonomously in a generated
    world. Returns the outcome (survivors / foraged / windows) so the agent can
    iterate — the spore loop.

A plugin is a directory with a `protoagent.plugin.yaml` manifest and this module
exposing `register(registry)` (ADR 0001). The core logic lives in `engine.py`
(langchain-free, unit-tested); here we wrap it as LangChain tools.
"""

from __future__ import annotations

import json

from langchain_core.tools import tool

from . import engine


def _make_tools(host_bin: str, default_seed: int):
    @tool
    def mythx_part_catalog() -> str:
        """The mythxengine part catalog: chassis, behavior parts, body stats, their
        point costs, the band budget, and the roster JSON schema. Read this first
        to design a band you can afford."""
        return json.dumps(engine.PART_CATALOG, indent=2)

    @tool
    def mythx_draft_and_run(roster_json: str, seed: int | None = None) -> str:
        """Draft a band and run it autonomously in a generated survival world.

        `roster_json` is a BandRoster JSON, e.g.:
        {"creatures": [
          {"body": {"hp":16,"attack":1,"reach":1,"speed":1,"haul":6},
           "recipe": {"chassis":"Survivor","parts":["Forages",{"Works":"Gatherer"}],"traits":[]}},
          {"body": {"hp":10,"attack":1,"reach":1,"speed":3,"haul":1},
           "recipe": {"chassis":"Survivor","parts":["Forages","Wayfarer"],"traits":[]}}
        ]}

        The host validates the build against the budget (over-budget → rejected
        with a reason), then the band plays itself and the result reports
        survivors / foraged / windows. Iterate: adjust parts, run again.
        """
        try:
            roster = json.loads(roster_json)
        except json.JSONDecodeError as exc:
            return json.dumps({"accepted": False, "reason": f"roster_json is not valid JSON: {exc}"})
        s = default_seed if seed is None else int(seed)
        return json.dumps(engine.run_draft(host_bin, roster, seed=s))

    return [mythx_part_catalog, mythx_draft_and_run]


def register(registry) -> None:
    """Entry point — called once at load with a PluginRegistry (ADR 0001)."""
    cfg = registry.config
    host_bin = cfg.get("host_bin", "mythx_host")
    default_seed = int(cfg.get("default_seed", 0))
    for t in _make_tools(host_bin, default_seed):
        registry.register_tool(t)
    registry.register_skill_dir("skills")  # the design-a-band SKILL
