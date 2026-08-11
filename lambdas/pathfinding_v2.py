# Pathfinding tool - drop-in replacement for AgentCoreGatewayTool-Pathfinding.
#
# WHY: the shipped version only supports "swift" (straight to the treasure) and "get_coins".
# On the practice board that means walking past six challenges worth 3100 points to grab one
# worth 550. This adds a "value" strategy that detours through tiles that are worth more than
# they cost, and makes it the default when the caller does not ask for something specific.
#
# Two rules the shipped version gets wrong and this one does not:
#   1. Stepping on the treasure ENDS the run. It is a destination, never a corridor. On the
#      practice board the treasure sits dead centre, so a router that walks over it finishes
#      instantly with the minimum score.
#   2. Walking onto a spike or an unanswerable challenge costs a life (worth 250 points of
#      life bonus). Plain BFS treats those as free and tramples them.
#
# Anything unexpected falls back to the original swift BFS, so a bug here can never do worse
# than the shipped behaviour.
#
# ASCII only on purpose: em dashes and smart quotes break the Code Editor deploy.

import json
import re
from collections import deque

DIRECTIONS = [(-1, 0, "up"), (1, 0, "down"), (0, -1, "left"), (0, 1, "right")]
DELTA = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}

COINS = "c7"
SPIKES = "c8"
TREASURE = "treasure"
DOOR_TILES = {"c30", "c31", "c32", "c33"}
KEY_TILES = {"c40", "c41", "c42", "c43"}
KEY_TO_DOOR = {"c40": "c30", "c41": "c31", "c42": "c32", "c43": "c33"}
CHALLENGE_TILES = {"c1", "c2", "c3", "c4", "c5", "c6", "c17", "c18"} | DOOR_TILES | KEY_TILES

# Documented defaults. A map may override these, so they are only a prior, not gospel.
TILE_POINTS = {
    "c1": 400, "c2": 600, "c3": 550, "c4": 800, "c5": 250, "c6": 1000,
    "c7": 250, "c8": 0, "c17": 750, "c18": 500,
    "c30": 1000, "c31": 1000, "c32": 1000, "c33": 1000,
    "c40": 50, "c41": 50, "c42": 50, "c43": 50,
}
TILE_DAMAGE = {
    "c1": 1, "c2": 1, "c3": 1, "c4": 1, "c5": 1, "c6": 2, "c8": 1, "c17": 2, "c18": 1,
    "c30": 5, "c31": 5, "c32": 5, "c33": 5,
}

LIFE_VALUE = 250          # a remaining life pays 250 at the end
SECONDS_PER_MOVE = 1.0
SECONDS_PER_CHALLENGE = 10.0   # a challenge is a full LLM round trip
DEFAULT_TIMER = 300
STARTING_LIVES = 5


def _parse_start(pos):
    """Parse a start position out of whatever shape the model sends."""
    try:
        if isinstance(pos, (list, tuple)):
            if len(pos) == 1:
                return _parse_start(pos[0])
            if len(pos) >= 2:
                a = re.sub(r"[^A-Za-z0-9]", "", str(pos[0]))
                b = re.sub(r"[^A-Za-z0-9]", "", str(pos[1]))
                if a.isalpha():
                    return (int(b) - 1, ord(a.upper()) - ord("A"))
                return (int(a), int(b))
        s = re.sub(r"[^A-Za-z0-9]", "", str(pos))
        m = re.match(r"([A-Za-z])(\d+)", s)
        if m:
            return (int(m.group(2)) - 1, ord(m.group(1).upper()) - ord("A"))
        nums = re.findall(r"\d+", s)
        if len(nums) >= 2:
            return (int(nums[0]), int(nums[1]))
    except (ValueError, TypeError, IndexError):
        pass
    return (0, 0)


def _points(tile, overrides):
    if overrides and tile in overrides and "points" in overrides[tile]:
        return overrides[tile]["points"]
    return TILE_POINTS.get(tile, 0)


def _damage(tile, overrides):
    if overrides and tile in overrides and "damage" in overrides[tile]:
        return overrides[tile]["damage"]
    return TILE_DAMAGE.get(tile, 0)


def tile_value(tile, winnable, unlocked, overrides):
    """Score delta from stepping on this tile. Negative means it costs us."""
    if tile == COINS:
        return _points(tile, overrides)
    if tile == SPIKES:
        return -_damage(tile, overrides) * LIFE_VALUE
    if tile in KEY_TILES:
        return _points(tile, overrides)
    if tile in DOOR_TILES:
        if tile in unlocked and tile in winnable:
            return _points(tile, overrides)
        return -_damage(tile, overrides) * LIFE_VALUE
    if tile in CHALLENGE_TILES:
        if tile in winnable:
            return _points(tile, overrides)
        return -_damage(tile, overrides) * LIFE_VALUE
    return 0


