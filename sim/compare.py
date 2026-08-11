#!/usr/bin/env python3
"""Compare pathfinding strategies and agent capability levels on real competition maps.

Usage:
  .venv/bin/python sim/compare.py                                  # all maps
  .venv/bin/python sim/compare.py --map London-Summit-finale-3-map
  .venv/bin/python sim/compare.py --map London-Summit-map --events # step log of the best run
  .venv/bin/python sim/compare.py --custom-models 1                # model the fine-tune bonus
"""

import argparse
import json
from pathlib import Path

from engine import CHALLENGE_TILES, score, simulate
from maps_meta import MAP_META
from strategies import STRATEGIES

MAPS_DIR = Path(__file__).parent / "maps"

# What our agent can actually answer correctly right now.
# c2 needs the Code Interpreter lambda, c4 needs the web-scraping lambda, c6 (Boss) needs both.
BASE = {"c1", "c3", "c5", "c17", "c18", "c30", "c31", "c32", "c33", "c40", "c41", "c42", "c43"}
CAPABILITY_LEVELS = {
    "today": BASE,
    "+c2": BASE | {"c2"},
    "+c2+c4": BASE | {"c2", "c4"},
    "everything": set(CHALLENGE_TILES),
}


def load_map(path: Path):
    data = json.loads(path.read_text())
    if isinstance(data, dict):
        return data.get("grid") or data.get("game_map") or data.get("map")
    return data


def run(grid, strategy_name, winnable, meta, custom_models=0, use_timer=True):
    fn = STRATEGIES[strategy_name]
    timer = meta["timer"] if use_timer else None
    path = fn(
        grid,
        start=meta["start"],
        winnable=winnable,
        time_budget=timer,
        tile_overrides=meta["overrides"],
        treasure_bonus=meta["treasure_bonus"],
    )
    result = simulate(
        grid,
        path,
        start=meta["start"],
        starting_lives=meta["lives"],
        winnable=winnable,
        tile_overrides=meta["overrides"],
        timer=timer,
    )
    return score(
        result,
        custom_models=custom_models,
        treasure_bonus_value=meta["treasure_bonus"],
    ), path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", help="Map stem to run (default: all maps in sim/maps)")
    ap.add_argument("--events", action="store_true", help="Print the step log for the best run")
    ap.add_argument("--custom-models", type=int, default=0, help="Fine-tuned models in play")
    ap.add_argument("--no-timer", action="store_true", help="Ignore the map timer entirely")
    args = ap.parse_args()

    map_files = sorted(MAPS_DIR.glob("*.json"))
    if args.map:
        map_files = [p for p in map_files if p.stem == args.map]
        if not map_files:
            raise SystemExit(f"No map named {args.map} in {MAPS_DIR}")

    for mp in map_files:
        grid = load_map(mp)
        meta = MAP_META.get(mp.stem)
        if not grid or not meta:
            print(f"!! {mp.stem}: missing grid or metadata")
            continue

        print(f"\n=== {mp.stem}  ({len(grid)}x{len(grid[0])})  timer={meta['timer']}s ===")
        print(f"{'strategy':<11} {'capability':<11} {'score':>7} {'qa':>6} {'life':>6} {'token':>6} {'trs':>6} {'steps':>6} {'est_s':>6}  outcome")
        print("-" * 90)

        best = None
        for level, winnable in CAPABILITY_LEVELS.items():
            for sname in STRATEGIES:
                res, path = run(grid, sname, winnable, meta, args.custom_models, not args.no_timer)
                print(
                    f"{sname:<11} {level:<11} {res.total_score:>7} {res.qa_score:>6} "
                    f"{res.life_bonus:>6} {res.token_bonus:>6} {res.treasure_bonus:>6} "
                    f"{res.steps:>6} {res.est_seconds:>6.0f}  {res.outcome}"
                )
                if best is None or res.total_score > best[0].total_score:
                    best = (res, sname, level, path)
            print()

        if args.events and best:
            res, sname, level, path = best
            print(f"--- best run: {sname} @ {level} = {res.total_score} ({len(path)} moves) ---")
            for e in res.events:
                print(f"   {e}")


if __name__ == "__main__":
    main()
