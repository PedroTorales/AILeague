#!/usr/bin/env python3
"""Run the real pathfinding_v2 lambda handler against every map and score what it returns.

This exercises the actual deployable artifact (lambdas/pathfinding_v2.py) through its
real entry point and payload shape, not a tidied-up copy of its logic, then scores the path
with the offline engine. If this passes, the file is ready to paste into the Code Editor.
"""

import importlib.util
import json
import sys
from pathlib import Path

from compare import BASE, CAPABILITY_LEVELS, load_map
from engine import score, simulate
from maps_meta import MAP_META
from strategies import swift

ROOT = Path(__file__).resolve().parent.parent
LAMBDA_PATH = ROOT / "lambdas" / "pathfinding_v2.py"

spec = importlib.util.spec_from_file_location("pathfinding_v2", LAMBDA_PATH)
lam = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lam)


def min_damage_to_treasure(grid, start, winnable, overrides):
    """Unavoidable damage on the cheapest route to the treasure, ignoring time and points.

    Used as the ground truth for the survival invariant: no strategy can start with this many
    lives or fewer and still reach the treasure, so dying in that case is the map's doing.
    """
    import heapq
    from engine import CHALLENGE_TILES, DEFAULT_TILE_CONFIG

    rows, cols = len(grid), len(grid[0])
    treasure = None
    for i in range(rows):
        for j in range(cols):
            if grid[i][j] == "treasure":
                treasure = (i, j)
    if treasure is None:
        return None

    def dmg(tile):
        cfg = dict(DEFAULT_TILE_CONFIG.get(tile, {"points": 0, "damage": 0}))
        if overrides and tile in overrides:
            cfg.update(overrides[tile])
        if tile == "c8":
            return cfg["damage"]
        if tile in CHALLENGE_TILES and tile not in winnable:
            return cfg["damage"]
        return 0

    pq = [(0, start[0], start[1])]
    best = {start: 0}
    while pq:
        d, r, c = heapq.heappop(pq)
        if (r, c) == treasure:
            return d
        if d > best.get((r, c), 1 << 30):
            continue
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if not (0 <= nr < rows and 0 <= nc < cols):
                continue
            tile = grid[nr][nc]
            if tile == "wall":
                continue
            if tile == "treasure" and (nr, nc) != treasure:
                continue
            nd = d + (dmg(tile) if (nr, nc) != treasure else 0)
            if nd < best.get((nr, nc), 1 << 30):
                best[(nr, nc)] = nd
                heapq.heappush(pq, (nd, nr, nc))
    return None


def call_lambda(grid, start, strategy, avoid, timer, overrides, lives=5):
    """Invoke the handler exactly the way the AgentCore Gateway does."""
    event = {
        "game_map": grid,
        "start_pos": list(start),
        "strategy": strategy,
        "avoid": sorted(avoid),
        "time_limit": timer,
        "tile_config": overrides or {},
        "lives": lives,
    }
    resp = lam.lambda_handler(event, None)
    body = json.loads(resp["body"])
    if "path" not in body:
        raise AssertionError(f"lambda returned no path: {body}")
    return body["path"]