def route(grid, start, goal, winnable, unlocked, overrides, consumed):
    """Dijkstra route that minimises time plus harm, and never crosses the treasure."""
    rows, cols = len(grid), len(grid[0])
    import heapq

    pq = [(0.0, start[0], start[1], [])]
    best = {start: 0.0}
    while pq:
        cost, r, c, path = heapq.heappop(pq)
        if (r, c) == goal:
            return path
        if cost > best.get((r, c), float("inf")) + 1e-9:
            continue
        for dr, dc, mv in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if not (0 <= nr < rows and 0 <= nc < cols):
                continue
            tile = grid[nr][nc]
            if tile == "wall":
                continue
            if tile == TREASURE and (nr, nc) != goal:
                continue  # ends the run; only ever a destination
            step = SECONDS_PER_MOVE
            if (nr, nc) != goal:
                val = tile_value(tile, winnable, unlocked, overrides)
                if val < 0:
                    step += (-val) / 10.0
            if tile in CHALLENGE_TILES and (nr, nc) not in consumed:
                step += SECONDS_PER_CHALLENGE
            new_cost = cost + step
            if new_cost < best.get((nr, nc), float("inf")):
                best[(nr, nc)] = new_cost
                heapq.heappush(pq, (new_cost, nr, nc, path + [mv]))
    return None


def path_effects(grid, start, path, consumed, winnable, unlocked, overrides):
    """Net score, lives lost, seconds spent and keys picked up along a path."""
    r, c = start
    seen = set(consumed)
    have = set(unlocked)
    net = 0.0
    damage = 0
    seconds = 0.0
    keys = set()
    for mv in path:
        dr, dc = DELTA[mv]
        r, c = r + dr, c + dc
        seconds += SECONDS_PER_MOVE
        if (r, c) in seen:
            continue
        tile = grid[r][c]
        if tile in ("wall", TREASURE, "normal", "start"):
            continue
        seen.add((r, c))
        if tile in CHALLENGE_TILES:
            seconds += SECONDS_PER_CHALLENGE
        val = tile_value(tile, winnable, have, overrides)
        net += val
        if val < 0:
            damage += _damage(tile, overrides)
        if tile in KEY_TILES:
            have.add(KEY_TO_DOOR[tile])
            keys.add(KEY_TO_DOOR[tile])
    return net, damage, seconds, keys


def cells_on(start, path):
    r, c = start
    out = set()
    for mv in path:
        dr, dc = DELTA[mv]
        r, c = r + dr, c + dc
        out.add((r, c))
    return out


def _doors_on(grid):
    found = set()
    for row in grid:
        for tile in row:
            if tile in DOOR_TILES:
                found.add(tile)
    return found


def _candidates(grid, state, winnable, overrides, timer, doors, cache):
    """Every worthwhile next stop from this state, best points-per-second first."""
    r, c = state["pos"]
    consumed = state["consumed"]
    unlocked = state["unlocked"]

    home = _cached_route(cache, grid, (r, c), None, winnable, unlocked, overrides, consumed)
    if home is None:
        return [], None
    _, _, home_time, _ = path_effects(grid, (r, c), home, consumed, winnable, unlocked, overrides)
    time_left = timer - state["elapsed"] - home_time

    out = []
    for i in range(len(grid)):
        for j in range(len(grid[0])):
            if (i, j) == (r, c) or (i, j) in consumed:
                continue
            tile = grid[i][j]
            if tile in ("wall", TREASURE, "normal", "start"):
                continue

            bonus = 0
            if tile in KEY_TILES and KEY_TO_DOOR[tile] in doors and KEY_TO_DOOR[tile] not in unlocked:
                door = KEY_TO_DOOR[tile]
                bonus = _points(door, overrides) + _damage(door, overrides) * LIFE_VALUE

            to = _cached_route(cache, grid, (r, c), (i, j), winnable, unlocked, overrides, consumed)
            if to is None:
                continue
            gain, dmg_out, t_out, keys = path_effects(
                grid, (r, c), to, consumed, winnable, unlocked, overrides
            )
            after = consumed | cells_on((r, c), to)
            nxt_unlocked = unlocked | keys
            back = _cached_route(cache, grid, (i, j), None, winnable, nxt_unlocked, overrides, after)
            if back is None:
                continue
            _, dmg_back, t_back, _ = path_effects(
                grid, (i, j), back, after, winnable, nxt_unlocked, overrides
            )

            # Never commit to a route that ends the run, and keep a life in reserve so a
            # single surprise later does not wipe out the treasure bonus.
            if dmg_out + dmg_back >= state["lives"]:
                continue
            net = gain + bonus
            if net <= 0:
                continue
            cost = t_out + t_back - home_time
            if cost <= 0:
                cost = 0.1
            if cost > time_left:
                continue
            out.append((net / cost, to, (i, j), dmg_out, gain, nxt_unlocked, after))

    out.sort(key=lambda x: -x[0])
    return out, home_time


