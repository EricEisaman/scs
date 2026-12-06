"""SCS extension: spritescene_layout. Configuration for scene layouts and
their dynamics. Layouts are string grids, one char per tile, one string
per row. No timeouts. No fakes. No fallbacks. One layout path only.
Used by apps/spriteland.py with extensions/spritescene.py.
"""
import json

class LayoutError(Exception):
    def __init__(self, message, code="spritescene_layout_error"):
        super(LayoutError, self).__init__(message)
        self.message = message
        self.code = code

def _require_int(value, name):
    if type(value) is not int:
        raise LayoutError("%s must be an int, got %r." % (name, value))
    return value

def _require_positive_int(value, name):
    _require_int(value, name)
    if value <= 0:
        raise LayoutError("%s must be positive, got %r." % (name, value))
    return value

def _require_str(value, name):
    if type(value) is not str:
        raise LayoutError("%s must be a str, got %r." % (name, value))
    return value

def _require_bool(value, name):
    if type(value) is not bool:
        raise LayoutError("%s must be a bool, got %r." % (name, value))
    return value

def _require_dict(value, name):
    if type(value) is not dict:
        raise LayoutError("%s must be a dict, got %r." % (name, value))
    return value

def _require_list(value, name):
    if type(value) is not list:
        raise LayoutError("%s must be a list, got %r." % (name, value))
    return value

def _validate_no_unknown(value, allowed, name):
    _require_dict(value, name)
    for key in value:
        if key not in allowed:
            raise LayoutError(
                "%s has unknown key %r. Allowed keys are %s." % (name, key, sorted(allowed))
            )

DEFAULT_LEGEND = {
    ".": "ground",
    "=": "road",
    ":": "path",
    "H": "building",
    "S": "building",
    "W": "water",
    "Q": "quicksand",
    "C": "campfire",
    "T": "tree",
    "B": "bush",
    "F": "fence",
    "E": "hedge",
    "#": "rock_wall",
    "P": "plant",
    "D": "door",
}

RECT_KINDS = ["building", "road", "path", "water", "quicksand", "fence", "hedge", "rock_wall"]

SINGLE_KINDS = ["campfire", "tree", "bush", "plant", "door"]

DEFAULT_DYNAMICS_BY_KIND = {
    "campfire": {"kind": "flicker", "amplitude": 3, "period_ms": 400, "fps": 12, "loop": True},
    "water": {"kind": "shimmer", "amplitude": 2, "period_ms": 1200, "fps": 8, "loop": True},
    "quicksand": {"kind": "pulse", "amplitude": 2, "period_ms": 900, "fps": 8, "loop": True},
    "tree": {"kind": "static", "amplitude": 0, "period_ms": 1000, "fps": 12, "loop": True},
    "bush": {"kind": "static", "amplitude": 0, "period_ms": 1000, "fps": 12, "loop": True},
    "plant": {"kind": "breathe", "amplitude": 1, "period_ms": 1600, "fps": 8, "loop": True},
}

def _validate_dynamics(dynamics, name="dynamics"):
    _require_dict(dynamics, name)
    for kind, cfg in dynamics.items():
        _require_str(kind, name + " kind")
        _require_dict(cfg, name + " config for " + kind)
        _validate_no_unknown(
            cfg,
            ["kind", "amplitude", "period_ms", "speed", "range_px", "loop",
             "pingpong", "fps", "animation_name", "offset_x", "offset_y"],
            name + " config for " + kind,
        )
        dyn_kind = cfg.get("kind", "static")
        _require_str(dyn_kind, name + " kind value")
    return dict(dynamics)

