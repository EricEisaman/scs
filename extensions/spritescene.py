"""SCS extension: spritescene. Tile scenes, elements, obstacles, triggers.

A spritescene is a tile world. One manager holds many scenes. Each scene
has a ground grid plus elements such as buildings, trees, bushes, hedge
rows, campfires, water, roads, paths, quicksand, and rock walls.

Any element, or any part of an element, can be an obstacle or an event
trigger. A door is a trigger on one tile of a building. A campfire is a
trigger on its tiles. Quicksand is a trigger on its tiles. The app owns
what happens on a trigger. It registers a handler. The manager only
detects the hit and calls the handler.

Buildings have an exterior representation and an interior representation.
The exterior lives in one scene. The interior lives in another scene.
A door trigger switches the actor between those scenes.

Collision is handled here. The app never checks tiles itself. It calls
try_move for a character or an NPC. The manager moves on each axis
separately, so an actor slides along a wall instead of sticking.

There are no timeouts and no polling. Movement is driven by onStep.
Triggers fire from onStep after a move. Drawing uses the 2D CMU Graphics
API only: drawRect, drawCircle, drawLabel, drawLine. No DOM panel.

Use it with spritesheet and proc_audio from the app:

    import extensions.spritescene as spritescene_ext

    def build(app):
        app.world = spritescene_ext.Spritescene()
        village = spritescene_ext.Scene("village", cols=30, rows=20)
        village.fill_ground("grass")
        village.add_road(0, 9, 30, 2)
        village.add_building("house", 4, 3, 6, 5, door_tx=6, door_ty=7,
            interior_scene="house_inside")
        house = spritescene_ext.Scene("house_inside", cols=15, rows=10)
        house.fill_ground("floor_wood")
        house.is_interior = True
        app.world.add_scene(village)
        app.world.add_scene(house)
        app.world.set_current("village")
        app.world.add_actor("player", 500, 500, radius=16)
        app.world.on_trigger("door:house", on_door)

    def onStep(app):
        result = app.world.try_move("player", dx, dy)
        events = app.world.check_triggers("player")
"""

from scs import drawRect, drawCircle, drawLabel, drawLine, rgb

GROUND_COLORS = {
    "grass": rgb(74, 124, 62),
    "grass_dark": rgb(66, 112, 56),
    "dirt": rgb(150, 115, 70),
    "path": rgb(196, 164, 110),
    "road": rgb(70, 70, 76),
    "road_edge": rgb(220, 200, 60),
    "water": rgb(52, 120, 200),
    "quicksand": rgb(210, 180, 90),
    "floor_wood": rgb(168, 124, 78),
    "floor_stone": rgb(140, 140, 148),
    "sand": rgb(230, 210, 150),
    "stone": rgb(120, 120, 128),
}

GROUND_LABELS = {
    "grass": "Grass",
    "dirt": "Dirt",
    "path": "Path",
    "road": "Road",
    "water": "Water",
    "quicksand": "Quicksand",
    "floor_wood": "Wood floor",
    "floor_stone": "Stone floor",
    "sand": "Sand",
    "stone": "Stone",
}

ELEMENT_KINDS = [
    "building",
    "tree",
    "bush",
    "hedge",
    "campfire",
    "water",
    "road",
    "path",
    "quicksand",
    "rock_wall",
    "door",
    "fence",
    "flower",
    "rock",
    "plant",
]

TRIGGER_KINDS = [
    "door",
    "campfire",
    "quicksand",
    "water",
    "custom",
]

def _require_int(value, name):
    if type(value) is not int or type(value) is bool:
        raise SpritesceneError(
            "%s must be an int, got %r." % (name, value),
            code="bad_metadata",
        )
    return value

def _require_positive_int(value, name):
    value = _require_int(value, name)
    if value <= 0:
        raise SpritesceneError(
            "%s must be positive, got %d." % (name, value),
            code="bad_metadata",
        )
    return value

def _require_nonnegative_int(value, name):
    value = _require_int(value, name)
    if value < 0:
        raise SpritesceneError(
            "%s must be zero or more, got %d." % (name, value),
            code="bad_metadata",
        )
    return value

def _require_str(value, name):
    if type(value) is not str or value == "":
        raise SpritesceneError(
            "%s must be a non empty string, got %r." % (name, value),
            code="bad_metadata",
        )
    return value

def _require_bool(value, name):
    if type(value) is not bool:
        raise SpritesceneError(
            "%s must be True or False, got %r." % (name, value),
            code="bad_metadata",
        )
    return value

def _validate_no_unknown(value, allowed, name):
    if type(value) is not dict:
        raise SpritesceneError(
            "%s must be a dict, got %r." % (name, value),
            code="bad_metadata",
        )
    for key in value:
        if key not in allowed:
            raise SpritesceneError(
                "Unknown key %r in %s. Allowed keys are %s."
                % (key, name, sorted(allowed)),
                code="bad_metadata",
            )
    return value

def _tile_key(tx, ty):
    return (int(tx), int(ty))

class SpritesceneError(Exception):
    """Raised when a scene, element, actor, or trigger is invalid."""

    def __init__(self, message, code="spritescene_error"):
        super().__init__(message)
        self.message = message
        self.code = code

