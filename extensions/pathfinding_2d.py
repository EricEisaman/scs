"""SCS extension: pathfinding_2d.

Graph based pathfinding for all 2D SCS apps.

One algorithm, A*, over one graph model. The graph can be a square
grid, a hex grid, or a custom graph supplied with callables. No
timeouts, no fakes, no fallbacks. A blocked tile is blocked. A missing
path returns found False. An error names the source and the stage.

Square grids:
  Grid type square, nodes are (col, row) pairs, col in [0, cols),
  row in [0, rows). allow_diagonal False gives 4 neighbors.
  allow_diagonal True gives 8 neighbors. Diagonal moves do not cut
  corners through blocked orthogonal tiles unless allow_corner_cut
  is True. Diagonal step cost is destination cost times
  diagonal_cost, default sqrt(2).

Hex grids:
  Grid type hex, nodes are (col, row) in the chosen coord system
  or (q, r) in axial. hex_layout pointy or flat controls pixel
  conversion only. hex_coord axial, offset_odd_r, offset_even_r,
  offset_odd_q, offset_even_q controls node coords. Neighbors are
  always the 6 axial neighbors, converted through cube coords, so
  offset tables cannot drift. Hex step cost is destination cost.

Costs:
  Every tile has a cost. Default is default_cost. costs maps a tile
  to its cost. cost_fn, when given, wins for that tile. Blocked
  tiles are never entered. cost_by_ground in from_spritescene maps
  a spritescene ground kind to a cost.

Custom graphs:
  Pass neighbors_fn, blocked_fn, cost_fn, or nodes to describe any
  graph. neighbors_fn may return a list of neighbor nodes, or a
  list of (neighbor, step_cost) pairs. When neighbors_fn is given,
  cols and rows may be omitted if nodes is given.

Spritescene adapter:
  from_spritescene(scene) builds a square Grid from scene.cols,
  scene.rows, scene.obstacles, scene.ground, and scene.tile_size.
  Water, buildings, trees, walls, fences, hedges, bushes, and
  plants are blocked because they are in scene.obstacles. Roads,
  paths, quicksand, campfires, and doors stay walkable. Quicksand
  costs more by default.
"""
import heapq
import math

class PathfindingError(Exception):
    def __init__(self, message, code="bad_metadata"):
        Exception.__init__(self, message)
        self.message = message
        self.code = code

def _require_int(value, name):
    if type(value) is bool or type(value) is not int:
        raise PathfindingError(
            "%s must be an int, got %r." % (name, value),
            code="bad_metadata",
        )
    return value

def _require_positive_int(value, name):
    value = _require_int(value, name)
    if value <= 0:
        raise PathfindingError(
            "%s must be positive, got %d." % (name, value),
            code="bad_metadata",
        )
    return value

def _require_number(value, name):
    if type(value) is bool or type(value) not in (int, float):
        raise PathfindingError(
            "%s must be a number, got %r." % (name, value),
            code="bad_metadata",
        )
    return value

def _require_positive_number(value, name):
    value = _require_number(value, name)
    if value <= 0:
        raise PathfindingError(
            "%s must be positive, got %r." % (name, value),
            code="bad_metadata",
        )
    return value

def _require_bool(value, name):
    if type(value) is not bool:
        raise PathfindingError(
            "%s must be a bool, got %r." % (name, value),
            code="bad_metadata",
        )
    return value

def _require_str(value, name):
    if type(value) is not str:
        raise PathfindingError(
            "%s must be a str, got %r." % (name, value),
            code="bad_metadata",
        )
    return value

def _require_dict(value, name):
    if type(value) is not dict:
        raise PathfindingError(
            "%s must be a dict, got %r." % (name, value),
            code="bad_metadata",
        )
    return value

def _require_list(value, name):
    if type(value) not in (list, tuple):
        raise PathfindingError(
            "%s must be a list, got %r." % (name, value),
            code="bad_metadata",
        )
    return value

def _validate_no_unknown(value, allowed, name):
    _require_dict(value, name)
    for key in value:
        if key not in allowed:
            raise PathfindingError(
                "Unknown key %r in %s. Allowed keys are %s."
                % (key, name, sorted(allowed)),
                code="bad_metadata",
            )
    return value

