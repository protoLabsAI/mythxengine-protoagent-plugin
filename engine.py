"""MythxEngine plugin core — the part catalog + the draft-and-run loop.

Kept free of any protoAgent / langchain import so it can be unit-tested on its
own; `__init__.py` wraps these in LangChain `@tool`s. The draft-and-run shells
out to a built `mythx_host` (`serve --draft`), exactly as the roster ladder does.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

# The part catalog — mirrors `worldplay`'s `PartCatalog::standard()` + the recipe
# vocabulary, so the agent can design a band it can afford before submitting it.
# (The host is authoritative: `draft_and_run` validates server-side.)
PART_CATALOG: dict = {
    "budget": 40,
    "baseline_body_free": {"hp": 10, "attack": 1, "reach": 1, "speed": 1, "haul": 1, "armor": 0,
                           "stamina": 6, "insulation": 0},
    "body_cost_per_point_above_baseline": {
        "hp": 0.5,
        "attack": 4,
        "armor": 2,
        "reach": 4,
        "speed": 3,
        "haul": 1,
        "stamina": 1,
        "insulation": 1,
    },
    "chassis": {
        "Survivor": 0,
        "Prey": 0,
        "Wanderer": 0,
        "Skirmisher": 4,
        "Brawler": 4,
        "Turret": 4,
        "PackHunter": 4,
    },
    "behavior_part_costs": {
        "Forages": 1,
        "Works": 2,
        "Trades": 2,
        "Caravans": 2,
        "Raids": 3,
        "GearSeeker": 2,
        "Guards": 2,
        "Rescues": 2,
        "Socializes": 1,
        "Wayfarer": 1,
        "Herald": 1,
        "Juvenile": 1,
        "Mentor": 1,
    },
    "work_kinds": ["Gatherer", "Builder", "CampBuilder", "Hoarder"],
    "social_kinds": ["Socialite", "Caretaker", "Avenger"],
    "trait_costs": {"Greedy": 2, "Hardy": 2, "Bold": 2, "Discerning": 2, "Wary": 2, "Berserk": 2},
    "type_cost": 2,
    "damage_types": ["pierce", "slash", "blunt"],
    "armor_types": ["plate", "chain", "leather"],
    "type_matrix": {
        "_note": "% damage of damage_kind vs armor_kind; 100 = neutral (default). A clean cycle.",
        "pierce": {"chain": 150, "plate": 50},
        "slash": {"leather": 150, "chain": 50},
        "blunt": {"plate": 150, "leather": 50},
    },
    "roster_schema": {
        "creatures": [
            {
                "body": {"hp": "int", "attack": "int", "reach": "int", "speed": "int", "haul": "int",
                         "armor": "int", "stamina": "int (default 6)", "insulation": "int (cold worlds)",
                         "damage_kind": "<damage_type or omit>", "armor_kind": "<armor_type or omit>"},
                "recipe": {
                    "chassis": "<one of chassis>",
                    "parts": ["Forages", {"Works": "Gatherer"}, "Wayfarer"],
                    "traits": ["Wary"],
                },
            }
        ]
    },
    "notes": (
        "Baseline body is free; you pay per point above it. DEFENSE: `armor` is flat "
        "damage soak (each blow reduced by it, min 1 still lands) — buy it to survive a "
        "fighting band; the `Wary` trait makes a creature flee a hunter while there's "
        "still room (not just when it's adjacent), so speed + cover become a real escape. "
        "ENDURANCE: `stamina` (default 6) is the tiles it can move before resting — buy it "
        "for a kiter/runner that sustains the chase. `insulation` shrugs off cold per window "
        "(only bites in a cold world). `Berserk` makes a cornered non-fighter bite back. "
        "TYPES (the rock-paper-scissors): give a creature a `damage_kind` and/or `armor_kind` "
        "(2 pts each) — see `type_matrix`. A type is strong vs one armor (150%), weak vs "
        "another (50%), neutral vs untyped, so it's a gamble: reading the opponent's type "
        "(scout the field) beats out-spending it. e.g. pierce shreds chain but bounces off plate. "
        "A fighting chassis (Skirmisher/Brawler/Turret/PackHunter) costs a surcharge. "
        "Works/Socializes are tagged parts, e.g. {\"Works\": \"Gatherer\"}. Compose within "
        "the budget; the host rejects over-budget builds."
    ),
}


def draft_cost(host_bin: str, roster: dict, timeout: float = 20.0) -> dict:
    """Pre-flight: COST a drafted band against the budget WITHOUT running a game.

    Shells `mythx_host draft check` (the authoritative gate, instant — no
    simulation). Returns ``ok`` (bool), ``cost`` / ``budget`` / ``remaining``,
    ``creatures``, and on a bad build ``reason``. The composer calls this so the
    agent can iterate on a band cheaply before fielding it."""
    if not isinstance(roster, dict) or not roster.get("creatures"):
        return {"ok": False, "reason": "empty band — add at least one creature", "budget": PART_CATALOG["budget"]}
    tmp = Path(tempfile.mkdtemp(prefix="mythx_cost_"))
    roster_file = tmp / "roster.json"
    roster_file.write_text(json.dumps(roster))
    try:
        proc = subprocess.run(
            [host_bin, "draft", "check", str(roster_file)],
            capture_output=True, text=True, timeout=timeout,
        )
    except FileNotFoundError:
        return {"ok": False, "reason": f"mythx_host not found at '{host_bin}' — build it: cargo build -p mythx_host"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "reason": "cost check timed out"}
    out = (proc.stdout or "").strip()
    try:
        return json.loads(out.splitlines()[-1]) if out else {"ok": False, "reason": "no output"}
    except (json.JSONDecodeError, IndexError):
        return {"ok": False, "reason": (proc.stderr or out or "cost check failed").strip()}


def run_draft(host_bin: str, roster: dict, seed: int = 0, timeout: float = 180.0) -> dict:
    """Validate + run a drafted band autonomously in a generated survival world.

    Returns a result dict: ``accepted`` (bool), and on acceptance ``survivors`` /
    ``band_size`` / ``windows`` / ``foraged``; on rejection, ``reason`` (the
    host's gate message — e.g. over budget). The band plays itself
    (recipe-as-agent, in-process), so this measures the *composition*.
    """
    creatures = roster.get("creatures") if isinstance(roster, dict) else None
    if not creatures:
        return {"accepted": False, "reason": "empty band — add at least one creature"}

    tmp = Path(tempfile.mkdtemp(prefix="mythx_draft_"))
    roster_file = tmp / "roster.json"
    roster_file.write_text(json.dumps(roster))
    out_dir = tmp / "out"

    cmd = [
        host_bin, "serve", "placeholder", str(out_dir),
        "--draft", str(roster_file), "--seed", str(seed), "--addr", "127.0.0.1:0",
    ]
    for i in range(len(creatures)):
        cmd += ["--in-process", f"operator_a_{i}_0"]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return {"accepted": False, "reason": f"mythx_host not found at '{host_bin}' — build it: cargo build -p mythx_host"}
    except subprocess.TimeoutExpired:
        return {"accepted": False, "reason": "run timed out"}

    if proc.returncode != 0:
        # Rejected (over budget / malformed) — surface the host's gate message.
        blob = (proc.stderr or proc.stdout or "").strip()
        reason = next(
            (ln.split("mythx_host:", 1)[-1].strip() for ln in blob.splitlines() if "invalid draft" in ln or "malformed" in ln),
            blob.splitlines()[-1] if blob else "rejected",
        )
        return {"accepted": False, "reason": reason}

    rec = out_dir / "recorder.jsonl"
    text = rec.read_text() if rec.exists() else ""
    deaths = text.count('"type":"died"')  # solo world → every death is a band member
    return {
        "accepted": True,
        "band_size": len(creatures),
        "survivors": max(0, len(creatures) - deaths),
        "windows": text.count('"frame":"resolution"'),
        "foraged": text.count('"type":"consumed"'),
        "seed": seed,
    }