class SceneLayout(object):
    def __init__(self, name, rows, legend=None, label="", ground="grass",
                 is_interior=False, interior_of=None, doors=None,
                 dynamics=None, tile_size=70):
        self.name = _require_str(name, "layout name")
        if self.name == "":
            raise LayoutError("Layout name must not be empty.")
        _require_list(rows, "layout rows")
        if len(rows) == 0:
            raise LayoutError("Layout %r needs at least one row." % (self.name,))
        for row in rows:
            _require_str(row, "layout row")
            if row == "":
                raise LayoutError("Layout %r has an empty row." % (self.name,))
        width = len(rows[0])
        for row in rows:
            if len(row) != width:
                raise LayoutError(
                    "Layout %r rows must all have length %d, got %r." % (self.name, width, row)
                )
        self.rows = list(rows)
        if legend is None:
            self.legend = dict(DEFAULT_LEGEND)
        else:
            _require_dict(legend, "layout legend")
            self.legend = dict(legend)
        for ch in "".join(self.rows):
            if ch not in self.legend:
                raise LayoutError(
                    "Layout %r uses char %r with no legend entry." % (self.name, ch)
                )
        self.label = _require_str(label, "layout label")
        self.ground = _require_str(ground, "layout ground")
        self.is_interior = _require_bool(is_interior, "layout is_interior")
        if interior_of is not None:
            _require_str(interior_of, "layout interior_of")
        self.interior_of = interior_of
        if doors is None:
            self.doors = {}
        else:
            _require_dict(doors, "layout doors")
            self.doors = dict(doors)
        if dynamics is None:
            self.dynamics = dict(DEFAULT_DYNAMICS_BY_KIND)
        else:
            self.dynamics = _validate_dynamics(dynamics, "layout dynamics")
        self.tile_size = _require_positive_int(tile_size, "layout tile_size")

    def width(self):
        return len(self.rows[0])

    def height(self):
        return len(self.rows)

    def char_at(self, tx, ty):
        _require_int(tx, "tx")
        _require_int(ty, "ty")
        if tx < 0 or ty < 0 or tx >= self.width() or ty >= self.height():
            raise LayoutError("Tile (%d, %d) is outside layout %r." % (tx, ty, self.name))
        return self.rows[ty][tx]

    def kind_at(self, tx, ty):
        return self.legend[self.char_at(tx, ty)]

    def dynamics_for_kind(self, kind):
        _require_str(kind, "kind")
        if kind in self.dynamics:
            return dict(self.dynamics[kind])
        return {"kind": "static", "amplitude": 0, "period_ms": 1000, "fps": 12, "loop": True}

    def dynamics_for_char(self, ch):
        _require_str(ch, "char")
        if ch not in self.legend:
            raise LayoutError("Char %r has no legend entry." % (ch,))
        return self.dynamics_for_kind(self.legend[ch])

    def placements(self):
        visited = set()
        out = []
        for ty in range(self.height()):
            for tx in range(self.width()):
                if (tx, ty) in visited:
                    continue
                ch = self.char_at(tx, ty)
                kind = self.legend[ch]
                if kind == "ground":
                    visited.add((tx, ty))
                    continue
                if kind in RECT_KINDS:
                    w = 0
                    while tx + w < self.width() and self.char_at(tx + w, ty) == ch:
                        w += 1
                    h = 1
                    while ty + h < self.height():
                        ok = True
                        for dx in range(w):
                            if self.char_at(tx + dx, ty + h) != ch:
                                ok = False
                                break
                        if not ok:
                            break
                        h += 1
                    for dy in range(h):
                        for dx in range(w):
                            visited.add((tx + dx, ty + dy))
                    out.append({
                        "kind": kind,
                        "char": ch,
                        "tx": tx,
                        "ty": ty,
                        "w": w,
                        "h": h,
                        "label": kind,
                        "dynamics": self.dynamics_for_kind(kind),
                    })
                else:
                    visited.add((tx, ty))
                    out.append({
                        "kind": kind,
                        "char": ch,
                        "tx": tx,
                        "ty": ty,
                        "w": 1,
                        "h": 1,
                        "label": kind,
                        "dynamics": self.dynamics_for_kind(kind),
                    })
        return out

    def to_dict(self):
        return {
            "name": self.name,
            "rows": list(self.rows),
            "legend": dict(self.legend),
            "label": self.label,
            "ground": self.ground,
            "is_interior": self.is_interior,
            "interior_of": self.interior_of,
            "doors": dict(self.doors),
            "dynamics": dict(self.dynamics),
            "tile_size": self.tile_size,
        }

    def to_json(self):
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data):
        _require_dict(data, "layout")
        _validate_no_unknown(
            data,
            ["name", "rows", "legend", "label", "ground", "is_interior",
             "interior_of", "doors", "dynamics", "tile_size"],
            "layout",
        )
        doors = data.get("doors", {})
        fixed_doors = {}
        for key, value in doors.items():
            if type(key) is str and "," in key:
                bits = key.split(",")
                fixed_doors[(int(bits[0]), int(bits[1]))] = value
            else:
                fixed_doors[key] = value
        return cls(
            name=data.get("name", ""),
            rows=data.get("rows", []),
            legend=data.get("legend", None),
            label=data.get("label", ""),
            ground=data.get("ground", "grass"),
            is_interior=data.get("is_interior", False),
            interior_of=data.get("interior_of", None),
            doors=fixed_doors,
            dynamics=data.get("dynamics", None),
            tile_size=data.get("tile_size", 70),
        )

    @classmethod
    def from_json(cls, text):
        _require_str(text, "layout json")
        try:
            data = json.loads(text)
        except Exception as exc:
            raise LayoutError("Layout json failed: " + str(exc))
        return cls.from_dict(data)