def _as_node(value, name="node"):
    if type(value) not in (list, tuple) or len(value) != 2:
        raise PathfindingError(
            "%s must be a (col, row) pair, got %r." % (name, value),
            code="bad_tile",
        )
    x = _require_int(value[0], name + "[0]")
    y = _require_int(value[1], name + "[1]")
    return (x, y)

def _node_key(node):
    return "%d,%d" % (node[0], node[1])

def _parse_node_key(key):
    parts = str(key).split(",")
    if len(parts) != 2:
        raise PathfindingError(
            "Cost key %r must look like 'x,y'." % (key,),
            code="bad_metadata",
        )
    try:
        x = int(parts[0])
        y = int(parts[1])
    except Exception:
        raise PathfindingError(
            "Cost key %r must look like 'x,y'." % (key,),
            code="bad_metadata",
        )
    return (x, y)

AXIAL_DIRECTIONS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]
SQUARE_4 = [(1, 0), (-1, 0), (0, 1), (0, -1)]
SQUARE_8 = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
DEFAULT_COST_BY_GROUND = {
    "road": 0.7,
    "path": 0.8,
    "grass": 1.0,
    "grass_dark": 1.0,
    "floor_wood": 1.0,
    "floor_stone": 1.0,
    "quicksand": 4.0,
    "water": 10.0,
}

def axial_to_cube(q, r):
    q = _require_int(q, "q")
    r = _require_int(r, "r")
    x = q
    z = r
    y = -x - z
    return (x, y, z)

def cube_to_axial(x, y, z):
    x = _require_int(x, "x")
    y = _require_int(y, "y")
    z = _require_int(z, "z")
    if x + y + z != 0:
        raise PathfindingError(
            "Cube coords (%d, %d, %d) must sum to 0." % (x, y, z),
            code="bad_tile",
        )
    return (x, z)

def cube_distance(a, b):
    ax, ay, az = a
    bx, by, bz = b
    return (abs(ax - bx) + abs(ay - by) + abs(az - bz)) // 2

def offset_to_axial(col, row, hex_coord):
    col = _require_int(col, "col")
    row = _require_int(row, "row")
    if hex_coord == "axial":
        return (col, row)
    if hex_coord == "offset_odd_r":
        q = col - (row - (row & 1)) // 2
        return (q, row)
    if hex_coord == "offset_even_r":
        q = col - (row + (row & 1)) // 2
        return (q, row)
    if hex_coord == "offset_odd_q":
        r = row - (col - (col & 1)) // 2
        return (col, r)
    if hex_coord == "offset_even_q":
        r = row - (col + (col & 1)) // 2
        return (col, r)
    raise PathfindingError(
        "Unknown hex_coord %r." % (hex_coord,),
        code="bad_metadata",
    )

def axial_to_offset(q, r, hex_coord):
    q = _require_int(q, "q")
    r = _require_int(r, "r")
    if hex_coord == "axial":
        return (q, r)
    if hex_coord == "offset_odd_r":
        col = q + (r - (r & 1)) // 2
        return (col, r)
    if hex_coord == "offset_even_r":
        col = q + (r + (r & 1)) // 2
        return (col, r)
    if hex_coord == "offset_odd_q":
        row = r + (q - (q & 1)) // 2
        return (q, row)
    if hex_coord == "offset_even_q":
        row = r + (q + (q & 1)) // 2
        return (q, row)
    raise PathfindingError(
        "Unknown hex_coord %r." % (hex_coord,),
        code="bad_metadata",
    )

def hex_distance(a, b, hex_coord="axial"):
    a = _as_node(a, "a")
    b = _as_node(b, "b")
    aq, ar = offset_to_axial(a[0], a[1], hex_coord)
    bq, br = offset_to_axial(b[0], b[1], hex_coord)
    ac = axial_to_cube(aq, ar)
    bc = axial_to_cube(bq, br)
    return cube_distance(ac, bc)

