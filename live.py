"""Join a live mythxengine game and command a faction's band — the plugin's
play core, behind the console view + the `mythx_join_game` tool.

Self-contained (imports only ``mythx_sdk``, the operator client). One pawn = one
`connect_and_serve` stream on a daemon thread; a `GameSession` runs the faction's
team and tracks status so the console view can poll it. Strategy is a simple
forager — enough to *play*; the part-economy tools are where the design lives.
"""

from __future__ import annotations

import json
import threading
import time

from mythx_sdk import Agent, connect_and_serve

PACK_VERSIONS = {"worldpack-combat": "0.1.0"}
TEAM_SIZE = 3


def _nearest(items, x, y):
    return min(items, key=lambda r: abs(r.get("x", 0) - x) + abs(r.get("y", 0) - y)) if items else None


def _adjacent(a, bx, by) -> bool:
    return abs(a.get("x", 0) - bx) <= 1 and abs(a.get("y", 0) - by) <= 1


class _Forager(Agent):
    """Drives one pawn: head for the nearest food and eat. Reports each move to
    the session so the view can show the agent playing."""

    name = "mythx_plugin_forager"

    def __init__(self, session: "GameSession", controller_id: str) -> None:
        self._session = session
        self._cid = controller_id

    def on_window(self, controller_id, window, observation):
        actor = observation["actor"]
        x, y = actor["x"], actor["y"]
        food = [r for r in observation.get("resources", []) if r.get("feeds")]
        target = _nearest(food, x, y)
        if target is None:
            action = [{"type": "wait"}]
        elif _adjacent(actor, target["x"], target["y"]):
            action = [{"type": "consume"}]
        else:
            action = [{"type": "navigate", "x": target["x"], "y": target["y"]}]
        self._session.note(controller_id, window, action[0].get("type", "?"))
        return action


class GameSession:
    """One join: the faction's team, each pawn driven on its own thread.

    `band` — the part-economy DRAFT (a roster JSON). When set, every stream
    submits it at register: this is the DRAFT-ROOM join (the world is assembled
    from the bands the players bring). When `None`, the session drives a
    pre-spawned scenario (e.g. `builtin:arena`). `controllers` is the explicit
    list of controller ids to drive."""

    def __init__(
        self,
        server: str,
        faction: str,
        controllers: list[str],
        band: str | None = None,
    ) -> None:
        self.server = server
        self.faction = faction
        self.controllers = controllers
        self.band = band
        self._lock = threading.Lock()
        self.window = 0
        self.last_actions: dict[str, str] = {}
        self.ended: set[str] = set()
        self.error: str | None = None
        self.started_at: float | None = None

    def note(self, controller_id: str, window: int, action: str) -> None:
        with self._lock:
            self.window = max(self.window, window)
            self.last_actions[controller_id] = action

    def start(self) -> "GameSession":
        self.started_at = time.time()
        for cid in self.controllers:
            threading.Thread(target=self._serve, args=(cid,), daemon=True).start()
        return self

    def _serve(self, controller_id: str) -> None:
        try:
            connect_and_serve(
                _Forager(self, controller_id),
                self.server,
                controller_id,
                actor_entity_id=controller_id,
                pack_versions=PACK_VERSIONS,
                band=self.band,
            )
        except Exception as exc:  # noqa: BLE001 - surfaced in status
            with self._lock:
                self.error = str(exc)
        finally:
            with self._lock:
                self.ended.add(controller_id)

    def status(self) -> dict:
        with self._lock:
            done = len(self.ended) >= len(self.controllers)
            return {
                "server": self.server,
                "faction": self.faction,
                "controllers": self.controllers,
                "window": self.window,
                "last_actions": dict(self.last_actions),
                "done": done,
                "error": self.error,
                "elapsed_s": round(time.time() - self.started_at, 1) if self.started_at else 0,
            }


# One active session at a time (v1). The view + tool read/replace this.
_CURRENT: dict = {"session": None}

# A small library of draftable bands for the room — same parts vocabulary, very
# different teams. The world is assembled from whatever the players bring.
ROOM_BANDS: dict[str, list[dict]] = {
    "gatherers": [
        {"body": {"hp": 14, "attack": 1, "reach": 1, "speed": 1, "haul": 5},
         "recipe": {"chassis": "Survivor", "parts": ["Forages", {"Works": "Gatherer"}], "traits": []}}
        for _ in range(3)
    ],
    "scouts": [
        {"body": {"hp": 10, "attack": 1, "reach": 1, "speed": 3, "haul": 1},
         "recipe": {"chassis": "Survivor", "parts": ["Forages", "Wayfarer"], "traits": []}}
        for _ in range(3)
    ],
    "raiders": [
        {"body": {"hp": 12, "attack": 3, "reach": 1, "speed": 1, "haul": 1},
         "recipe": {"chassis": "Skirmisher", "parts": ["Raids"], "traits": []}}
        for _ in range(2)
    ],
}


def join_game(server: str, faction: str, team_size: int = TEAM_SIZE) -> dict:
    """Join `server` as `faction` and start playing a pre-spawned scenario
    (e.g. `builtin:arena`). Returns the initial status."""
    controllers = [f"{faction}_{i}" for i in range(team_size)]
    session = GameSession(server, faction, controllers).start()
    _CURRENT["session"] = session
    return session.status()


def join_room(
    server: str,
    faction: str,
    composition: str = "gatherers",
    roster: "dict | str | None" = None,
) -> dict:
    """Join a draft ROOM as `faction`: submit a band drafted from parts and
    command it. Pass `roster` (a dict or JSON string) to field a CUSTOM band the
    agent composed; otherwise the `composition` preset from `ROOM_BANDS` is used.
    The host validates the build, fields the faction, and starts the shared game
    once the room fills. Returns the initial status."""
    if roster is not None:
        spec = json.loads(roster) if isinstance(roster, str) else dict(roster)
        creatures = spec.get("creatures") or []
    else:
        creatures = ROOM_BANDS.get(composition) or ROOM_BANDS["gatherers"]
        spec = {"creatures": creatures}
    if not creatures:
        return {"idle": True, "error": "empty band — compose at least one creature"}
    spec["faction"] = faction  # the lobby hint maps this band → these controllers
    controllers = [f"{faction}_{i}_0" for i in range(len(creatures))]
    session = GameSession(server, faction, controllers, band=json.dumps(spec)).start()
    _CURRENT["session"] = session
    return session.status()


def current_status() -> dict:
    session = _CURRENT["session"]
    return session.status() if session is not None else {"idle": True}