class LayoutSet(object):
    def __init__(self, layouts=None):
        self.layouts = {}
        if layouts is not None:
            _require_list(layouts, "layouts")
            for entry in layouts:
                self.add_layout(entry)

    def add_layout(self, entry):
        if type(entry) is dict:
            layout = SceneLayout.from_dict(entry)
        elif type(entry) is SceneLayout:
            layout = entry
        else:
            raise LayoutError("Layout entry must be dict or SceneLayout.")
        if layout.name in self.layouts:
            raise LayoutError("Layout %r is already in set." % (layout.name,))
        self.layouts[layout.name] = layout
        return layout

    def get_layout(self, name):
        _require_str(name, "layout name")
        if name not in self.layouts:
            raise LayoutError("No layout %r in set." % (name,))
        return self.layouts[name]

    def layout_names(self):
        return sorted(self.layouts.keys())

    def to_dict(self):
        return {
            "layouts": [l.to_dict() for l in self.layouts.values()],
        }

    def to_json(self):
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data):
        _require_dict(data, "layout set")
        _validate_no_unknown(data, ["layouts"], "layout set")
        return cls(layouts=data.get("layouts", []))

    @classmethod
    def from_json(cls, text):
        _require_str(text, "layout set json")
        try:
            data = json.loads(text)
        except Exception as exc:
            raise LayoutError("Layout set json failed: " + str(exc))
        return cls.from_dict(data)

def default_layout_set():
    village_rows = [
        "##############################",
        "#............................#",
        "#.T.........T.............T..#",
        "#...HHHHHH........SSSSSS.....#",
        "#...HHHHHH.....B..SSSSSS.....#",
        "#...HHHHHHB.......SSSSSS..B..#",
        "#...HHHHHH........SSSSSS.....#",
        "#...HHDHHH........SSDSSS.....#",
        "#.....:.............:........#",
        "#============================#",
        "#============================#",
        "#.T.EEEEEE........EEEEEE...T.#",
        "#....:..FFF.C................#",
        "#.WWWW................C......#",
        "#.WWWW.......................#",
        "#.WWWW........QQQ............#",
        "#...........B.QQQ............#",
        "#.........T..............T...#",
        "#............................#",
        "##############################",
    ]
    house_rows = [
        "...............",
        "...............",
        "..###.......C..",
        "...............",
        "...............",
        "..........##...",
        "...............",
        "..P............",
        "...............",
        ".......D.......",
    ]
    shop_rows = [
        "...............",
        "...............",
        "...######......",
        "...............",
        "...............",
        "..##......##...",
        "...............",
        "............P..",
        "...............",
        ".......D.......",
    ]
    layout_set = LayoutSet()
    layout_set.add_layout({
        "name": "village",
        "rows": village_rows,
        "label": "Village",
        "ground": "grass",
        "is_interior": False,
        "interior_of": None,
        "doors": {(6, 7): ("house_inside", 7, 8), (20, 7): ("shop_inside", 7, 8)},
    })
    layout_set.add_layout({
        "name": "house_inside",
        "rows": house_rows,
        "label": "House Inside",
        "ground": "floor_wood",
        "is_interior": True,
        "interior_of": "house",
        "doors": {(7, 9): ("village", 6, 8)},
    })
    layout_set.add_layout({
        "name": "shop_inside",
        "rows": shop_rows,
        "label": "Shop Inside",
        "ground": "floor_stone",
        "is_interior": True,
        "interior_of": "shop",
        "doors": {(7, 9): ("village", 20, 8)},
    })
    return layout_set