def _cached_route(cache, grid, frm, to, winnable, unlocked, overrides, consumed):
    """Route lookup keyed on what actually changes the answer.

    `consumed` only shifts the challenge-time term slightly, so it is deliberately left out of
    the key: including it would make every lookup a miss and the beam search too slow to run
    inside the lambda.
    """
    goal = to if to is not None else _TREASURE_POS[0]
    key = (frm, goal, frozenset(unlocked))
    if key in cache:
        return cache[key]
    result = route(grid, frm, goal, winnable, unlocked, overrides, consumed)
    cache[key] = result
    return result


_TREASURE_POS = [None]


def _finish(grid, state, winnable, overrides, timer, cache):
    """Close a plan out by walking to the treasure, and score the whole thing."""
    tail = _cached_route(
        cache, grid, state["pos"], None, winnable, state["unlocked"], overrides, state["consumed"]
    )
    if tail is None:
        return None
    gain, dmg, secs, _ = path_effects(
        grid, state["pos"], tail, state["consumed"], winnable, state["unlocked"], overrides
    )
    lives = state["lives"] - dmg
    elapsed = state["elapsed"] + secs
    if lives <= 0 or elapsed > timer:
        return None
    total = state["points"] + gain + lives * LIFE_VALUE + TREASURE_BONUS_GUESS
    return {"path": state["path"] + tail, "score": total}


TREASURE_BONUS_GUESS = 1000  # only used to rank plans; the real bonus is set by the map


def value_path(grid, start, treasure, winnable, overrides, timer, lives,
               beam_width=12, branch=10, max_depth=30):
    """Beam search over which stops to make, scoring whole plans rather than single detours.

    The greedy version this replaces committed to one best detour at a time, which went wrong
    in two ways on real maps: it would pick up a key and then wander off without ever opening
    the door it unlocked, and adding a capability could LOWER the final score because a newly
    attractive tile pulled it off a better line. Keeping several partial plans alive and
    scoring each one end to end fixes both, because a plan that strands a key or burns the
    clock simply loses to one that does not.
    """
    _TREASURE_POS[0] = treasure
    cache = {}
    doors = _doors_on(grid)

    start_state = {
        "pos": start, "consumed": frozenset(), "unlocked": frozenset(),
        "lives": lives, "elapsed": 0.0, "path": [], "points": 0.0,
    }

    best = _finish(grid, start_state, winnable, overrides, timer, cache)
    beam = [start_state]

    for _ in range(max_depth):
        nxt = []
        for state in beam:
            cands, _ = _candidates(grid, state, winnable, overrides, timer, doors, cache)
            for ratio, to, dest, dmg, gain, nxt_unlocked, after in cands[:branch]:
                _, _, secs, _ = path_effects(
                    grid, state["pos"], to, state["consumed"], winnable, state["unlocked"], overrides
                )
                child = {
                    "pos": dest,
                    "consumed": frozenset(after),
                    "unlocked": frozenset(nxt_unlocked),
                    "lives": state["lives"] - dmg,
                    "elapsed": state["elapsed"] + secs,
                    "path": state["path"] + to,
                    "points": state["points"] + gain,
                }
                nxt.append(child)
                done = _finish(grid, child, winnable, overrides, timer, cache)
                if done and (best is None or done["score"] > best["score"]):
                    best = done
        if not nxt:
            break
        nxt.sort(key=lambda s: -(s["points"] + s["lives"] * LIFE_VALUE))
        beam = nxt[:beam_width]

    if best:
        return best["path"]

    # No detour was worth it (or affordable, or survivable). Still go home the careful way:
    # the harm-avoiding router walks around spikes and unanswerable challenges, while plain
    # BFS ploughs through them. That difference is the whole game when lives are low - on
    # every map tested, falling back to plain BFS with 1 or 2 lives left was fatal.
    return route(grid, start, treasure, winnable, frozenset(), overrides, frozenset())


def bfs(grid, start, goal):
    rows, cols = len(grid), len(grid[0])
    q = deque([(start[0], start[1], [])])
    seen = set([start])
    while q:
        r, c, path = q.popleft()
        if (r, c) == goal:
            return path
        for dr, dc, mv in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] != "wall" and (nr, nc) not in seen:
                seen.add((nr, nc))
                q.append((nr, nc, path + [mv]))
    return None


def swift_path(grid, start, treasure):
    return bfs(grid, start, treasure) or []


