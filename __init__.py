"""MythxEngine protoAgent plugin — design a band, then join a game and play it.

Tools (the agent's hands):
  - `mythx_part_catalog` — the design space (body + behavior parts, costs, budget).
  - `mythx_draft_and_run` — compose a band, validate the build, run it, read the
    outcome (the spore loop).
  - `mythx_join_game` — join a running game server as a faction and command its
    band over the wire.

A console **view** (ADR 0026) — a rail dashboard to join a game from a form and
watch the agent play, window by window.

A plugin is a directory with `protoagent.plugin.yaml` + this module's
`register(registry)` (ADR 0001). Core logic lives in `engine.py` (the catalog +
draft-and-run) and `live.py` (the join/play session) — both langchain-free.
"""

from __future__ import annotations

import json

from langchain_core.tools import tool

from . import engine, live


def _make_tools(host_bin: str, default_seed: int):
    @tool
    def mythx_part_catalog() -> str:
        """The mythxengine part catalog: chassis, behavior parts, body stats, their
        point costs, the band budget, and the roster JSON schema. Read this first
        to design a band you can afford."""
        return json.dumps(engine.PART_CATALOG, indent=2)

    @tool
    def mythx_draft_and_run(roster_json: str, seed: int | None = None) -> str:
        """Draft a band (a BandRoster JSON — see mythx_part_catalog for the schema)
        and run it autonomously in a generated survival world. The host validates
        the build against the budget; the result reports survivors / foraged /
        windows so you can iterate."""
        try:
            roster = json.loads(roster_json)
        except json.JSONDecodeError as exc:
            return json.dumps({"accepted": False, "reason": f"roster_json is not valid JSON: {exc}"})
        s = default_seed if seed is None else int(seed)
        return json.dumps(engine.run_draft(host_bin, roster, seed=s))

    @tool
    def mythx_join_game(server: str, faction: str = "operator_a") -> str:
        """Join a running mythxengine game server and command a faction's band.

        `server` is the host's address (e.g. "192.168.1.50:9000"); `faction` is
        "operator_a" or "operator_b". The band plays a forager strategy and the
        console view shows it window by window. Returns the initial status; the
        game begins once every pawn has a driver."""
        return json.dumps(live.join_game(server, faction))

    @tool
    def mythx_draft_cost(roster_json: str) -> str:
        """Pre-flight a band against the budget WITHOUT running a game (instant).

        Pass a BandRoster JSON (see mythx_part_catalog for the schema); returns
        whether the build is legal, its total cost, the budget, and points
        remaining — so you can iterate on a composition cheaply before fielding
        it. The host is authoritative: a build this reports `ok` will be admitted
        at register."""
        try:
            roster = json.loads(roster_json)
        except json.JSONDecodeError as exc:
            return json.dumps({"ok": False, "reason": f"roster_json is not valid JSON: {exc}"})
        return json.dumps(engine.draft_cost(host_bin, roster))

    @tool
    def mythx_join_room(
        server: str,
        faction: str = "operator_a",
        composition: str = "gatherers",
        roster_json: str | None = None,
    ) -> str:
        """Join a multi-operator DRAFT ROOM and play the band you bring.

        Unlike `mythx_join_game` (a pre-built arena), the room ASSEMBLES the world
        from the bands the players draft. `server` is the room host (started with
        `serve placeholder out --room --players N`); `faction` is the team you
        claim ("operator_a"…). Pass `roster_json` to field a CUSTOM band you
        composed (cost-check it first with mythx_draft_cost); otherwise
        `composition` picks a preset ("gatherers", "scouts", "raiders"). The host
        validates the build, fields your faction, and starts the shared game once
        every operator has drafted. Returns the initial status."""
        roster = None
        if roster_json:
            try:
                roster = json.loads(roster_json)
            except json.JSONDecodeError as exc:
                return json.dumps({"idle": True, "error": f"roster_json is not valid JSON: {exc}"})
        return json.dumps(live.join_room(server, faction, composition, roster=roster))

    return [
        mythx_part_catalog,
        mythx_draft_and_run,
        mythx_draft_cost,
        mythx_join_game,
        mythx_join_room,
    ]


