# MythxEngine — a protoAgent plugin

> **You cannot use this plugin outside protoLabs yet.** It needs the mythxengine
> engine and Python SDK, which are in a private repo. It will not work until the
> engine is published. The public `protoLabsAI/mythxengine` repo is a separate web
> game and does not provide them.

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
Two things from the private engine repo (`protoLabsAI/mythxengine-sdk`):

- **`mythx_sdk`**, the Python client. The plugin imports it when it loads, so
  without it no tool loads, including the design tools.
- **`mythx_host`**, the engine binary. Build it and point `host_bin` at it:

```bash
git clone https://github.com/protoLabsAI/mythxengine-sdk   # private repo
cd mythxengine-sdk && cargo build -p mythx_host    # → target/debug/mythx_host
```

`mythx_draft_and_run` runs `mythx_host serve ... --draft` with the band as an
in-process agent. `mythx_draft_cost` runs `mythx_host draft check`.
`mythx_join_game` and `mythx_join_room` connect to a running `mythx_host serve`
over the network.

## Install (into a protoAgent checkout)

The plugin's source lives in the engine repo (`protoLabsAI/mythxengine-sdk`,
under `integrations/protoagent-plugin/`) and is published to its own repo,
**`protoLabsAI/mythxengine-protoagent-plugin`**, for git-URL install (protoAgent's
installer reads the manifest at the clone root).

**By git URL (distribution).** Install a pinned version, from your protoAgent
checkout or in the console under Settings → Plugins:

```bash
python -m server plugin install https://github.com/protoLabsAI/mythxengine-protoagent-plugin --ref v0.1.0
```

`plugin install-deps` does not install `mythx_sdk` for this plugin. Install it
into the Python environment that runs protoAgent (needs access to the private
repo):

```bash
uv pip install "git+https://github.com/protoLabsAI/mythxengine-sdk.git#subdirectory=python/mythx_sdk"
```

**By drop-in (local dev).** Copy — or symlink, to keep edits live — this directory
into the checkout's `plugins/mythxengine/`:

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

Then ask the agent: *"Design a band of creatures for mythxengine and test it."*

## Layout
```
protoagent.plugin.yaml   # manifest (id, config, settings, the console view)
__init__.py              # register(registry) → 5 tools + the view router + the skill
engine.py                # catalog + draft-and-run core (langchain-free, testable)
live.py                  # the join/play session (mythx_join_game / mythx_join_room)
skills/design-a-band/SKILL.md
```

Built on the mythxengine part-economy (drafted rosters), worldgen (seeded worlds),
and the creature-recipe model (composable parts).