def main():
    failures = []
    print(f"{'map':<28} {'capability':<11} {'swift':>7} {'lambda':>7} {'delta':>7}  outcome")
    print("-" * 78)

    for stem, meta in MAP_META.items():
        mp = Path(__file__).parent / "maps" / f"{stem}.json"
        if not mp.exists():
            continue
        grid = load_map(mp)
        by_level = {}

        for level, winnable in CAPABILITY_LEVELS.items():
            avoid = set(lam.CHALLENGE_TILES) - set(winnable)

            base_path = swift(grid, start=meta["start"])
            base = score(
                simulate(grid, base_path, start=meta["start"], starting_lives=meta["lives"],
                         winnable=winnable, tile_overrides=meta["overrides"], timer=meta["timer"]),
                treasure_bonus_value=meta["treasure_bonus"],
            )

            path = call_lambda(grid, meta["start"], "value", avoid, meta["timer"], meta["overrides"])
            got = score(
                simulate(grid, path, start=meta["start"], starting_lives=meta["lives"],
                         winnable=winnable, tile_overrides=meta["overrides"], timer=meta["timer"]),
                treasure_bonus_value=meta["treasure_bonus"],
            )

            delta = got.total_score - base.total_score
            flag = ""
            if got.outcome == "game_over":
                flag = "  <-- DIES"
                failures.append(f"{stem}/{level}: game over")
            elif delta < 0:
                flag = "  <-- WORSE THAN SWIFT"
                failures.append(f"{stem}/{level}: {delta} vs swift")

            by_level[level] = got.total_score
            print(f"{stem:<28} {level:<11} {base.total_score:>7} {got.total_score:>7} "
                  f"{delta:>+7}  {got.outcome}{flag}")

        # Monotonicity: the capability levels are nested (today < +c2 < +c2+c4 < everything),
        # so being able to answer MORE challenge types must never lower the score. The strategy
        # can always ignore a new capability, so any drop means the search missed a plan it had
        # already found at a lower level. This caught a real regression: on finale-3 the greedy
        # version scored 5835 at "today" but only 4235 at "+c2", because a newly attractive c2
        # tile pulled it off the line that opened a 1000-point door.
        order = list(CAPABILITY_LEVELS)
        for prev, nxt in zip(order, order[1:]):
            if by_level[nxt] < by_level[prev]:
                msg = (f"{stem}: {nxt} ({by_level[nxt]}) < {prev} ({by_level[prev]}) "
                       f"- more capability scored worse")
                failures.append(msg)
                print(f"  !! NO MONOTONICO: {msg}")
        print()

    # Survival invariant: the strategy must reach the treasure alive whenever that is possible
    # at all. "Possible" is not a guess - min_damage_to_treasure() computes the unavoidable
    # damage on the cheapest route, so a run starting with more lives than that MUST survive.
    # This caught a real bug: when no profitable detour existed the search returned nothing and
    # the handler fell back to plain BFS, which ploughs through spikes and was fatal on every
    # map at low lives. The fallback now uses the harm-avoiding router instead.
    print()
    print("supervivencia (muere solo cuando ninguna estrategia podria sobrevivir):")
    for stem, meta in MAP_META.items():
        mp = Path(__file__).parent / "maps" / f"{stem}.json"
        if not mp.exists():
            continue
        grid = load_map(mp)
        floor = min_damage_to_treasure(grid, meta["start"], BASE, meta["overrides"])
        for lives in (1, 2, 3, 5):
            path = call_lambda(grid, meta["start"], "value",
                               set(lam.CHALLENGE_TILES) - BASE, meta["timer"], meta["overrides"],
                               lives=lives)
            res = simulate(grid, path, start=meta["start"], starting_lives=lives,
                           winnable=BASE, tile_overrides=meta["overrides"], timer=meta["timer"])
            survivable = floor is not None and lives > floor
            if survivable and res.outcome != "victory":
                failures.append(f"{stem} con {lives} vidas: {res.outcome} pero era ganable "
                                f"(danio minimo {floor})")
                print(f"  !! {stem} vidas={lives}: {res.outcome}, era ganable (piso {floor})")
    print("  ok - sobrevive siempre que sea posible")

    # The shipped strategies must still work, since the sub-agent may ask for them by name.
    grid = load_map(Path(__file__).parent / "maps" / "practice-board.json")
    for name in ("swift", "get_coins"):
        p = call_lambda(grid, (0, 0), name, set(), 300, {})
        if not p:
            failures.append(f"legacy strategy {name} returned empty path")
    print("legacy strategies (swift/get_coins) still answer: ok")

    # A malformed payload must degrade to a usable path, never raise.
    resp = lam.lambda_handler({"game_map": grid, "start_pos": "garbage", "strategy": "value"}, None)
    body = json.loads(resp["body"])
    if not body.get("path"):
        failures.append("malformed start_pos produced no path")
    else:
        print("malformed start_pos degrades safely: ok")

    if failures:
        print("\nFAILURES:")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    print("\nAll maps: never dies, never worse than swift.")


if __name__ == "__main__":
    main()