def _build_router(host_bin: str):
    """The console view + its join/status routes — mounted at /plugins/mythxengine
    (ADR 0018/0026). The `/view` iframe posts to `join` and polls `status`."""
    from fastapi import APIRouter, Body
    from fastapi.responses import HTMLResponse, JSONResponse

    router = APIRouter()

    @router.post("/join")
    async def _join(payload: dict = Body(...)) -> JSONResponse:
        server = (payload.get("server") or "").strip()
        faction = (payload.get("faction") or "operator_a").strip()
        if not server:
            return JSONResponse({"error": "server address required"}, status_code=400)
        return JSONResponse(live.join_game(server, faction))

    @router.post("/draft_cost")
    async def _draft_cost(payload: dict = Body(...)) -> JSONResponse:
        roster = payload.get("roster")
        if isinstance(roster, str):
            try:
                roster = json.loads(roster) if roster.strip() else None
            except json.JSONDecodeError as exc:
                return JSONResponse({"ok": False, "reason": f"not valid JSON: {exc}"})
        if not roster:
            return JSONResponse({"ok": False, "reason": "compose a band first"})
        return JSONResponse(engine.draft_cost(host_bin, roster))

    @router.post("/join_room")
    async def _join_room(payload: dict = Body(...)) -> JSONResponse:
        server = (payload.get("server") or "").strip()
        faction = (payload.get("faction") or "operator_a").strip()
        composition = (payload.get("composition") or "gatherers").strip()
        if not server:
            return JSONResponse({"error": "server address required"}, status_code=400)
        roster = payload.get("roster")
        if isinstance(roster, str):
            if roster.strip():
                try:
                    roster = json.loads(roster)
                except json.JSONDecodeError as exc:
                    return JSONResponse({"idle": True, "error": f"band JSON invalid: {exc}"})
            else:
                roster = None
        return JSONResponse(live.join_room(server, faction, composition, roster=roster))

    @router.get("/status")
    async def _status() -> JSONResponse:
        return JSONResponse(live.current_status())

    @router.get("/view")
    async def _view() -> HTMLResponse:
        return HTMLResponse(_VIEW_HTML)

    return router