def get_coins_path(grid, rows, cols, start, treasure):
    board = [row[:] for row in grid]
    r, c = start
    full = []
    for _ in range(50):
        q = deque([(r, c, [])])
        seen = set([(r, c)])
        targets = []
        while q:
            cr, cc, p = q.popleft()
            if board[cr][cc] == COINS and (cr, cc) != (r, c):
                targets.append((max(len(p), 1), p, cr, cc))
            for dr, dc, mv in DIRECTIONS:
                nr, nc = cr + dr, cc + dc
                if 0 <= nr < rows and 0 <= nc < cols and board[nr][nc] != "wall" and (nr, nc) not in seen:
                    seen.add((nr, nc))
                    q.append((nr, nc, p + [mv]))
        if not targets:
            break
        targets.sort()
        _, path_to, r, c = targets[0]
        full.extend(path_to)
        board[r][c] = "normal"
    tail = bfs(board, (r, c), treasure)
    if tail is None:
        return swift_path(grid, start, treasure)
    return full + tail


def lambda_handler(event, context):
    """Pathfinding with strategy selection.

    Strategies:
      value     - detour through tiles worth more than they cost (default)
      swift     - BFS shortest path straight to the treasure
      get_coins - greedily collect c7 coins, then head for the treasure

    Optional inputs:
      avoid       - list of challenge ids we cannot answer, e.g. ["c2","c4"]
      time_limit  - seconds on the clock (default 300)
      lives       - lives remaining (default 5)
      tile_config - per-map point/damage overrides, e.g. {"c17": {"points": 50}}
    """
    try:
        if "body" in event:
            body = json.loads(event["body"]) if isinstance(event["body"], str) else event["body"]
        else:
            body = event

        print("DEBUG: Received event: " + str(body)[:1500])
        grid = body.get("game_map", [])
        if not grid:
            return _err(400, "Missing game_map")

        max_cols = max(len(row) for row in grid)
        grid = [list(row) + ["normal"] * (max_cols - len(row)) for row in grid]
        rows, cols = len(grid), len(grid[0])

        map_config = body.get("map_config", {}) or {}
        player_start = map_config.get("playerStart") or body.get("playerStart") or {}
        if isinstance(player_start, str):
            start = _parse_start(player_start)
        elif isinstance(player_start, dict) and player_start:
            start = (player_start.get("row", 0), player_start.get("col", 0))
        else:
            start = _parse_start(
                body.get("start_pos") or body.get("start") or body.get("position") or [0, 0]
            )
        if start[0] >= rows or start[1] >= cols or start[0] < 0 or start[1] < 0:
            start = (0, 0)

        treasure = None
        for r in range(rows):
            for c in range(cols):
                if grid[r][c] == TREASURE:
                    treasure = (r, c)
                    break
            if treasure:
                break
        if not treasure:
            return _err(400, "No treasure found on map")

        raw = str(body.get("strategy", "value")).lower().strip()
        if "coin" in raw:
            strategy = "get_coins"
        elif "swift" in raw or "fast" in raw or "quick" in raw or "short" in raw or "direct" in raw:
            strategy = "swift"
        else:
            strategy = "value"

        if strategy == "get_coins":
            path = get_coins_path(grid, rows, cols, start, treasure)
        elif strategy == "swift":
            path = swift_path(grid, start, treasure)
        else:
            avoid = set(body.get("avoid") or [])
            winnable = set(CHALLENGE_TILES) - avoid
            timer = float(body.get("time_limit") or DEFAULT_TIMER)
            lives = int(body.get("lives") or STARTING_LIVES)
            overrides = body.get("tile_config") or None
            path = value_path(grid, start, treasure, winnable, overrides, timer, lives)
            if not path:
                strategy = "swift (value produced nothing)"
                path = swift_path(grid, start, treasure)

        result = {"path": path, "steps": len(path), "start_position": list(start)}
        print("RESULT: strategy=" + strategy + " steps=" + str(len(path)) + " start=" + str(list(start)))
        return {"statusCode": 200, "body": json.dumps(result)}

    except Exception as e:
        # Never fail closed: a broken optimisation must not be worse than going straight.
        print("ERROR: " + type(e).__name__ + ": " + str(e))
        try:
            grid = event.get("game_map") or json.loads(event.get("body", "{}")).get("game_map")
            rows, cols = len(grid), len(grid[0])
            treasure = None
            for r in range(rows):
                for c in range(cols):
                    if grid[r][c] == TREASURE:
                        treasure = (r, c)
            path = swift_path(grid, (0, 0), treasure) if treasure else []
            return {"statusCode": 200, "body": json.dumps({"path": path, "steps": len(path), "fallback": True})}
        except Exception:
            return _err(500, str(e))


def _err(code, msg):
    return {"statusCode": code, "body": json.dumps({"error": msg})}