def cube_round(x, y, z):
    rx = int(round(x))
    ry = int(round(y))
    rz = int(round(z))
    dx = abs(rx - x)
    dy = abs(ry - y)
    dz = abs(rz - z)
    if dx > dy and dx > dz:
        rx = -ry - rz
    elif dy > dz:
        ry = -rx - rz
    else:
        rz = -rx - ry
    return (rx, ry, rz)

def hex_line(a, b, hex_coord="axial"):
    a = _as_node(a, "a")
    b = _as_node(b, "b")
    aq, ar = offset_to_axial(a[0], a[1], hex_coord)
    bq, br = offset_to_axial(b[0], b[1], hex_coord)
    ac = axial_to_cube(aq, ar)
    bc = axial_to_cube(bq, br)
    n = cube_distance(ac, bc)
    if n == 0:
        return [a]
    out = []
    for i in range(n + 1):
        t = float(i) / float(n)
        x = ac[0] + (bc[0] - ac[0]) * t
        y = ac[1] + (bc[1] - ac[1]) * t
        z = ac[2] + (bc[2] - ac[2]) * t
        cx, cy, cz = cube_round(x, y, z)
        q, r = cube_to_axial(cx, cy, cz)
        out.append(axial_to_offset(q, r, hex_coord))
    return out

def hex_to_pixel(q, r, hex_size=32, hex_layout="pointy", origin_x=0, origin_y=0):
    q = _require_int(q, "q")
    r = _require_int(r, "r")
    size = _require_positive_number(hex_size, "hex_size")
    if hex_layout not in ("pointy", "flat"):
        raise PathfindingError(
            "hex_layout must be pointy or flat, got %r." % (hex_layout,),
            code="bad_metadata",
        )
    if hex_layout == "pointy":
        x = size * math.sqrt(3.0) * (q + r / 2.0) + origin_x
        y = size * 1.5 * r + origin_y
    else:
        x = size * 1.5 * q + origin_x
        y = size * math.sqrt(3.0) * (r + q / 2.0) + origin_y
    return (x, y)

def pixel_to_hex(x, y, hex_size=32, hex_layout="pointy", origin_x=0, origin_y=0):
    x = _require_number(x, "x")
    y = _require_number(y, "y")
    size = _require_positive_number(hex_size, "hex_size")
    if hex_layout not in ("pointy", "flat"):
        raise PathfindingError(
            "hex_layout must be pointy or flat, got %r." % (hex_layout,),
            code="bad_metadata",
        )
    px = (x - origin_x) / size
    py = (y - origin_y) / size
    if hex_layout == "pointy":
        q = (math.sqrt(3.0) / 3.0 * px - 1.0 / 3.0 * py)
        r = (2.0 / 3.0 * py)
    else:
        q = (2.0 / 3.0 * px)
        r = (-1.0 / 3.0 * px + math.sqrt(3.0) / 3.0 * py)
    cx, cy, cz = cube_round(q, -q - r, r)
    aq, ar = cube_to_axial(cx, cy, cz)
    return (aq, ar)

class PathResult(object):
    def __init__(self, path, cost, found, visited, start, goal):
        self.path = list(path)
        self.cost = cost
        self.found = found
        self.visited = visited
        self.start = start
        self.goal = goal

    def to_dict(self):
        return {
            "path": [list(p) for p in self.path],
            "cost": self.cost,
            "found": self.found,
            "visited": self.visited,
            "start": list(self.start),
            "goal": list(self.goal),
        }

