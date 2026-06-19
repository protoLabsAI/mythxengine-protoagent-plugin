# MythxEngine — a protoAgent plugin

Turn a [protoAgent](https://github.com/protoLabsAI/protoAgent) agent into a
**creature designer**: it composes a band of creatures from parts on a fixed
budget and tests it in a generated mythxengine survival world — the part-economy
and the spore loop as agent tools.

## What it contributes
- **`mythx_part_catalog`** — the design space: body stats (hp/attack/reach/speed/haul),
  chassis, behavior parts, their point costs, the budget, and the roster schema.
- **`mythx_draft_and_run`** — submit a `BandRoster` JSON; the host validates the
  build against the budget (over-budget → rejected with a reason), then runs the
  band autonomously in a generated world and returns the outcome (survivors /
  foraged / windows). The agent iterates.
- **`mythx_join_game`** — join a running game **server** as a faction and command
  its band over the wire (the network-multiplayer client, in-plugin).
- **`mythx_draft_cost`** — pre-flight a band against the budget **without running
  a game** (instant): legal? total cost, budget, points left. The cheap inner
  loop of composing — iterate a build before fielding it.
- **`mythx_join_room`** — join a multi-operator **draft room**: submit a band
  (a preset, or a **custom roster** you composed) and play it in a shared game
  the host assembles from every player's draft (the build is budget-validated at
  register).
- A **console view** (rail icon → `/plugins/mythxengine/view`) — a join-and-watch
  dashboard: **Join Arena** (a pre-built world) or **Join Room** (preset or a
  custom band you compose + cost-check in-panel), then watch it play window by
  window.
- **`design-a-band`** skill — teaches the compose → validate → run → iterate loop.

## Requires
The `mythx_host` binary, built from this repo:

```bash
cargo build -p mythx_host    # → target/debug/mythx_host
```

The plugin shells out to it (`serve --draft`, recipe-as-agent in-process). Point
the `host_bin` config at the binary.

## Install (into a protoAgent fork)

**By git URL (distribution).** This plugin lives in a *subdir* of the mythxengine-sdk
Cargo workspace, and protoAgent's installer reads the manifest at the clone root
only — so it can't be installed from this repo directly. Instead it's mirrored to
its own repo (`protoLabsAI/mythxengine-protoagent-plugin`) on every `v*` tag by
[`.github/workflows/publish-plugin.yml`](../../.github/workflows/publish-plugin.yml).
Operators install from the mirror and pin a version:

```bash
python -m server plugin install https://github.com/protoLabsAI/mythxengine-protoagent-plugin --ref v0.2.0
python -m server plugin install-deps mythxengine   # installs requires_python (mythx_sdk)
```

`install` and `install-deps` and `enable` are all explicit by design (ADR 0027).
Note: `mythx_sdk` is not on PyPI — install it from this repo
(`pip install ./python/mythx_sdk`) if `install-deps` can't resolve it.

**By drop-in (local dev).** Copy — or symlink, to keep edits live — this directory
into the fork's `plugins/mythxengine/`:

```bash
ln -s /path/to/mythxengine-sdk/integrations/protoagent-plugin /path/to/protoAgent/plugins/mythxengine
```

**Then enable + configure** (either install path):

```yaml
plugins: { enabled: [mythxengine] }
mythxengine:
  host_bin: /path/to/mythxengine-sdk/target/debug/mythx_host
  default_seed: 0
```

## Layout
```
protoagent.plugin.yaml   # manifest (id, config, settings)
__init__.py              # register(registry) → the two tools + the skill
engine.py                # the catalog + draft-and-run core (langchain-free, testable)
skills/design-a-band/SKILL.md
```

Built on the mythxengine part-economy (drafted rosters), worldgen (seeded worlds),
and the creature-recipe model (composable parts).