class Trigger:
    """One trigger. Tiles plus a handler plus optional target."""

    def __init__(self, trigger_id, kind, tiles, handler=None,
                 message="", sound="", target_scene=None,
                 entry_tx=None, entry_ty=None, once=False):
        self.id = _require_str(trigger_id, "trigger_id")
        if kind not in TRIGGER_KINDS:
            raise SpritesceneError(
                "Trigger kind %r is not in %s." % (kind, TRIGGER_KINDS),
                code="bad_metadata",
            )
        self.kind = kind
        self.tiles = []
        for tile in tiles:
            if type(tile) not in (list, tuple) or len(tile) != 2:
                raise SpritesceneError(
                    "Trigger tiles must be (tx, ty) pairs, got %r." % (tile,),
                    code="bad_metadata",
                )
            self.tiles.append(_tile_key(tile[0], tile[1]))
        self.handler = handler
        self.message = message if type(message) is str else ""
        self.sound = sound if type(sound) is str else ""
        self.target_scene = target_scene
        self.entry_tx = entry_tx
        self.entry_ty = entry_ty
        self.once = _require_bool(once, "once")
        self.fired_for = set()

    def to_dict(self):
        return {
            "id": self.id,
            "kind": self.kind,
            "tiles": list(self.tiles),
            "message": self.message,
            "sound": self.sound,
            "target_scene": self.target_scene,
            "entry_tx": self.entry_tx,
            "entry_ty": self.entry_ty,
            "once": self.once,
        }

class Element:
    """One element. A set of tiles with per tile obstacle and trigger."""

    def __init__(self, element_id, kind, tiles, rect=None, label="",
                 obstacle=True, trigger_id=None, trigger_kind=None,
                 target_scene=None, entry_tx=None, entry_ty=None,
                 color=None, roof_color=None, wall_color=None,
                 interior_scene=None, door_tiles=None):
        self.id = _require_str(element_id, "element_id")
        if kind not in ELEMENT_KINDS:
            raise SpritesceneError(
                "Element kind %r is not in %s." % (kind, ELEMENT_KINDS),
                code="bad_metadata",
            )
        self.kind = kind
        self.tiles = []
        for tile in tiles:
            if type(tile) not in (list, tuple) or len(tile) != 2:
                raise SpritesceneError(
                    "Element tiles must be (tx, ty) pairs, got %r." % (tile,),
                    code="bad_metadata",
                )
            self.tiles.append(_tile_key(tile[0], tile[1]))
        if len(self.tiles) == 0:
            raise SpritesceneError(
                "Element %r needs at least one tile." % (self.id,),
                code="bad_metadata",
            )
        self.rect = rect
        self.label = label if type(label) is str else ""
        self.obstacle = _require_bool(obstacle, "obstacle")
        self.obstacle_tiles = set()
        if obstacle:
            for tile in self.tiles:
                self.obstacle_tiles.add(tile)
        self.trigger_tiles = {}
        self.trigger_id = trigger_id
        self.trigger_kind = trigger_kind
        self.target_scene = target_scene
        self.entry_tx = entry_tx
        self.entry_ty = entry_ty
        self.color = color
        self.roof_color = roof_color
        self.wall_color = wall_color
        self.interior_scene = interior_scene
        self.door_tiles = []
        if door_tiles is not None:
            for tile in door_tiles:
                self.door_tiles.append(_tile_key(tile[0], tile[1]))
        if trigger_id is not None and trigger_kind is not None:
            for tile in self.door_tiles:
                self.trigger_tiles[tile] = trigger_id
            if len(self.door_tiles) == 0:
                for tile in self.tiles:
                    self.trigger_tiles[tile] = trigger_id

    def set_obstacle(self, tiles, obstacle=True):
        _require_bool(obstacle, "obstacle")
        for tile in tiles:
            key = _tile_key(tile[0], tile[1])
            if obstacle:
                self.obstacle_tiles.add(key)
            else:
                self.obstacle_tiles.discard(key)

    def set_trigger(self, tiles, trigger_id):
        _require_str(trigger_id, "trigger_id")
        for tile in tiles:
            key = _tile_key(tile[0], tile[1])
            self.trigger_tiles[key] = trigger_id

    def clear_trigger(self, tiles):
        for tile in tiles:
            key = _tile_key(tile[0], tile[1])
            if key in self.trigger_tiles:
                del self.trigger_tiles[key]

    def to_dict(self):
        return {
            "id": self.id,
            "kind": self.kind,
            "tiles": list(self.tiles),
            "rect": self.rect,
            "label": self.label,
            "obstacle_tiles": sorted(list(self.obstacle_tiles)),
            "trigger_tiles": {str(k): v for k, v in self.trigger_tiles.items()},
            "trigger_id": self.trigger_id,
            "target_scene": self.target_scene,
            "interior_scene": self.interior_scene,
            "door_tiles": list(self.door_tiles),
        }

