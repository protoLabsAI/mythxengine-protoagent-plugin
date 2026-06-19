---
name: design-a-band
description: >-
  Use when asked to design, draft, compose, build, or optimize a band of
  creatures for mythxengine — "make a band that survives", "design a creature
  team", "what composition wins", "spend my budget on parts". Covers the
  part-economy (body + behavior parts on a fixed budget) and the design loop:
  read the catalog, draft within budget, run, read the outcome, iterate.
---

# Designing a mythxengine band

You compose a **band of creatures from parts** on a fixed point budget, then test
it in a generated survival world. The composition that survives is a fact about
the *worlds*, not one map — so iterate against the outcome, don't guess.

## The loop

1. **Read the design space.** Call `mythx_part_catalog`. It returns the budget,
   the body stats (hp / attack / reach / speed / haul) and their per-point costs,
   the chassis (with the fighting-chassis surcharge), the behavior parts and
   their costs, and the roster JSON schema. The baseline body is free — you only
   pay for points above it.

2. **Compose a band within budget.** A band is a roster of creatures, each a
   **body** (what it can physically do) plus a **behavior recipe** (a chassis +
   parts + traits — what its brain does). Specialize and combine:
   - a **hauler**: high `haul` + `Forages` + `{"Works":"Gatherer"}` — banks food.
   - a **scout**: high `speed` + `Forages` + `Wayfarer` — finds food fast.
   - a **fighter**: high `attack` on a `Skirmisher` chassis + `GearSeeker`.
   - a **builder**: `{"Works":"Builder"}` (raises a hearth from timber).
   Scarcity forces tradeoffs — you can't max everything. Sum the part costs and
   stay at or under the budget.
   - **Types (rock-paper-scissors):** give a creature a `damage_kind`
     (`pierce`/`slash`/`blunt`) and/or `armor_kind` (`plate`/`chain`/`leather`)
     for 2 pts each — see `type_matrix` in the catalog. A type is strong vs one
     armor (150%), weak vs another (50%), neutral vs untyped. It's a *gamble* on
     what the enemy fields: pierce shreds chain but bounces off plate. In a
     versus room, reading/countering the opponent's type beats raw stats.

3. **Cost-check it (cheap).** Call `mythx_draft_cost` with the roster JSON — it
   returns `ok`, the total `cost`, the `budget`, and points `remaining`
   **instantly** (no game runs). This is the tight inner loop: adjust parts until
   the build is legal and spends the budget the way you want, *before* paying for
   a run.

4. **Run it.** Call `mythx_draft_and_run` with the roster JSON (optionally a
   `seed`). The host re-validates, then the band plays itself and reports
   `survivors` (of the band), `foraged` (food eaten), and `windows` (turns
   weathered).

5. **Iterate.** Read the outcome and adjust. Fewer survivors? More food-finding
   (speed, more foragers) or toughness (hp). Run a few **seeds** — a band that
   wins one map may not win the distribution; prefer compositions that survive
   across seeds.

6. **Take it to a room (optional).** Call `mythx_join_room` with your composed
   `roster_json` to field the band against other operators in a shared world —
   the design loop's payoff. Watch it play in the console view.

## Notes
- Parts that take a kind are tagged objects: `{"Works":"Gatherer"}`,
  `{"Socializes":"Caretaker"}`. Plain parts are strings: `"Forages"`, `"Raids"`.
- A fighting chassis only pays off where there's something to fight; in a solo
  survival world, foraging and toughness win. Match the band to the world.
- The host binary must be built (`cargo build -p mythx_host`); the plugin's
  `host_bin` config points at it.