class Grid(object):
    def __init__(self, grid_type="square", cols=None, rows=None, blocked=None,
                 costs=None, default_cost=1.0, allow_diagonal=False,
                 diagonal_cost=None, allow_corner_cut=False,
                 hex_layout="pointy", hex_coord="axial", hex_size=32,
                 hex_origin=(0, 0), tile_size=70, origin_x=0, origin_y=0,
                 wrap_x=False, wrap_y=False, cost_fn=None, blocked_fn=None,
                 neighbors_fn=None, nodes=None, min_cost=None):
        grid_type = _require_str(grid_type, "grid_type")
        if grid_type not in ("square", "hex"):
            raise PathfindingError(
                "grid_type must be square or hex, got %r." % (grid_type,),
                code="bad_metadata",
            )
        self.grid_type = grid_type
        if nodes is not None:
            raw_nodes = _require_list(nodes, "nodes")
            parsed = set()
            for n in raw_nodes:
                parsed.add(_as_node(n, "nodes entry"))
            if len(parsed) == 0:
                raise PathfindingError(
                    "nodes must not be empty.",
                    code="bad_metadata",
                )
            self.nodes = parsed
        else:
            self.nodes = None
        if cols is None and self.nodes is None:
            raise PathfindingError(
                "cols is required unless nodes is given.",
                code="bad_metadata",
            )
        if rows is None and self.nodes is None:
            raise PathfindingError(
                "rows is required unless nodes is given.",
                code="bad_metadata",
            )
        if cols is not None:
            cols = _require_positive_int(cols, "cols")
        if rows is not None:
            rows = _require_positive_int(rows, "rows")
        self.cols = cols
        self.rows = rows
        self.default_cost = _require_positive_number(default_cost, "default_cost")
        self.allow_diagonal = _require_bool(allow_diagonal, "allow_diagonal")
        if diagonal_cost is None:
            if self.allow_diagonal:
                diagonal_cost = math.sqrt(2.0)
            else:
                diagonal_cost = 1.0
        self.diagonal_cost = _require_positive_number(diagonal_cost, "diagonal_cost")
        self.allow_corner_cut = _require_bool(allow_corner_cut, "allow_corner_cut")
        if hex_layout not in ("pointy", "flat"):
            raise PathfindingError(
                "hex_layout must be pointy or flat, got %r." % (hex_layout,),
                code="bad_metadata",
            )
        self.hex_layout = hex_layout
        if hex_coord not in ("axial", "offset_odd_r", "offset_even_r", "offset_odd_q", "offset_even_q"):
            raise PathfindingError(
                "hex_coord must be axial, offset_odd_r, offset_even_r, offset_odd_q, or offset_even_q, got %r." % (hex_coord,),
                code="bad_metadata",
            )
        self.hex_coord = hex_coord
        self.hex_size = _require_positive_number(hex_size, "hex_size")
        if type(hex_origin) not in (list, tuple) or len(hex_origin) != 2:
            raise PathfindingError(
                "hex_origin must be a (x, y) pair.",
                code="bad_metadata",
            )
        self.hex_origin = (_require_number(hex_origin[0], "hex_origin[0]"), _require_number(hex_origin[1], "hex_origin[1]"))
        self.tile_size = _require_positive_int(tile_size, "tile_size")
        self.origin_x = _require_number(origin_x, "origin_x")
        self.origin_y = _require_number(origin_y, "origin_y")
        self.wrap_x = _require_bool(wrap_x, "wrap_x")
        self.wrap_y = _require_bool(wrap_y, "wrap_y")
        if cost_fn is not None and not callable(cost_fn):
            raise PathfindingError("cost_fn must be callable.", code="bad_metadata")
        if blocked_fn is not None and not callable(blocked_fn):
            raise PathfindingError("blocked_fn must be callable.", code="bad_metadata")
        if neighbors_fn is not None and not callable(neighbors_fn):
            raise PathfindingError("neighbors_fn must be callable.", code="bad_metadata")
        self.cost_fn = cost_fn
        self.blocked_fn = blocked_fn
        self.neighbors_fn = neighbors_fn
        self.blocked = set()
        if blocked is not None:
            for b in _require_list(blocked, "blocked"):
                node = _as_node(b, "blocked entry")
                if self.nodes is None and not self._in_raw_bounds(node):
                    raise PathfindingError(
                        "Blocked tile %r is outside %dx%d grid." % (node, self.cols, self.rows),
                        code="bad_tile",
                    )
                if self.nodes is not None and node not in self.nodes:
                    raise PathfindingError(
                        "Blocked tile %r is not in nodes." % (node,),
                        code="bad_tile",
                    )
                self.blocked.add(node)
        self.costs = {}
        if costs is not None:
            _require_dict(costs, "costs")
            for key, value in costs.items():
                if type(key) is str:
                    node = _parse_node_key(key)
                else:
                    node = _as_node(key, "costs key")
                cost = _require_positive_number(value, "costs[%r]" % (key,))
                if self.nodes is None and not self._in_raw_bounds(node):
                    raise PathfindingError(
                        "Cost tile %r is outside %dx%d grid." % (node, self.cols, self.rows),
                        code="bad_tile",
                    )
                self.costs[node] = cost
        if min_cost is None:
            best = self.default_cost
            for v in self.costs.values():
                if v < best:
                    best = v
            self.min_cost = best
        else:
            self.min_cost = _require_positive_number(min_cost, "min_cost")

    def _in_raw_bounds(self, node):
        if self.cols is None or self.rows is None:
            return True
        return 0 <= node[0] < self.cols and 0 <= node[1] < self.rows

    def _normalize(self, node):
        x, y = node
        if self.nodes is not None:
            return (x, y)
        if self.wrap_x and self.cols is not None:
            x = x % self.cols
        if self.wrap_y and self.rows is not None:
            y = y % self.rows
        return (x, y)

    def in_bounds(self, node):
        node = _as_node(node, "node")
        if self.nodes is not None:
            return node in self.nodes
        if self.wrap_x or self.wrap_y:
            return True
        return self._in_raw_bounds(node)

    def is_blocked(self, node):
        node = _as_node(node, "node")
        norm = self._normalize(node)
        if self.blocked_fn is not None:
            result = self.blocked_fn(norm)
            if type(result) is not bool:
                raise PathfindingError(
                    "blocked_fn must return a bool, got %r." % (result,),
                    code="bad_metadata",
                )
            return result
        if not self.in_bounds(norm):
            return True
        return norm in self.blocked

    def cost_at(self, node):
        node = _as_node(node, "node")
        norm = self._normalize(node)
        if self.cost_fn is not None:
            result = self.cost_fn(norm)
            return _require_positive_number(result, "cost_fn result")
        if norm in self.costs:
            return self.costs[norm]
        return self.default_cost

    def all_nodes(self):
        if self.nodes is not None:
            return sorted(list(self.nodes))
        out = []
        for y in range(self.rows):
            for x in range(self.cols):
                out.append((x, y))
        return out

    def _square_neighbors(self, node):
        out = []
        x, y = node
        deltas = SQUARE_8 if self.allow_diagonal else SQUARE_4
        for dx, dy in deltas:
            nx = x + dx
            ny = y + dy
            cand = self._normalize((nx, ny))
            if not self.in_bounds(cand):
                continue
            if self.is_blocked(cand):
                continue
            is_diag = dx != 0 and dy != 0
            if is_diag and not self.allow_corner_cut:
                side_a = self._normalize((x + dx, y))
                side_b = self._normalize((x, y + dy))
                if self.is_blocked(side_a) or self.is_blocked(side_b):
                    continue
            dest_cost = self.cost_at(cand)
            if is_diag:
                step = dest_cost * self.diagonal_cost
            else:
                step = dest_cost
            out.append((cand, step))
        return out

    def _hex_neighbors(self, node):
        out = []
        q, r = offset_to_axial(node[0], node[1], self.hex_coord)
        for dq, dr in AXIAL_DIRECTIONS:
            nq = q + dq
            nr = r + dr
            cand = axial_to_offset(nq, nr, self.hex_coord)
            cand = self._normalize(cand)
            if not self.in_bounds(cand):
                continue
            if self.is_blocked(cand):
                continue
            out.append((cand, self.cost_at(cand)))
        return out

    def neighbors(self, node):
        node = _as_node(node, "node")
        norm = self._normalize(node)
        if self.neighbors_fn is not None:
            raw = self.neighbors_fn(norm)
            raw = _require_list(raw, "neighbors_fn result")
            out = []
            for item in raw:
                if type(item) in (list, tuple) and len(item) == 2 and type(item[0]) in (list, tuple):
                    cand = _as_node(item[0], "neighbors_fn neighbor")
                    step = _require_positive_number(item[1], "neighbors_fn step cost")
                elif type(item) in (list, tuple) and len(item) == 2:
                    cand = _as_node(item, "neighbors_fn neighbor")
                    step = self.cost_at(cand)
                else:
                    raise PathfindingError(
                        "neighbors_fn must return (col, row) pairs or ((col, row), cost) pairs, got %r." % (item,),
                        code="bad_metadata",
                    )
                cand = self._normalize(cand)
                if not self.in_bounds(cand):
                    continue
                if self.is_blocked(cand):
                    continue
                out.append((cand, step))
            return out
        if self.grid_type == "square":
            return self._square_neighbors(norm)
        return self._hex_neighbors(norm)

    def heuristic(self, a, b):
        a = _as_node(a, "a")
        b = _as_node(b, "b")
        if self.grid_type == "hex":
            return hex_distance(a, b, self.hex_coord) * self.min_cost
        dx = abs(a[0] - b[0])
        dy = abs(a[1] - b[1])
        if self.wrap_x and self.cols is not None:
            dx = min(dx, self.cols - dx)
        if self.wrap_y and self.rows is not None:
            dy = min(dy, self.rows - dy)
        if not self.allow_diagonal:
            return (dx + dy) * self.min_cost
        big = dx if dx > dy else dy
        small = dy if dx > dy else dx
        return self.min_cost * (big + (self.diagonal_cost - 1.0) * small)

    def _line_tiles(self, a, b):
        a = _as_node(a, "a")
        b = _as_node(b, "b")
        if self.grid_type == "hex":
            return hex_line(a, b, self.hex_coord)
        x0, y0 = a
        x1, y1 = b
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        x = x0
        y = y0
        out = [(x, y)]
        while not (x == x1 and y == y1):
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy
            out.append((x, y))
        return out

    def find_path(self, start, goal, straight_line_first=False):
        straight_line_first = _require_bool(straight_line_first, "straight_line_first")
        start = _as_node(start, "start")
        goal = _as_node(goal, "goal")
        start = self._normalize(start)
        goal = self._normalize(goal)
        if start == goal:
            if self.is_blocked(start):
                raise PathfindingError(
                    "Start %r is blocked." % (start,),
                    code="blocked_start",
                )
            return PathResult([start], 0.0, True, 0, start, goal)
        if not self.in_bounds(start):
            raise PathfindingError(
                "Start %r is outside the grid." % (start,),
                code="bad_tile",
            )
        if not self.in_bounds(goal):
            raise PathfindingError(
                "Goal %r is outside the grid." % (goal,),
                code="bad_tile",
            )
        if self.is_blocked(start):
            raise PathfindingError(
                "Start %r is blocked." % (start,),
                code="blocked_start",
            )
        if self.is_blocked(goal):
            raise PathfindingError(
                "Goal %r is blocked." % (goal,),
                code="blocked_goal",
            )
        if straight_line_first:
            if self.has_line_of_sight(start, goal):
                return PathResult([start, goal], float(self.heuristic(start, goal)), True, 0, start, goal)
            line = self._line_tiles(start, goal)
            mid = start
            for _node in line[1:]:
                if self.is_blocked(_node):
                    break
                if not self.has_line_of_sight(start, _node):
                    break
                mid = _node
            if mid != start:
                rest = self.find_path(mid, goal, straight_line_first=False)
                if rest.found:
                    _idx = line.index(mid)
                    straight = line[:_idx + 1]
                    combined = straight + rest.path[1:]
                    total = float(len(straight) - 1) * float(self.default_cost) + float(rest.cost)
                    return PathResult(combined, total, True, rest.visited, start, goal)
        open_heap = []
        counter = 0
        heapq.heappush(open_heap, (0.0, counter, start))
        came_from = {}
        g_score = {}
        g_score[start] = 0.0
        closed = set()
        visited = 0
        while len(open_heap) > 0:
            current_f, _, current = heapq.heappop(open_heap)
            if current in closed:
                continue
            closed.add(current)
            visited += 1
            if current == goal:
                path = [current]
                while current in came_from:
                    current = came_from[current]
                    path.append(current)
                path.reverse()
                return PathResult(path, g_score[goal], True, visited, start, goal)
            for neighbor, step_cost in self.neighbors(current):
                if neighbor in closed:
                    continue
                tentative = g_score[current] + step_cost
                if neighbor not in g_score or tentative < g_score[neighbor]:
                    came_from[neighbor] = current
                    g_score[neighbor] = tentative
                    f = tentative + self.heuristic(neighbor, goal)
                    counter += 1
                    heapq.heappush(open_heap, (f, counter, neighbor))
        return PathResult([], 0.0, False, visited, start, goal)

    def _square_has_line_of_sight(self, a, b):
        x0, y0 = a
        x1, y1 = b
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        x = x0
        y = y0
        while True:
            if self.is_blocked((x, y)):
                return False
            if x == x1 and y == y1:
                return True
            e2 = 2 * err
            nx = x
            ny = y
            if e2 > -dy:
                err -= dy
                nx += sx
            if e2 < dx:
                err += dx
                ny += sy
            if nx != x and ny != y and not self.allow_corner_cut:
                if self.is_blocked((nx, y)) or self.is_blocked((x, ny)):
                    return False
            x = nx
            y = ny

    def _hex_has_line_of_sight(self, a, b):
        for node in hex_line(a, b, self.hex_coord):
            if self.is_blocked(node):
                return False
        return True

    def has_line_of_sight(self, a, b):
        a = _as_node(a, "a")
        b = _as_node(b, "b")
        if self.grid_type == "hex":
            return self._hex_has_line_of_sight(a, b)
        if self.neighbors_fn is not None:
            return False
        return self._square_has_line_of_sight(a, b)

    def smooth_path(self, path):
        raw = _require_list(path, "path")
        if len(raw) <= 2:
            return [_as_node(p, "path entry") for p in raw]
        pts = [_as_node(p, "path entry") for p in raw]
        out = [pts[0]]
        i = 0
        while i < len(pts) - 1:
            far = i + 1
            for j in range(len(pts) - 1, i, -1):
                if self.has_line_of_sight(pts[i], pts[j]):
                    far = j
                    break
            out.append(pts[far])
            i = far
        return out

    def tile_center(self, node):
        node = _as_node(node, "node")
        if self.grid_type == "hex":
            q, r = offset_to_axial(node[0], node[1], self.hex_coord)
            x, y = hex_to_pixel(q, r, self.hex_size, self.hex_layout, self.hex_origin[0], self.hex_origin[1])
            return (x, y)
        x = self.origin_x + (node[0] + 0.5) * self.tile_size
        y = self.origin_y + (node[1] + 0.5) * self.tile_size
        return (x, y)

    def path_centers(self, path):
        raw = _require_list(path, "path")
        return [self.tile_center(p) for p in raw]

    def tile_at_pixel(self, x, y):
        x = _require_number(x, "x")
        y = _require_number(y, "y")
        if self.grid_type == "hex":
            q, r = pixel_to_hex(x, y, self.hex_size, self.hex_layout, self.hex_origin[0], self.hex_origin[1])
            node = axial_to_offset(q, r, self.hex_coord)
            return self._normalize(node)
        tx = int((x - self.origin_x) // self.tile_size)
        ty = int((y - self.origin_y) // self.tile_size)
        return self._normalize((tx, ty))

    def to_dict(self):
        costs = {}
        for node, cost in self.costs.items():
            costs[_node_key(node)] = cost
        return {
            "grid_type": self.grid_type,
            "cols": self.cols,
            "rows": self.rows,
            "blocked": [list(n) for n in sorted(list(self.blocked))],
            "costs": costs,
            "default_cost": self.default_cost,
            "allow_diagonal": self.allow_diagonal,
            "diagonal_cost": self.diagonal_cost,
            "allow_corner_cut": self.allow_corner_cut,
            "hex_layout": self.hex_layout,
            "hex_coord": self.hex_coord,
            "hex_size": self.hex_size,
            "hex_origin": list(self.hex_origin),
            "tile_size": self.tile_size,
            "origin_x": self.origin_x,
            "origin_y": self.origin_y,
            "wrap_x": self.wrap_x,
            "wrap_y": self.wrap_y,
            "min_cost": self.min_cost,
        }

    @classmethod
    def from_dict(cls, data):
        _require_dict(data, "data")
        allowed = set(["grid_type", "cols", "rows", "blocked", "costs", "default_cost", "allow_diagonal", "diagonal_cost", "allow_corner_cut", "hex_layout", "hex_coord", "hex_size", "hex_origin", "tile_size", "origin_x", "origin_y", "wrap_x", "wrap_y", "min_cost", "nodes"])
        _validate_no_unknown(data, allowed, "data")
        blocked = None
        if "blocked" in data and data["blocked"] is not None:
            blocked = [_as_node(b, "blocked entry") for b in _require_list(data["blocked"], "blocked")]
        costs = None
        if "costs" in data and data["costs"] is not None:
            _require_dict(data["costs"], "costs")
            costs = {}
            for key, value in data["costs"].items():
                costs[_parse_node_key(key)] = _require_positive_number(value, "costs")
        nodes = None
        if "nodes" in data and data["nodes"] is not None:
            nodes = [_as_node(n, "nodes entry") for n in _require_list(data["nodes"], "nodes")]
        return cls(
            grid_type=data.get("grid_type", "square"),
            cols=data.get("cols", None),
            rows=data.get("rows", None),
            blocked=blocked,
            costs=costs,
            default_cost=data.get("default_cost", 1.0),
            allow_diagonal=data.get("allow_diagonal", False),
            diagonal_cost=data.get("diagonal_cost", None),
            allow_corner_cut=data.get("allow_corner_cut", False),
            hex_layout=data.get("hex_layout", "pointy"),
            hex_coord=data.get("hex_coord", "axial"),
            hex_size=data.get("hex_size", 32),
            hex_origin=tuple(data.get("hex_origin", (0, 0))),
            tile_size=data.get("tile_size", 70),
            origin_x=data.get("origin_x", 0),
            origin_y=data.get("origin_y", 0),
            wrap_x=data.get("wrap_x", False),
            wrap_y=data.get("wrap_y", False),
            nodes=nodes,
            min_cost=data.get("min_cost", None),
        )

def find_path(grid, start, goal):
    if not isinstance(grid, Grid):
        raise PathfindingError(
            "find_path needs a Grid, got %r." % (grid,),
            code="bad_metadata",
        )
    return grid.find_path(start, goal)

def a_star(grid, start, goal):
    return find_path(grid, start, goal)

def find_path_straight_first(grid, start, goal):
    if not isinstance(grid, Grid):
        raise PathfindingError(
            "find_path_straight_first needs a Grid, got %r." % (grid,),
            code="bad_metadata",
        )
    return grid.find_path(start, goal, straight_line_first=True)

def from_spritescene(scene, cost_by_ground=None, default_cost=1.0, allow_diagonal=False, diagonal_cost=None, allow_corner_cut=False):
    if scene is None:
        raise PathfindingError("from_spritescene needs a Scene.", code="bad_metadata")
    try:
        cols = scene.cols
        rows = scene.rows
        obstacles = scene.obstacles
        ground = scene.ground
        tile_size = scene.tile_size
    except Exception:
        raise PathfindingError(
            "from_spritescene needs a Scene with cols, rows, obstacles, ground, and tile_size.",
            code="bad_metadata",
        )
    if cost_by_ground is None:
        cost_by_ground = dict(DEFAULT_COST_BY_GROUND)
    else:
        _require_dict(cost_by_ground, "cost_by_ground")
        for k, v in cost_by_ground.items():
            _require_str(k, "cost_by_ground key")
            _require_positive_number(v, "cost_by_ground[%r]" % (k,))
    blocked = []
    costs = {}
    for ty in range(rows):
        for tx in range(cols):
            node = (tx, ty)
            if node in obstacles:
                blocked.append(node)
                continue
            kind = None
            try:
                kind = ground[ty][tx]
            except Exception:
                kind = None
            if kind in cost_by_ground:
                costs[node] = cost_by_ground[kind]
            else:
                costs[node] = default_cost
    return Grid(
        grid_type="square",
        cols=cols,
        rows=rows,
        blocked=blocked,
        costs=costs,
        default_cost=default_cost,
        allow_diagonal=allow_diagonal,
        diagonal_cost=diagonal_cost,
        allow_corner_cut=allow_corner_cut,
        tile_size=tile_size,
    )

grid_from_spritescene = from_spritescene