class Scene:
    """One tile scene. Ground grid plus elements, obstacles, triggers."""

    def __init__(self, name, cols, rows, tile_size=70, ground="grass"):
        self.name = _require_str(name, "name")
        self.cols = _require_positive_int(cols, "cols")
        self.rows = _require_positive_int(rows, "rows")
        self.tile_size = _require_positive_int(tile_size, "tile_size")
        if ground not in GROUND_COLORS:
            raise SpritesceneError(
                "Ground %r is not in %s." % (ground, sorted(GROUND_COLORS)),
                code="bad_metadata",
            )
        self.default_ground = ground
        self.ground = []
        for ty in range(rows):
            row = []
            for tx in range(cols):
                row.append(ground)
            self.ground.append(row)
        self.elements = {}
        self.obstacles = set()
        self.triggers = {}
        self.triggers_by_id = {}
        self.is_interior = False
        self.interior_of = None
        self.label = name

    def _check_tile(self, tx, ty):
        tx = _require_int(tx, "tx")
        ty = _require_int(ty, "ty")
        if tx < 0 or tx >= self.cols or ty < 0 or ty >= self.rows:
            raise SpritesceneError(
                "Tile (%d, %d) is outside scene %r with %dx%d tiles."
                % (tx, ty, self.name, self.cols, self.rows),
                code="bad_tile",
            )
        return tx, ty

    def _tiles_for_rect(self, tx, ty, w, h):
        tx = _require_int(tx, "tx")
        ty = _require_int(ty, "ty")
        w = _require_positive_int(w, "w")
        h = _require_positive_int(h, "h")
        tiles = []
        for y in range(ty, ty + h):
            for x in range(tx, tx + w):
                self._check_tile(x, y)
                tiles.append((x, y))
        return tiles

    def set_ground(self, tx, ty, kind):
        self._check_tile(tx, ty)
        if kind not in GROUND_COLORS:
            raise SpritesceneError(
                "Ground %r is not in %s." % (kind, sorted(GROUND_COLORS)),
                code="bad_metadata",
            )
        self.ground[ty][tx] = kind

    def fill_ground(self, kind):
        if kind not in GROUND_COLORS:
            raise SpritesceneError(
                "Ground %r is not in %s." % (kind, sorted(GROUND_COLORS)),
                code="bad_metadata",
            )
        for ty in range(self.rows):
            for tx in range(self.cols):
                self.ground[ty][tx] = kind
        self.default_ground = kind

    def fill_rect(self, tx, ty, w, h, kind):
        tiles = self._tiles_for_rect(tx, ty, w, h)
        for (x, y) in tiles:
            self.set_ground(x, y, kind)
        return tiles

    def ground_at(self, tx, ty):
        if tx < 0 or tx >= self.cols or ty < 0 or ty >= self.rows:
            return None
        return self.ground[ty][tx]

    def ground_at_px(self, x, y):
        tx = int(x // self.tile_size)
        ty = int(y // self.tile_size)
        return self.ground_at(tx, ty)

    def tile_at_px(self, x, y):
        return (int(x // self.tile_size), int(y // self.tile_size))

    def tile_center(self, tx, ty):
        self._check_tile(tx, ty)
        half = self.tile_size // 2
        return (tx * self.tile_size + half, ty * self.tile_size + half)

    def add_element(self, element_id, kind, tiles, rect=None, label="",
                    obstacle=True, trigger_id=None, trigger_kind=None,
                    target_scene=None, entry_tx=None, entry_ty=None,
                    color=None, roof_color=None, wall_color=None,
                    interior_scene=None, door_tiles=None):
        _require_str(element_id, "element_id")
        if element_id in self.elements:
            raise SpritesceneError(
                "Element %r already exists in scene %r."
                % (element_id, self.name),
                code="bad_metadata",
            )
        element = Element(
            element_id, kind, tiles, rect=rect, label=label,
            obstacle=obstacle, trigger_id=trigger_id,
            trigger_kind=trigger_kind, target_scene=target_scene,
            entry_tx=entry_tx, entry_ty=entry_ty, color=color,
            roof_color=roof_color, wall_color=wall_color,
            interior_scene=interior_scene, door_tiles=door_tiles,
        )
        self.elements[element_id] = element
        for tile in element.obstacle_tiles:
            self.obstacles.add(tile)
        for tile, tid in element.trigger_tiles.items():
            self._link_trigger_tile(tile, tid)
        return element

    def _link_trigger_tile(self, tile, trigger_id):
        if trigger_id in self.triggers_by_id:
            trigger = self.triggers_by_id[trigger_id]
            if tile not in trigger.tiles:
                trigger.tiles.append(tile)
        self.triggers[tile] = trigger_id

    def add_building(self, building_id, tx, ty, w, h, door_tx, door_ty,
                     interior_scene=None, label="", roof_color=None,
                     wall_color=None, entry_tx=None, entry_ty=None):
        tiles = self._tiles_for_rect(tx, ty, w, h)
        self._check_tile(door_tx, door_ty)
        door = (door_tx, door_ty)
        if door not in tiles:
            raise SpritesceneError(
                "Door (%d, %d) must be inside building %r."
                % (door_tx, door_ty, building_id),
                code="bad_metadata",
            )
        trigger_id = "door:" + building_id
        element = self.add_element(
            building_id, "building", tiles, rect=(tx, ty, w, h),
            label=label if label != "" else building_id,
            obstacle=True, trigger_id=trigger_id, trigger_kind="door",
            target_scene=interior_scene, entry_tx=entry_tx, entry_ty=entry_ty,
            roof_color=roof_color, wall_color=wall_color,
            interior_scene=interior_scene, door_tiles=[door],
        )
        element.obstacle_tiles.discard(door)
        self.obstacles.discard(door)
        self.add_trigger(
            trigger_id, "door", [door],
            message="Enter " + (label if label != "" else building_id),
            target_scene=interior_scene,
            entry_tx=entry_tx, entry_ty=entry_ty,
        )
        return element

    def add_tree(self, element_id, tx, ty, label="Tree"):
        self._check_tile(tx, ty)
        return self.add_element(
            element_id, "tree", [(tx, ty)], rect=(tx, ty, 1, 1),
            label=label, obstacle=True,
        )

    def add_bush(self, element_id, tx, ty, label="Bush"):
        self._check_tile(tx, ty)
        return self.add_element(
            element_id, "bush", [(tx, ty)], rect=(tx, ty, 1, 1),
            label=label, obstacle=True,
        )

    def add_plant(self, element_id, tx, ty, label="Plant"):
        self._check_tile(tx, ty)
        return self.add_element(
            element_id, "plant", [(tx, ty)], rect=(tx, ty, 1, 1),
            label=label, obstacle=True,
        )

    def add_hedge_row(self, element_id, tx, ty, w, h, label="Hedge"):
        tiles = self._tiles_for_rect(tx, ty, w, h)
        return self.add_element(
            element_id, "hedge", tiles, rect=(tx, ty, w, h),
            label=label, obstacle=True,
        )

    def add_campfire(self, element_id, tx, ty, label="Campfire"):
        self._check_tile(tx, ty)
        trigger_id = "campfire:" + element_id
        element = self.add_element(
            element_id, "campfire", [(tx, ty)], rect=(tx, ty, 1, 1),
            label=label, obstacle=False, trigger_id=trigger_id,
            trigger_kind="campfire",
        )
        element.obstacle_tiles.discard((tx, ty))
        self.obstacles.discard((tx, ty))
        self.add_trigger(
            trigger_id, "campfire", [(tx, ty)],
            message="Warm by the campfire.",
            sound="ui.coin_pickup",
        )
        return element

    def add_water(self, element_id, tx, ty, w, h, label="Pond"):
        tiles = self._tiles_for_rect(tx, ty, w, h)
        for (x, y) in tiles:
            self.set_ground(x, y, "water")
        return self.add_element(
            element_id, "water", tiles, rect=(tx, ty, w, h),
            label=label, obstacle=True,
        )

    def add_road(self, element_id, tx, ty, w, h, label="Road"):
        tiles = self._tiles_for_rect(tx, ty, w, h)
        for (x, y) in tiles:
            self.set_ground(x, y, "road")
        return self.add_element(
            element_id, "road", tiles, rect=(tx, ty, w, h),
            label=label, obstacle=False,
        )

    def add_path(self, element_id, tx, ty, w, h, label="Path"):
        tiles = self._tiles_for_rect(tx, ty, w, h)
        for (x, y) in tiles:
            self.set_ground(x, y, "path")
        return self.add_element(
            element_id, "path", tiles, rect=(tx, ty, w, h),
            label=label, obstacle=False,
        )

    def add_quicksand(self, element_id, tx, ty, w, h, label="Quicksand"):
        tiles = self._tiles_for_rect(tx, ty, w, h)
        for (x, y) in tiles:
            self.set_ground(x, y, "quicksand")
        trigger_id = "quicksand:" + element_id
        element = self.add_element(
            element_id, "quicksand", tiles, rect=(tx, ty, w, h),
            label=label, obstacle=False, trigger_id=trigger_id,
            trigger_kind="quicksand",
        )
        self.add_trigger(
            trigger_id, "quicksand", tiles,
            message="Quicksand! Move out fast.",
            sound="weapon.explosion_small",
        )
        return element

    def add_rock_wall(self, element_id, tx, ty, w, h, label="Rock wall"):
        tiles = self._tiles_for_rect(tx, ty, w, h)
        return self.add_element(
            element_id, "rock_wall", tiles, rect=(tx, ty, w, h),
            label=label, obstacle=True,
        )

    def add_door(self, element_id, tx, ty, target_scene, entry_tx, entry_ty,
                 label="Door"):
        self._check_tile(tx, ty)
        trigger_id = "door:" + element_id
        element = self.add_element(
            element_id, "door", [(tx, ty)], rect=(tx, ty, 1, 1),
            label=label, obstacle=False, trigger_id=trigger_id,
            trigger_kind="door", target_scene=target_scene,
            entry_tx=entry_tx, entry_ty=entry_ty,
            door_tiles=[(tx, ty)],
        )
        self.add_trigger(
            trigger_id, "door", [(tx, ty)],
            message="Through the door.",
            target_scene=target_scene,
            entry_tx=entry_tx, entry_ty=entry_ty,
            sound="scifi.portal_open",
        )
        return element

    def add_fence(self, element_id, tx, ty, w, h, label="Fence"):
        tiles = self._tiles_for_rect(tx, ty, w, h)
        return self.add_element(
            element_id, "fence", tiles, rect=(tx, ty, w, h),
            label=label, obstacle=True,
        )

    def set_obstacle(self, tx, ty, obstacle=True):
        self._check_tile(tx, ty)
        _require_bool(obstacle, "obstacle")
        key = (tx, ty)
        if obstacle:
            self.obstacles.add(key)
        else:
            self.obstacles.discard(key)
        return key

    def set_obstacle_rect(self, tx, ty, w, h, obstacle=True):
        tiles = self._tiles_for_rect(tx, ty, w, h)
        for (x, y) in tiles:
            self.set_obstacle(x, y, obstacle)
        return tiles

    def set_obstacle_for_element(self, element_id, tiles=None, obstacle=True):
        if element_id not in self.elements:
            raise SpritesceneError(
                "No element %r in scene %r." % (element_id, self.name),
                code="bad_metadata",
            )
        element = self.elements[element_id]
        if tiles is None:
            tiles = list(element.tiles)
        element.set_obstacle(tiles, obstacle)
        for tile in tiles:
            key = _tile_key(tile[0], tile[1])
            if obstacle:
                self.obstacles.add(key)
            else:
                self.obstacles.discard(key)
        return list(element.obstacle_tiles)

    def clear_obstacle_for_element(self, element_id, tiles=None):
        return self.set_obstacle_for_element(
            element_id, tiles=tiles, obstacle=False,
        )

    def add_trigger(self, trigger_id, kind, tiles, handler=None,
                    message="", sound="", target_scene=None,
                    entry_tx=None, entry_ty=None, once=False):
        _require_str(trigger_id, "trigger_id")
        if trigger_id in self.triggers_by_id:
            trigger = self.triggers_by_id[trigger_id]
            trigger.handler = handler if handler is not None else trigger.handler
            if message != "":
                trigger.message = message
            if sound != "":
                trigger.sound = sound
            if target_scene is not None:
                trigger.target_scene = target_scene
            if entry_tx is not None:
                trigger.entry_tx = entry_tx
            if entry_ty is not None:
                trigger.entry_ty = entry_ty
            for tile in tiles:
                key = _tile_key(tile[0], tile[1])
                if key not in trigger.tiles:
                    trigger.tiles.append(key)
                self.triggers[key] = trigger_id
            return trigger
        trigger = Trigger(
            trigger_id, kind, tiles, handler=handler, message=message,
            sound=sound, target_scene=target_scene, entry_tx=entry_tx,
            entry_ty=entry_ty, once=once,
        )
        self.triggers_by_id[trigger_id] = trigger
        for tile in trigger.tiles:
            self.triggers[tile] = trigger_id
        return trigger

    def on_trigger(self, trigger_id, handler):
        if trigger_id not in self.triggers_by_id:
            raise SpritesceneError(
                "No trigger %r in scene %r. Add the trigger first."
                % (trigger_id, self.name),
                code="bad_metadata",
            )
        self.triggers_by_id[trigger_id].handler = handler
        return self.triggers_by_id[trigger_id]

    def set_trigger_for_element(self, element_id, tiles, trigger_id):
        if element_id not in self.elements:
            raise SpritesceneError(
                "No element %r in scene %r." % (element_id, self.name),
                code="bad_metadata",
            )
        element = self.elements[element_id]
        element.set_trigger(tiles, trigger_id)
        for tile in tiles:
            key = _tile_key(tile[0], tile[1])
            self.triggers[key] = trigger_id
            if trigger_id in self.triggers_by_id:
                trigger = self.triggers_by_id[trigger_id]
                if key not in trigger.tiles:
                    trigger.tiles.append(key)
        return element

    def clear_trigger(self, tiles):
        for tile in tiles:
            key = _tile_key(tile[0], tile[1])
            if key in self.triggers:
                tid = self.triggers[key]
                del self.triggers[key]
                if tid in self.triggers_by_id:
                    trigger = self.triggers_by_id[tid]
                    if key in trigger.tiles:
                        trigger.tiles.remove(key)

    def remove_trigger(self, trigger_id):
        if trigger_id in self.triggers_by_id:
            trigger = self.triggers_by_id[trigger_id]
            for tile in list(trigger.tiles):
                if tile in self.triggers and self.triggers[tile] == trigger_id:
                    del self.triggers[tile]
            del self.triggers_by_id[trigger_id]
            for element in self.elements.values():
                for tile in list(element.trigger_tiles.keys()):
                    if element.trigger_tiles[tile] == trigger_id:
                        del element.trigger_tiles[tile]
        return None

    def is_obstacle(self, tx, ty):
        if tx < 0 or tx >= self.cols or ty < 0 or ty >= self.rows:
            return True
        return (tx, ty) in self.obstacles

    def is_obstacle_at_px(self, x, y):
        tx = int(x // self.tile_size)
        ty = int(y // self.tile_size)
        return self.is_obstacle(tx, ty)

    def box_hits_obstacle(self, x, y, radius):
        left = int((x - radius) // self.tile_size)
        right = int((x + radius) // self.tile_size)
        top = int((y - radius) // self.tile_size)
        bottom = int((y + radius) // self.tile_size)
        for ty in range(top, bottom + 1):
            for tx in range(left, right + 1):
                if self.is_obstacle(tx, ty):
                    return True
        return False

    def trigger_at(self, tx, ty):
        return self.triggers.get((tx, ty), None)

    def trigger_at_px(self, x, y):
        tx = int(x // self.tile_size)
        ty = int(y // self.tile_size)
        tid = self.triggers.get((tx, ty), None)
        if tid is None:
            return None
        return self.triggers_by_id.get(tid, None)

    def triggers_for_box(self, x, y, radius):
        found = []
        seen = set()
        left = int((x - radius) // self.tile_size)
        right = int((x + radius) // self.tile_size)
        top = int((y - radius) // self.tile_size)
        bottom = int((y + radius) // self.tile_size)
        for ty in range(top, bottom + 1):
            for tx in range(left, right + 1):
                tid = self.triggers.get((tx, ty), None)
                if tid is not None and tid not in seen:
                    seen.add(tid)
                    trigger = self.triggers_by_id.get(tid, None)
                    if trigger is not None:
                        found.append(trigger)
        return found

    def to_dict(self):
        return {
            "name": self.name,
            "cols": self.cols,
            "rows": self.rows,
            "tile_size": self.tile_size,
            "default_ground": self.default_ground,
            "ground": list(self.ground),
            "elements": {k: v.to_dict() for k, v in self.elements.items()},
            "obstacles": sorted(list(self.obstacles)),
            "triggers": {k: v.to_dict() for k, v in self.triggers_by_id.items()},
            "is_interior": self.is_interior,
            "label": self.label,
        }

class Actor:
    """One character or NPC. Position is world pixels in its scene."""

    def __init__(self, actor_id, x, y, radius=16, scene_name="",
                 is_npc=False, label=""):
        self.id = _require_str(actor_id, "actor_id")
        self.x = _require_int(int(x), "x")
        self.y = _require_int(int(y), "y")
        self.radius = _require_positive_int(int(radius), "radius")
        self.scene_name = scene_name if type(scene_name) is str else ""
        self.is_npc = _require_bool(is_npc, "is_npc")
        self.label = label if type(label) is str else ""
        self.facing = "down"
        self.moving = False
        self.stamina = 100
        self.warmth = 0

    def to_dict(self):
        return {
            "id": self.id,
            "x": self.x,
            "y": self.y,
            "radius": self.radius,
            "scene_name": self.scene_name,
            "is_npc": self.is_npc,
            "label": self.label,
            "facing": self.facing,
            "moving": self.moving,
        }

class Spritescene:
    """Manager for scenes, actors, collision, and triggers."""

    def __init__(self):
        self.scenes = {}
        self.current_scene_name = ""
        self.actors = {}
        self.event_log = []
        self.last_event = None

    def add_scene(self, scene):
        if not isinstance(scene, Scene):
            raise SpritesceneError(
                "add_scene needs a Scene, got %r." % (scene,),
                code="bad_metadata",
            )
        self.scenes[scene.name] = scene
        if self.current_scene_name == "":
            self.current_scene_name = scene.name
        return scene

    def get_scene(self, name):
        _require_str(name, "name")
        if name not in self.scenes:
            raise SpritesceneError(
                "No scene %r. Scenes are %s."
                % (name, sorted(self.scenes.keys())),
                code="bad_metadata",
            )
        return self.scenes[name]

    def set_current(self, name):
        scene = self.get_scene(name)
        self.current_scene_name = scene.name
        return scene

    def current_scene(self):
        if self.current_scene_name == "":
            raise SpritesceneError(
                "No current scene. Add a scene first.",
                code="bad_metadata",
            )
        return self.scenes[self.current_scene_name]

    def add_actor(self, actor_id, x, y, radius=16, scene_name="",
                  is_npc=False, label=""):
        if scene_name == "":
            scene_name = self.current_scene_name
        if scene_name not in self.scenes:
            raise SpritesceneError(
                "Actor scene %r does not exist." % (scene_name,),
                code="bad_metadata",
            )
        actor = Actor(actor_id, x, y, radius=radius,
                      scene_name=scene_name, is_npc=is_npc, label=label)
        self.actors[actor_id] = actor
        return actor

    def get_actor(self, actor_id):
        _require_str(actor_id, "actor_id")
        if actor_id not in self.actors:
            raise SpritesceneError(
                "No actor %r." % (actor_id,),
                code="bad_metadata",
            )
        return self.actors[actor_id]

    def try_move(self, actor_id, dx, dy):
        actor = self.get_actor(actor_id)
        scene = self.get_scene(actor.scene_name)
        dx = int(dx)
        dy = int(dy)
        blocked_x = False
        blocked_y = False
        new_x = actor.x
        new_y = actor.y
        if dx != 0:
            test_x = actor.x + dx
            if scene.box_hits_obstacle(test_x, actor.y, actor.radius):
                blocked_x = True
            else:
                new_x = test_x
        if dy != 0:
            test_y = actor.y + dy
            if scene.box_hits_obstacle(new_x, test_y, actor.radius):
                blocked_y = True
            else:
                new_y = test_y
        actor.x = new_x
        actor.y = new_y
        actor.moving = (dx != 0 or dy != 0) and (new_x != actor.x or new_y != actor.y or True)
        if dx < 0:
            actor.facing = "left"
        elif dx > 0:
            actor.facing = "right"
        elif dy < 0:
            actor.facing = "up"
        elif dy > 0:
            actor.facing = "down"
        result = {
            "x": new_x,
            "y": new_y,
            "blocked_x": blocked_x,
            "blocked_y": blocked_y,
            "blocked": blocked_x or blocked_y,
            "scene": scene.name,
        }
        return result

    def move_actor(self, actor_id, dx, dy):
        return self.try_move(actor_id, dx, dy)

    def check_triggers(self, actor_id):
        actor = self.get_actor(actor_id)
        scene = self.get_scene(actor.scene_name)
        triggers = scene.triggers_for_box(actor.x, actor.y, actor.radius)
        events = []
        for trigger in triggers:
            if trigger.once and actor_id in trigger.fired_for:
                continue
            trigger.fired_for.add(actor_id)
            handler_result = None
            if trigger.handler is not None:
                try:
                    handler_result = trigger.handler(self, actor, trigger)
                except Exception as exc:
                    handler_result = "Trigger error: " + str(exc)
            event = {
                "actor_id": actor_id,
                "trigger_id": trigger.id,
                "kind": trigger.kind,
                "message": trigger.message,
                "sound": trigger.sound,
                "target_scene": trigger.target_scene,
                "entry_tx": trigger.entry_tx,
                "entry_ty": trigger.entry_ty,
                "handler_result": handler_result,
            }
            events.append(event)
            self.event_log.append(event)
            self.last_event = event
        return events

    def fire_trigger(self, actor_id, trigger_id):
        actor = self.get_actor(actor_id)
        scene = self.get_scene(actor.scene_name)
        if trigger_id not in scene.triggers_by_id:
            raise SpritesceneError(
                "No trigger %r in scene %r." % (trigger_id, scene.name),
                code="bad_metadata",
            )
        trigger = scene.triggers_by_id[trigger_id]
        if trigger.handler is not None:
            return trigger.handler(self, actor, trigger)
        return trigger.message

    def switch_scene(self, actor_id, target_scene, entry_tx=None, entry_ty=None):
        actor = self.get_actor(actor_id)
        scene = self.get_scene(target_scene)
        actor.scene_name = scene.name
        if entry_tx is not None and entry_ty is not None:
            cx, cy = scene.tile_center(entry_tx, entry_ty)
            actor.x = cx
            actor.y = cy
        else:
            actor.x = scene.tile_size // 2
            actor.y = scene.tile_size // 2
        return scene

    def switch_current_scene(self, target_scene, actor_id="player",
                             entry_tx=None, entry_ty=None):
        scene = self.switch_scene(actor_id, target_scene, entry_tx, entry_ty)
        self.set_current(target_scene)
        return scene

    def actor_ground(self, actor_id):
        actor = self.get_actor(actor_id)
        scene = self.get_scene(actor.scene_name)
        return scene.ground_at_px(actor.x, actor.y)

    def draw_scene(self, scene_name, camera_x, camera_y, view_w, view_h):
        scene = self.get_scene(scene_name)
        tile = scene.tile_size
        start_tx = int(camera_x // tile)
        start_ty = int(camera_y // tile)
        end_tx = int((camera_x + view_w) // tile) + 1
        end_ty = int((camera_y + view_h) // tile) + 1
        for ty in range(start_ty, end_ty + 1):
            for tx in range(start_tx, end_tx + 1):
                if tx < 0 or tx >= scene.cols or ty < 0 or ty >= scene.rows:
                    continue
                kind = scene.ground[ty][tx]
                fill = GROUND_COLORS.get(kind, GROUND_COLORS["grass"])
                if kind == "grass" and (tx + ty) % 2 == 0:
                    fill = GROUND_COLORS["grass_dark"]
                sx = tx * tile - camera_x
                sy = ty * tile - camera_y
                drawRect(sx, sy, tile, tile, fill=fill, align="topLeft")
                if kind == "path":
                    drawCircle(sx + tile // 2, sy + tile // 2, 3,
                               fill=rgb(150, 125, 80))
                if kind == "water":
                    drawLine(sx + 8, sy + tile // 2, sx + tile - 8, sy + tile // 2,
                             fill=rgb(160, 210, 255), lineWidth=2)
                if kind == "quicksand":
                    drawCircle(sx + tile // 2, sy + tile // 2, 14,
                               fill=None, border=rgb(160, 130, 60), borderWidth=2)
        elements = sorted(scene.elements.values(),
                          key=lambda e: (e.rect[1] if e.rect else 0, e.rect[0] if e.rect else 0))
        for element in elements:
            _draw_element(scene, element, camera_x, camera_y)
        if scene.is_interior:
            drawRect(0 - camera_x, 0 - camera_y,
                     scene.cols * tile, 8, fill=rgb(90, 60, 35), align="topLeft")
            drawRect(0 - camera_x, scene.rows * tile - 8 - camera_y,
                     scene.cols * tile, 8, fill=rgb(90, 60, 35), align="topLeft")
            drawRect(0 - camera_x, 0 - camera_y,
                     8, scene.rows * tile, fill=rgb(90, 60, 35), align="topLeft")
            drawRect(scene.cols * tile - 8 - camera_x, 0 - camera_y,
                     8, scene.rows * tile, fill=rgb(90, 60, 35), align="topLeft")

def _draw_element(scene, element, camera_x, camera_y):
    tile = scene.tile_size
    if element.rect is None:
        for (tx, ty) in element.tiles:
            sx = tx * tile - camera_x
            sy = ty * tile - camera_y
            _draw_single_tile(element.kind, sx, sy, tile, element)
        return
    tx, ty, w, h = element.rect
    left = tx * tile - camera_x
    top = ty * tile - camera_y
    width = w * tile
    height = h * tile
    if element.kind == "building":
        wall = element.wall_color if element.wall_color is not None else rgb(240, 230, 200)
        roof = element.roof_color if element.roof_color is not None else rgb(150, 60, 50)
        drawRect(left, top, width, height, fill=wall, border=rgb(80, 50, 30), borderWidth=3, align="topLeft")
        drawRect(left - 6, top - 10, width + 12, 22, fill=roof, border=rgb(70, 30, 25), borderWidth=2, align="topLeft")
        drawLabel(element.label, left + width // 2, top + 18, fill=rgb(60, 30, 20), size=13, bold=True)
        for (dtx, dty) in element.door_tiles:
            dsx = dtx * tile - camera_x
            dsy = dty * tile - camera_y
            drawRect(dsx + 12, dsy + tile - 28, tile - 24, 28, fill=rgb(110, 70, 35), border=rgb(60, 35, 15), borderWidth=2, align="topLeft")
            drawCircle(dsx + tile - 20, dsy + tile - 14, 3, fill=rgb(255, 220, 120))
        for (etx, ety) in element.tiles:
            if (etx, ety) in element.door_tiles:
                continue
            if ety == ty:
                wx = etx * tile - camera_x
                wy = ty * tile - camera_y
                drawRect(wx + 10, wy + 34, tile - 20, 18, fill=rgb(170, 220, 250), border=rgb(80, 80, 90), borderWidth=2, align="topLeft")
        return
    if element.kind == "tree":
        cx = left + width // 2
        cy = top + height // 2
        drawRect(cx - 6, cy + 6, 12, 22, fill=rgb(110, 70, 35), align="topLeft")
        drawCircle(cx, cy - 6, 26, fill=rgb(40, 110, 45))
        drawCircle(cx - 14, cy + 6, 18, fill=rgb(50, 130, 55))
        drawCircle(cx + 14, cy + 6, 18, fill=rgb(45, 120, 50))
        return
    if element.kind == "bush":
        cx = left + width // 2
        cy = top + height // 2
        drawCircle(cx, cy, 20, fill=rgb(50, 140, 60))
        drawCircle(cx - 12, cy + 6, 13, fill=rgb(70, 160, 75))
        drawCircle(cx + 12, cy + 6, 13, fill=rgb(60, 150, 68))
        return
    if element.kind == "plant":
        cx = left + width // 2
        cy = top + height // 2
        drawRect(cx - 14, cy + 6, 28, 18, fill=rgb(180, 90, 50), border=rgb(120, 50, 25), borderWidth=2, align="topLeft")
        drawCircle(cx, cy - 10, 14, fill=rgb(50, 140, 60))
        drawCircle(cx - 10, cy - 2, 10, fill=rgb(70, 160, 75))
        drawCircle(cx + 10, cy - 2, 10, fill=rgb(60, 150, 68))
        return
    if element.kind == "hedge":
        drawRect(left, top + 12, width, height - 24, fill=rgb(45, 120, 50), border=rgb(25, 80, 30), borderWidth=2, align="topLeft")
        for i in range(w * 2):
            hx = left + 10 + i * (tile // 2)
            drawCircle(hx, top + height // 2, 6, fill=rgb(70, 160, 75))
        return
    if element.kind == "campfire":
        cx = left + width // 2
        cy = top + height // 2
        drawCircle(cx, cy + 10, 24, fill=None, border=rgb(120, 120, 125), borderWidth=4)
        drawLine(cx - 18, cy + 6, cx + 18, cy + 14, fill=rgb(110, 70, 35), lineWidth=6)
        drawLine(cx + 18, cy + 6, cx - 18, cy + 14, fill=rgb(90, 55, 25), lineWidth=6)
        drawCircle(cx, cy - 4, 12, fill=rgb(255, 140, 30))
        drawCircle(cx, cy - 8, 7, fill=rgb(255, 220, 80))
        drawLabel(element.label, cx, cy + 32, fill=rgb(255, 220, 150), size=11, bold=True)
        return
    if element.kind == "water":
        drawRect(left, top, width, height, fill=rgb(52, 120, 200), align="topLeft")
        drawLine(left + 8, top + height // 2, left + width - 8, top + height // 2,
                 fill=rgb(160, 210, 255), lineWidth=2)
        return
    if element.kind == "road":
        drawRect(left, top, width, height, fill=rgb(70, 70, 76), align="topLeft")
        if width >= height:
            for x in range(int(left + 8), int(left + width - 8), 28):
                drawRect(x, top + height // 2 - 2, 14, 4, fill=rgb(220, 200, 60), align="topLeft")
        else:
            for y in range(int(top + 8), int(top + height - 8), 28):
                drawRect(left + width // 2 - 2, y, 4, 14, fill=rgb(220, 200, 60), align="topLeft")
        return
    if element.kind == "path":
        drawRect(left, top, width, height, fill=rgb(196, 164, 110), align="topLeft")
        return
    if element.kind == "quicksand":
        drawRect(left, top, width, height, fill=rgb(210, 180, 90), border=rgb(160, 130, 60), borderWidth=2, align="topLeft")
        drawCircle(left + width // 2, top + height // 2, 18, fill=None, border=rgb(160, 130, 60), borderWidth=2)
        drawCircle(left + width // 2, top + height // 2, 9, fill=None, border=rgb(140, 110, 50), borderWidth=2)
        drawLabel("Quicksand", left + width // 2, top + height // 2 + 30, fill=rgb(90, 70, 30), size=11, bold=True)
        return
    if element.kind == "rock_wall":
        drawRect(left, top, width, height, fill=rgb(125, 125, 132), border=rgb(70, 70, 78), borderWidth=3, align="topLeft")
        for x in range(int(left), int(left + width), tile):
            drawLine(x, top, x, top + height, fill=rgb(90, 90, 98), lineWidth=2)
        for y in range(int(top), int(top + height), tile // 2):
            drawLine(left, y, left + width, y, fill=rgb(90, 90, 98), lineWidth=1)
        return
    if element.kind == "door":
        drawRect(left + 12, top + 10, width - 24, height - 20, fill=rgb(110, 70, 35), border=rgb(60, 35, 15), borderWidth=2, align="topLeft")
        drawCircle(left + width - 20, top + height // 2, 3, fill=rgb(255, 220, 120))
        return
    if element.kind == "fence":
        drawRect(left, top + height // 2 - 6, width, 12, fill=rgb(140, 95, 55), border=rgb(90, 60, 30), borderWidth=2, align="topLeft")
        for x in range(int(left), int(left + width), 22):
            drawRect(x, top + 8, 6, height - 16, fill=rgb(120, 80, 45), align="topLeft")
        return
    if element.kind == "flower":
        cx = left + width // 2
        cy = top + height // 2
        drawCircle(cx, cy, 6, fill=rgb(255, 120, 180))
        drawCircle(cx - 8, cy, 4, fill=rgb(255, 200, 80))
        drawCircle(cx + 8, cy, 4, fill=rgb(255, 200, 80))
        return
    if element.kind == "rock":
        cx = left + width // 2
        cy = top + height // 2
        drawCircle(cx, cy, 18, fill=rgb(130, 130, 135), border=rgb(80, 80, 88), borderWidth=2)
        return
    drawRect(left, top, width, height, fill=rgb(200, 200, 200), align="topLeft")

def _draw_single_tile(kind, sx, sy, tile, element):
    if tile == "road" or tile == "path" or kind == "road" or kind == "path":
        drawRect(sx, sy, 70, 70, fill="tan", border="saddlebrown", borderWidth=2)
        drawRect(sx + 4, sy + 4, 62, 62, fill="#D2B48C", border=None)
        return
    if kind == "tree":
        drawRect(sx + tile // 2 - 6, sy + tile // 2 + 6, 12, 22, fill=rgb(110, 70, 35), align="topLeft")
        drawCircle(sx + tile // 2, sy + tile // 2 - 6, 26, fill=rgb(40, 110, 45))
        return
    if kind == "bush":
        drawCircle(sx + tile // 2, sy + tile // 2, 20, fill=rgb(50, 140, 60))
        return
    if kind == "campfire":
        drawCircle(sx + tile // 2, sy + tile // 2, 12, fill=rgb(255, 140, 30))
        return
    drawRect(sx, sy, tile, tile, fill=rgb(200, 200, 200), align="topLeft")
def draw_scene(world, scene_name, camera_x, camera_y, view_w, view_h):
    """Draw one scene from a Spritescene manager."""
    if not isinstance(world, Spritescene):
        raise SpritesceneError(
            "draw_scene needs a Spritescene, got %r." % (world,),
            code="bad_metadata",
        )
    return world.draw_scene(scene_name, camera_x, camera_y, view_w, view_h)