_VIEW_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
  html,body{margin:0;height:100%;background:#0a0f14;color:#e6e6e6;
    font-family:ui-sans-serif,system-ui,-apple-system,sans-serif;padding:24px;box-sizing:border-box}
  h1{color:#9b87f2;margin:0 0 4px;font-size:20px} .sub{color:#9aa0aa;font-size:13px;margin:0 0 18px}
  .row{display:flex;gap:8px;align-items:center;margin-bottom:12px;flex-wrap:wrap}
  input,select{background:#161b22;color:#e6e6e6;border:1px solid #2a313a;border-radius:6px;padding:8px 10px;font-size:13px}
  input{min-width:200px} button{background:#9b87f2;color:#0a0f14;border:0;border-radius:6px;padding:9px 16px;font-weight:700;cursor:pointer}
  button:hover{filter:brightness(1.08)} .panel{margin-top:18px;background:#11161c;border:1px solid #20262e;border-radius:8px;padding:16px}
  .k{color:#9aa0aa;font-size:12px} .v{color:#e6e6e6;font-size:15px;font-weight:600}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:14px}
  .acts{margin-top:12px;font-family:ui-monospace,monospace;font-size:12px;color:#46c46a}
  .done{color:#9b87f2} .err{color:#e26d6d}
</style></head><body>
  <h1>Join a mythxengine game</h1>
  <p class="sub">Point at a running server, claim a faction, and watch your agent's band play it.
    <b>Arena</b> joins a pre-built world; <b>Room</b> drafts a band from parts and brings it to a shared game.</p>
  <div class="row">
    <input id="server" placeholder="host:port  (e.g. 192.168.1.50:9000)" />
    <select id="faction"><option>operator_a</option><option>operator_b</option><option>operator_c</option><option>operator_d</option></select>
  </div>
  <div class="row">
    <button id="join">Join Arena</button>
    <span class="k" style="margin:0 4px">— or draft a band —</span>
    <select id="comp"><option>gatherers</option><option>scouts</option><option>raiders</option></select>
    <button id="seed" title="load this preset into the composer below">Edit preset ↓</button>
    <button id="joinRoom">Join Room</button>
  </div>
  <details id="composer" style="margin-top:6px">
    <summary style="cursor:pointer;color:#9aa0aa;font-size:13px">Compose a custom band (overrides the preset)</summary>
    <textarea id="roster" spellcheck="false" placeholder='{"creatures":[{"body":{"hp":14,"attack":1,"reach":1,"speed":1,"haul":5},"recipe":{"chassis":"Survivor","parts":["Forages",{"Works":"Gatherer"}],"traits":[]}}]}'
      style="width:100%;min-height:120px;margin-top:8px;background:#0d1117;color:#cdd6e0;border:1px solid #2a313a;border-radius:6px;padding:10px;font-family:ui-monospace,monospace;font-size:12px;box-sizing:border-box"></textarea>
    <div class="row" style="margin-top:8px">
      <button id="check">Check cost</button>
      <span id="cost" class="k">edit the JSON, then check it against the 40-point budget.</span>
    </div>
  </details>
  <div class="panel" id="panel"><span class="k">not joined — enter a server and join.</span></div>
<script>
  // ADR 0026 handshake: the console posts the bearer + theme tokens on load.
  let bearer = null;
  window.addEventListener("message", (e) => {
    if (e && e.data && e.data.type === "protoagent:init") {
      bearer = e.data.bearer || null;
      const t = e.data.theme || {};
      if (t.accent) document.documentElement.style.setProperty("--accent", t.accent);
    }
  });
  const $ = (id) => document.getElementById(id);
  const hdr = () => bearer ? { "Authorization": "Bearer " + bearer } : {};

  $("join").onclick = async () => {
    const server = $("server").value.trim();
    if (!server) { $("panel").innerHTML = '<span class="err">enter a server address.</span>'; return; }
    $("panel").innerHTML = '<span class="k">joining arena…</span>';
    await fetch("join", { method: "POST", headers: { "content-type": "application/json", ...hdr() },
      body: JSON.stringify({ server, faction: $("faction").value }) });
    poll();
  };

  // Presets, so "Edit preset" can seed the composer with a working band.
  const PRESETS = {
    gatherers: {creatures: Array.from({length:3}, () => ({body:{hp:14,attack:1,reach:1,speed:1,haul:5},recipe:{chassis:"Survivor",parts:["Forages",{Works:"Gatherer"}],traits:[]}}))},
    scouts: {creatures: Array.from({length:3}, () => ({body:{hp:10,attack:1,reach:1,speed:3,haul:1},recipe:{chassis:"Survivor",parts:["Forages","Wayfarer"],traits:[]}}))},
    raiders: {creatures: Array.from({length:2}, () => ({body:{hp:12,attack:3,reach:1,speed:1,haul:1},recipe:{chassis:"Skirmisher",parts:["Raids"],traits:[]}}))},
  };

  $("seed").onclick = () => {
    $("roster").value = JSON.stringify(PRESETS[$("comp").value] || PRESETS.gatherers, null, 2);
    $("composer").open = true;
    $("cost").textContent = "edit the JSON, then check it against the 40-point budget.";
  };

  $("check").onclick = async () => {
    const roster = $("roster").value.trim();
    if (!roster) { $("cost").innerHTML = '<span class="err">compose a band first.</span>'; return; }
    $("cost").textContent = "checking…";
    const r = await (await fetch("draft_cost", { method: "POST", headers: { "content-type": "application/json", ...hdr() },
      body: JSON.stringify({ roster }) })).json();
    if (r.ok) $("cost").innerHTML = '<span class="done">✓ legal — cost ' + r.cost + '/' + r.budget + ' (' + r.remaining + ' left), ' + r.creatures + ' creatures</span>';
    else $("cost").innerHTML = '<span class="err">✗ ' + (r.reason || 'rejected') + '</span>';
  };

  $("joinRoom").onclick = async () => {
    const server = $("server").value.trim();
    if (!server) { $("panel").innerHTML = '<span class="err">enter a server address.</span>'; return; }
    const roster = $("roster").value.trim();  // custom band overrides the preset
    const what = roster ? "your composed band" : "a " + $("comp").value + " band";
    $("panel").innerHTML = '<span class="k">drafting ' + what + ' and joining the room…</span>';
    await fetch("join_room", { method: "POST", headers: { "content-type": "application/json", ...hdr() },
      body: JSON.stringify({ server, faction: $("faction").value, composition: $("comp").value, roster }) });
    poll();
  };

  function render(s) {
    if (s.idle) { $("panel").innerHTML = '<span class="k">not joined — enter a server and join.</span>'; return; }
    const acts = Object.entries(s.last_actions || {}).map(([c, a]) => c + "→" + a).join("  ");
    const state = s.error ? '<span class="err">error: ' + s.error + '</span>'
      : s.done ? '<span class="done">game over</span>' : '<span class="v">playing…</span>';
    $("panel").innerHTML =
      '<div class="grid">' +
      '<div><div class="k">faction</div><div class="v">' + s.faction + '</div></div>' +
      '<div><div class="k">window</div><div class="v">' + s.window + '</div></div>' +
      '<div><div class="k">elapsed</div><div class="v">' + s.elapsed_s + 's</div></div>' +
      '<div><div class="k">state</div><div>' + state + '</div></div>' +
      '</div><div class="acts">' + (acts || "&nbsp;") + '</div>';
  }
  async function poll() {
    try {
      const s = await (await fetch("status", { headers: hdr() })).json();
      render(s);
      if (!s.idle && !s.done && !s.error) setTimeout(poll, 1000);
    } catch (e) { $("panel").innerHTML = '<span class="err">' + e + '</span>'; }
  }
  poll();
</script></body></html>"""


def register(registry) -> None:
    """Entry point — called once at load with a PluginRegistry (ADR 0001)."""
    cfg = registry.config
    host_bin = cfg.get("host_bin", "mythx_host")
    default_seed = int(cfg.get("default_seed", 0))
    for t in _make_tools(host_bin, default_seed):
        registry.register_tool(t)
    registry.register_skill_dir("skills")
    # → /plugins/mythxengine/{view,join,join_room,draft_cost,status}
    registry.register_router(_build_router(host_bin))
