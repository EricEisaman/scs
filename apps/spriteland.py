"""SCS app: spriteland. Village plus interiors with spritescene.

Showcases three extensions together: spritescene for tile worlds,
obstacles, and triggers, spritesheet for the player and NPC animation,
and proc_audio for footsteps, doors, campfires, and quicksand.

World: an outdoor village scene plus two interior scenes, a house and
a shop. Doors are triggers. Stepping on a door switches scenes.
Campfires warm the player. Quicksand drains stamina. Rock walls,
buildings, trees, bushes, and hedges block movement. Water blocks
movement. Roads and paths are open ground.

Animations change only on key or click. No autoswitch.

There are no timeouts. Movement is driven by onStep. Triggers fire
from onStep after a move. Three sheet URLs, one shared load path, one audio path.
On load failure the canvas shows the error and stops.
"""

from scs import *
from browser import window, document, aio
import extensions.spritesheet as spritesheet_ext
import extensions.spritescene as spritescene_ext
try:
    import extensions.pathfinding_2d as pathfinding_ext
    HAS_PATHFINDING = True
except Exception:
    HAS_PATHFINDING = False
    pathfinding_ext = None

try:
    import extensions.proc_audio as pa
    HAS_PROC_AUDIO = True
except Exception:
    HAS_PROC_AUDIO = False
    pa = None

WINDOW = window
DOCUMENT = WINDOW.document

APP_WIDTH = 1050
APP_HEIGHT = 700
EXAMPLE_URL = "apps/assets/charizard-spritesheet.png"
CHARIZARD_URL = "apps/assets/charizard-spritesheet.png"
PIKACHU_URL = "apps/assets/pikachu-spritesheet.png"
JIGGLYPUFF_URL = "apps/assets/jigglypuff-spritesheet.png"
NPC_URLS = {"npc_1": PIKACHU_URL, "npc_2": JIGGLYPUFF_URL}
BASE_FRAME = 32
CHARACTER_SCALES = {"player": 3.0, "npc_1": 3.0, "npc_2": 3.0}
CHARACTER_VISUAL_OFFSETS = {"player": (0, 0), "npc_1": (0, 0), "npc_2": (0, 0)}
TILE = 70
PLAYER_SPEED = 4
PLAYER_RADIUS = 16
NPC_SPEED = 2
DISPLAY_SCALE = 3.0

VILLAGE_COLS = 30
VILLAGE_ROWS = 20
HOUSE_COLS = 15
HOUSE_ROWS = 10

# --- Scene layout config, string based, near top ---
# One char per tile, one string per row. Edit these strings to move elements.
# Legend: . grass or floor, = road, : path, H house, S shop, W water, Q quicksand,
# C campfire, T tree, B bush, F fence, E hedge, # rock wall or furniture, P plant, D door.
SCENE_LAYOUTS = {
    "village": [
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
    ],
    "house_inside": [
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
    ],
    "shop_inside": [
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
    ],
}
SCENE_DOORS = {
    "village": {(6, 7): ("house_inside", 7, 8), (20, 7): ("shop_inside", 7, 8)},
    "house_inside": {(7, 9): ("village", 6, 8)},
    "shop_inside": {(7, 9): ("village", 20, 8)},
}
SCENE_META = {
    "village": {"label": "Village", "ground": "grass", "is_interior": False, "interior_of": None},
    "house_inside": {"label": "House Inside", "ground": "floor_wood", "is_interior": True, "interior_of": "house"},
    "shop_inside": {"label": "Shop Inside", "ground": "floor_stone", "is_interior": True, "interior_of": "shop"},
}
# --- Scene style config, near top ---
# Ground colors are applied to spritescene GROUND_COLORS. Building wall and roof
# are applied to each building element wall_color and roof_color. HUD and character
# colors are used by spriteland drawing.
SCENE_STYLES = {
    "ground": {
        "grass": rgb(120, 180, 90),
        "grass_dark": rgb(110, 170, 80),
        "road": rgb(70, 70, 76),
        "path": rgb(196, 164, 110),
        "water": rgb(52, 120, 200),
        "quicksand": rgb(210, 180, 90),
        "floor_wood": rgb(180, 140, 90),
        "floor_stone": rgb(140, 140, 145),
    },
    "building": {"wall": rgb(240, 230, 200), "roof": rgb(150, 60, 50), "door": rgb(110, 70, 35)},
    "tree": {"trunk": rgb(110, 70, 35), "leaves": rgb(40, 110, 45)},
    "bush": {"fill": rgb(50, 140, 60)},
    "hedge": {"fill": rgb(45, 120, 50)},
    "campfire": {"ring": rgb(120, 120, 125), "flame": rgb(255, 140, 30)},
    "quicksand": {"fill": rgb(210, 180, 90), "border": rgb(160, 130, 60)},
    "hud": {"background": rgb(18, 22, 28), "message": rgb(255, 255, 255), "move_target": rgb(255, 215, 94), "status": rgb(174, 184, 198)},
    "character": {"label": rgb(255, 255, 255), "shadow": rgb(0, 0, 0)},
}
TRIGGER_COOLDOWNS = {"quicksand": 25, "campfire": 25}
QUICKSAND_DRAIN = 12
QUICKSAND_COOLDOWN_TICKS = 25
CAMPFIRE_HEAL = 10

def _clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value

def _point_in(x, y, rect):
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh

def _split_lines(text, width):
    words = text.split(" ")
    lines = []
    current = ""
    for word in words:
        if len(current) + len(word) + 1 <= width:
            if current == "":
                current = word
            else:
                current = current + " " + word
        else:
            lines.append(current)
            current = word
    if current != "":
        lines.append(current)
    return lines

def _walk_name_for(dx, dy):
    if dy < 0:
        return "walk_up"
    if dy > 0:
        return "walk_down"
    if dx < 0:
        return "walk_left"
    if dx > 0:
        return "walk_right"
    return None

def _set_walk(app, sprite, name):
    if app.sheet is None or sprite is None:
        return
    if name not in app.sheet.animation_names:
        return
    if sprite.animation_name != name:
        sprite.play(name)
        try:
            sprite.jump_to_position(0)
        except Exception:
            pass
    if not sprite.playing:
        sprite.resume()

def _stand(app, sprite):
    if sprite is None:
        return
    if sprite.playing:
        sprite.pause()
    try:
        sprite.jump_to_position(0)
    except Exception:
        pass


def _set_move_path(app, world_x, world_y):
    app.moveTarget = (world_x, world_y)
    app.movePath = []
    if not HAS_PATHFINDING:
        return
    try:
        scene = app.world.current_scene()
        player = app.world.get_actor("player")
        start = (int(player.x // TILE), int(player.y // TILE))
        goal = (int(world_x // TILE), int(world_y // TILE))
        if start == goal:
            return
        grid = pathfinding_ext.from_spritescene(scene)
        if grid.is_blocked(goal):
            app.message = "Blocked."
            app.moveTarget = None
            app.movePath = []
            return
        result = grid.find_path(start, goal)
        if not result.found:
            app.message = "No path. Blocked."
            app.moveTarget = None
            app.movePath = []
            return
        centers = grid.path_centers(result.path[1:])
        centers.append((world_x, world_y))
        app.movePath = centers
        app.moveTarget = (world_x, world_y)
    except Exception as exc:
        _debug("[spriteland] pathfinding failed: " + str(exc))
        app.movePath = []
        app.moveTarget = (world_x, world_y)


def _trigger_ready(app, actor_id, kind):
    cooldown = TRIGGER_COOLDOWNS.get(kind, 25)
    last = app.triggerLastTick.get((actor_id, kind), -1000000)
    if app.tick - last < cooldown:
        return False
    app.triggerLastTick[(actor_id, kind)] = app.tick
    return True

def _rects_for_char(grid, ch, extra=None):
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    extra = extra or set()
    seen = set()
    rects = []
    for ty in range(rows):
        for tx in range(cols):
            cell = grid[ty][tx]
            if cell != ch and cell not in extra:
                continue
            if (tx, ty) in seen:
                continue
            if cell != ch:
                continue
            w = 0
            while tx + w < cols and (grid[ty][tx + w] == ch or grid[ty][tx + w] in extra) and (tx + w, ty) not in seen:
                w += 1
            h = 1
            while ty + h < rows:
                ok = True
                for dx in range(w):
                    c = grid[ty + h][tx + dx]
                    if c != ch and c not in extra:
                        ok = False
                        break
                    if (tx + dx, ty + h) in seen:
                        ok = False
                        break
                if not ok:
                    break
                h += 1
            for dy in range(h):
                for dx in range(w):
                    seen.add((tx + dx, ty + dy))
            rects.append((tx, ty, w, h))
    return rects

def _apply_scene_styles(world):
    try:
        for name, color in SCENE_STYLES["ground"].items():
            spritescene_ext.GROUND_COLORS[name] = color
    except Exception:
        pass
    for scene_name in SCENE_LAYOUTS:
        try:
            scene = world.get_scene(scene_name)
        except Exception:
            continue
        for element in scene.elements.values():
            if element.kind == "building":
                try:
                    element.wall_color = SCENE_STYLES["building"]["wall"]
                    element.roof_color = SCENE_STYLES["building"]["roof"]
                except Exception:
                    pass

def _build_scene_from_layout(world, scene_name):
    layout = SCENE_LAYOUTS[scene_name]
    meta = SCENE_META[scene_name]
    cols = len(layout[0])
    rows = len(layout)
    for row in layout:
        if len(row) != cols:
            raise ValueError("Layout row length mismatch in " + scene_name)
    scene = spritescene_ext.Scene(scene_name, cols, rows, tile_size=TILE, ground=meta["ground"])
    scene.label = meta["label"]
    scene.is_interior = meta["is_interior"]
    scene.interior_of = meta["interior_of"]
    scene.fill_ground(meta["ground"])
    grid = layout
    for ch, is_house in [("H", True), ("S", False)]:
        for (tx, ty, w, h) in _rects_for_char(grid, ch, extra={"D"}):
            door_tx = None
            door_ty = None
            target = None
            entry_tx = None
            entry_ty = None
            for dy in range(h):
                for dx in range(w):
                    cx = tx + dx
                    cy = ty + dy
                    if grid[cy][cx] == "D" and (cx, cy) in SCENE_DOORS.get(scene_name, {}):
                        door_tx = cx
                        door_ty = cy
                        target, entry_tx, entry_ty = SCENE_DOORS[scene_name][(cx, cy)]
            if scene_name != "village":
                continue
            if door_tx is None:
                continue
            if is_house:
                eid = "house"
                label = "House"
            else:
                eid = "shop"
                label = "Shop"
            scene.add_building(eid, tx, ty, w, h, door_tx=door_tx, door_ty=door_ty, interior_scene=target, label=label, entry_tx=entry_tx, entry_ty=entry_ty)
    for (tx, ty, w, h) in _rects_for_char(grid, "="):
        scene.add_road("road_%d_%d" % (tx, ty), tx, ty, w, h, label="Road")
    for (tx, ty, w, h) in _rects_for_char(grid, ":"):
        scene.add_path("path_%d_%d" % (tx, ty), tx, ty, w, h, label="Path")
    for (tx, ty, w, h) in _rects_for_char(grid, "W"):
        scene.add_water("water_%d_%d" % (tx, ty), tx, ty, w, h, label="Water")
    for (tx, ty, w, h) in _rects_for_char(grid, "Q"):
        scene.add_quicksand("quicksand_%d_%d" % (tx, ty), tx, ty, w, h, label="Quicksand")
    for (tx, ty, w, h) in _rects_for_char(grid, "C"):
        scene.add_campfire("campfire_%d_%d" % (tx, ty), tx, ty, label="Campfire")
    for (tx, ty, w, h) in _rects_for_char(grid, "T"):
        scene.add_tree("tree_%d_%d" % (tx, ty), tx, ty, label="Tree")
    for (tx, ty, w, h) in _rects_for_char(grid, "B"):
        scene.add_bush("bush_%d_%d" % (tx, ty), tx, ty, label="Bush")
    for (tx, ty, w, h) in _rects_for_char(grid, "F"):
        scene.add_fence("fence_%d_%d" % (tx, ty), tx, ty, w, h, label="Fence")
    for (tx, ty, w, h) in _rects_for_char(grid, "E"):
        scene.add_hedge_row("hedge_%d_%d" % (tx, ty), tx, ty, w, h, label="Hedge")
    for (tx, ty, w, h) in _rects_for_char(grid, "#"):
        scene.add_rock_wall("wall_%d_%d" % (tx, ty), tx, ty, w, h, label="Rock wall")
    for (tx, ty, w, h) in _rects_for_char(grid, "P"):
        scene.add_plant("plant_%d_%d" % (tx, ty), tx, ty, label="Plant")
    if scene_name != "village":
        for (tx, ty, w, h) in _rects_for_char(grid, "D"):
            if (tx, ty) not in SCENE_DOORS.get(scene_name, {}):
                continue
            target, entry_tx, entry_ty = SCENE_DOORS[scene_name][(tx, ty)]
            if scene_name == "house_inside":
                eid = "house_exit"
                label = "Exit"
            elif scene_name == "shop_inside":
                eid = "shop_exit"
                label = "Exit"
            else:
                eid = "door_%d_%d" % (tx, ty)
                label = "Door"
            scene.add_door(eid, tx, ty, target_scene=target, entry_tx=entry_tx, entry_ty=entry_ty, label=label)
    world.add_scene(scene)
    return scene

def _build_world(app):
    world = spritescene_ext.Spritescene()
    village = _build_scene_from_layout(world, "village")
    house = _build_scene_from_layout(world, "house_inside")
    shop = _build_scene_from_layout(world, "shop_inside")
    world.set_current("village")
    world.add_actor("player", 1050, 665, radius=PLAYER_RADIUS, scene_name="village", is_npc=False, label="Charizard")
    world.add_actor("npc_1", 800, 800, radius=PLAYER_RADIUS, scene_name="village", is_npc=True, label="Pikachu")
    world.add_actor("npc_2", 1500, 600, radius=PLAYER_RADIUS, scene_name="village", is_npc=True, label="Jigglypuff")
    def on_house_door(manager, actor, trigger):
        if actor.id != "player":
            return "NPC reached the house door."
        app.moveTarget = None
        manager.switch_current_scene("house_inside", actor_id="player", entry_tx=7, entry_ty=8)
        app.cameraX = 0
        app.cameraY = 0
        app.message = "Entered the house. Step on the exit door to leave."
        return app.message
    def on_shop_door(manager, actor, trigger):
        if actor.id != "player":
            return "NPC reached the shop door."
        app.moveTarget = None
        manager.switch_current_scene("shop_inside", actor_id="player", entry_tx=7, entry_ty=8)
        app.cameraX = 0
        app.cameraY = 0
        app.message = "Entered the shop. Step on the exit door to leave."
        return app.message
    def on_house_exit(manager, actor, trigger):
        if actor.id != "player":
            return "NPC left the house."
        app.moveTarget = None
        manager.switch_current_scene("village", actor_id="player", entry_tx=6, entry_ty=8)
        app.message = "Back in the village."
        return app.message
    def on_shop_exit(manager, actor, trigger):
        if actor.id != "player":
            return "NPC left the shop."
        app.moveTarget = None
        manager.switch_current_scene("village", actor_id="player", entry_tx=20, entry_ty=8)
        app.message = "Back in the village."
        return app.message
    def on_campfire(manager, actor, trigger):
        if not _trigger_ready(app, actor.id, "campfire"):
            return "throttled"
        actor.warmth = 100
        actor.stamina = _clamp(actor.stamina + CAMPFIRE_HEAL, 0, 100)
        if actor.id != "player":
            return "NPC warmed by the fire."
        app.message = "Warm by the campfire. Stamina restored."
        return app.message
    def on_quicksand(manager, actor, trigger):
        if not _trigger_ready(app, actor.id, "quicksand"):
            return "throttled"
        actor.stamina = _clamp(actor.stamina - QUICKSAND_DRAIN, 0, 100)
        if actor.stamina <= 0:
            actor.x = 10 * TILE + TILE // 2
            actor.y = 10 * TILE + TILE // 2
            actor.stamina = 50
            if actor.id == "player":
                app.moveTarget = None
                app.message = "Quicksand pulled you out. You escaped to the road."
                return app.message
            return "NPC escaped quicksand."
        if actor.id != "player":
            return "NPC in quicksand. Stamina " + str(int(actor.stamina))
        app.message = "Quicksand! Stamina " + str(int(actor.stamina)) + ". Move out fast."
        return app.message
    for tid in list(village.triggers_by_id.keys()):
        if tid.startswith("door:"):
            if tid == "door:house":
                village.on_trigger(tid, on_house_door)
            elif tid == "door:shop":
                village.on_trigger(tid, on_shop_door)
        elif tid.startswith("campfire:"):
            village.on_trigger(tid, on_campfire)
        elif tid.startswith("quicksand:"):
            village.on_trigger(tid, on_quicksand)
    for scene_obj, exit_handler in [(house, on_house_exit), (shop, on_shop_exit)]:
        for tid in list(scene_obj.triggers_by_id.keys()):
            if tid.startswith("door:"):
                scene_obj.on_trigger(tid, exit_handler)
            elif tid.startswith("campfire:"):
                scene_obj.on_trigger(tid, on_campfire)
    _apply_scene_styles(world)
    app.world = world
    app.sceneName = "village"
    return world

async def _load_one_sheet(url, name, file_name):
    sheet_w, sheet_h = await spritesheet_ext.measure_url(url)
    frame_w = sheet_w // 3
    frame_h = sheet_h // 4
    if frame_w <= 0 or frame_h <= 0:
        raise ValueError("Sheet size " + str(sheet_w) + "x" + str(sheet_h) + " does not fit 3x4.")
    sheet = await spritesheet_ext.Spritesheet.from_url(
        url,
        cols=3, rows=4,
        frame_width=frame_w, frame_height=frame_h,
        margin=0, spacing=0, origin_x=0, origin_y=0,
        animations={
            "walk_down": {"frames": [6, 7, 8], "fps": 12, "loop": True, "pingpong": False},
            "walk_up": {"frames": [0, 1, 2], "fps": 12, "loop": True, "pingpong": False},
            "walk_left": {"frames": [9, 10, 11], "fps": 12, "loop": True, "pingpong": False},
            "walk_right": {"frames": [3, 4, 5], "fps": 12, "loop": True, "pingpong": False},
        },
        transparent_color=None, transparent_tolerance=0,
        transparent_mode="none",
        name=name,
        source_url=url,
        source_kind="example",
        source_file_name=file_name,
    )
    return sheet, sheet_w, sheet_h

async def _load_sheet(app):
    app.labErrors = []
    app.labStatus = "Loading sheet from " + EXAMPLE_URL
    app.loading = True
    try:
        sheet, sheet_w, sheet_h = await _load_one_sheet(EXAMPLE_URL, "charizard", "charizard-spritesheet.png")
    except Exception as exc:
        app.labErrors = [str(exc) + " Tried: " + EXAMPLE_URL]
        app.labStatus = "Sheet failed to load."
        app.loading = False
        return
    app.sheet = sheet
    app.npcSheets = {}
    app.displayScales = {}
    app.displayScales["player"] = CHARACTER_SCALES["player"]
    first = "walk_down"
    app.sprite = spritesheet_ext.Sprite(sheet, first, app.stepsPerSecond)
    try:
        app.sprite.pause()
        app.sprite.jump_to_position(0)
    except Exception:
        pass
    app.npcSprites = {}
    for npc_id in ["npc_1", "npc_2"]:
        url = NPC_URLS[npc_id]
        name = "pikachu" if npc_id == "npc_1" else "jigglypuff"
        file_name = "pikachu-spritesheet.png" if npc_id == "npc_1" else "jigglypuff-spritesheet.png"
        try:
            npc_sheet, npc_w, npc_h = await _load_one_sheet(url, name, file_name)
        except Exception as exc:
            app.labErrors = [str(exc) + " Tried: " + url]
            app.labStatus = "Sheet failed to load."
            app.loading = False
            return
        app.npcSheets[npc_id] = npc_sheet
        app.displayScales[npc_id] = CHARACTER_SCALES[npc_id]
        sprite = spritesheet_ext.Sprite(npc_sheet, first, app.stepsPerSecond)
        try:
            sprite.pause()
            sprite.jump_to_position(0)
        except Exception:
            pass
        app.npcSprites[npc_id] = sprite
    app.loading = False
    app.labStatus = "Sheets loaded. Charizard " + str(sheet_w) + "x" + str(sheet_h) + "."

def _play_sound(app, preset, seed=1):
    if not HAS_PROC_AUDIO:
        return
    if app.muted:
        return
    if app.sfx is None:
        return
    try:
        app.sfx.play(preset, seed=seed)
    except Exception as exc:
        msg = ""
        try:
            msg = exc.message
        except Exception:
            msg = ""
        if not msg:
            try:
                if exc.args:
                    msg = str(exc.args[0])
            except Exception:
                msg = ""
        if not msg:
            msg = str(exc)
        try:
            WINDOW.console.log("AUDIO ERR detail", exc)
            WINDOW.console.log("AUDIO ERR msg", msg)
            try:
                WINDOW.console.log("AUDIO ERR stack", exc.stack)
            except Exception:
                pass
        except Exception:
            pass
        try:
            WINDOW.console.log("AUDIO ERR", msg)
        except Exception:
            pass

def _play_footstep(app):
    if not HAS_PROC_AUDIO:
        return
    if app.muted:
        return
    if app.sfx is None:
        return
    ground = app.world.actor_ground("player")
    if ground in ("road", "path", "floor_stone", "floor_wood"):
        surface = "stone"
    else:
        surface = "grass"
    foot = "left" if ((app.stepCount // 8) % 2 == 0) else "right"
    try:
        if hasattr(app.sfx, "play_footstep"):
            app.sfx.play_footstep(surface, seed=app.stepCount, speed=1.0, foot=foot)
        else:
            _play_sound(app, "character.footstep_" + surface, seed=app.stepCount)
    except Exception as exc:
        try:
            WINDOW.console.log("FOOTSTEP ERR", str(exc))
        except Exception:
            pass

def set_shadow(app, show):
    app.showShadow = bool(show)

def _draw_shadow(app, feet_x, feet_y, sprite_w):
    if not getattr(app, "showShadow", True):
        return
    drawOval(feet_x, feet_y + 4, sprite_w * 0.7, sprite_w * 0.25, fill="black", opacity=25)

def onAppStart(app):
    def _debug(msg):
        try:
            window.console.log(msg)
            return
        except Exception:
            pass
        try:
            print(msg)
        except Exception:
            pass
    _debug("[spriteland] onAppStart enter " + EXAMPLE_URL)
    app.width = APP_WIDTH
    app.height = APP_HEIGHT
    app.background = rgb(18, 22, 28)
    app.stepsPerSecond = 50
    app.tick = 0
    app.stepCount = 0
    app.playerX = 1050
    app.playerY = 665
    app.cameraX = 525
    app.cameraY = 315
    app.heldKeys = set()
    app.moveTarget = None
    app.movePath = []
    app.sheet = None
    app.sprite = None
    app.npcSprites = {}
    app.npcSheets = {}
    app.displayScales = {}
    app.loading = False
    app.labStatus = "Loading sheet."
    app.labErrors = []
    app.message = "Press H for help."
    app.muted = False
    app.showShadow = True
    app.showHelp = False
    app.showPath = True
    app.showTarget = True
    app.sceneName = "village"
    app.npcDirs = {"npc_1": (1, 0), "npc_2": (-1, 0)}
    app.npcSteps = {"npc_1": 0, "npc_2": 0}
    app.audio = None
    app.sfx = None
    if HAS_PROC_AUDIO:
        try:
            app.sfx = pa.sfx
            app.sfx.init(quality="high", seed=90210, master_db=-4)
            app.audio = app.sfx._get_engine()
        except Exception as exc:
            _debug("[spriteland] audio init failed: " + str(exc))
            app.audio = None
            app.sfx = None
    _build_world(app)
    try:
        aio.run(_load_sheet(app))
    except Exception as exc:
        app.labErrors = ["onAppStart aio.run failed: " + str(exc)]
        app.labStatus = "onAppStart aio.run failed"
        _debug("[spriteland] onAppStart aio.run failed: " + str(exc))
    _debug("[spriteland] onAppStart done sheet=" + str(app.sheet is not None))

def onKeyHold(app, keys):
    app.heldKeys = set(keys)

def onKeyRelease(app, key):
    try:
        k = str(key).lower() if isinstance(key, str) else key
        app.heldKeys.discard(key)
        app.heldKeys.discard(k)
    except Exception:
        pass

def onKeyPress(app, key):
    if app.sfx is not None:
        try:
            app.sfx.resume()
        except Exception:
            pass
    k = str(key).lower() if isinstance(key, str) else ""
    if k == "h":
        app.showHelp = not app.showHelp
        return
    if k == "p":
        app.showPath = not getattr(app, "showPath", True)
        app.message = "Path shown." if app.showPath else "Path hidden."
        return
    if k == "t":
        app.showTarget = not getattr(app, "showTarget", True)
        app.message = "Target shown." if app.showTarget else "Target hidden."
        return
    if k == "m":
        app.muted = not app.muted
        app.message = "Muted." if app.muted else "Sound on."
        return
    if k == "o" or k == "0":
        set_shadow(app, not app.showShadow)
        app.message = "Shadow on." if app.showShadow else "Shadow off. Use set_shadow(app, True) to show it."
        return
    if k == "r":
        app.moveTarget = None
        try:
            app.world.switch_current_scene("village", actor_id="player", entry_tx=15, entry_ty=9)
        except Exception:
            pass
        app.message = "Reset to the village road."
        return
    if k == " ":
        if app.sprite is not None:
            if app.sprite.playing:
                app.sprite.pause()
            else:
                app.sprite.resume()
        return

def onStep(app):
    app.tick += 1
    if app.world is None:
        return
    dx = 0
    dy = 0
    held = app.heldKeys
    if "left" in held or "a" in held:
        dx -= 1
    if "right" in held or "d" in held:
        dx += 1
    if "up" in held or "w" in held:
        dy -= 1
    if "down" in held or "s" in held:
        dy += 1
    was_moving = getattr(app, "_wasMoving", False)
    moved = False
    if dx != 0 or dy != 0:
        app.moveTarget = None
        app.movePath = []
        step = PLAYER_SPEED
        if dx != 0 and dy != 0:
            step = 3
        result = app.world.try_move("player", dx * step, dy * step)
        player = app.world.get_actor("player")
        app.playerX = player.x
        app.playerY = player.y
        if result["x"] != player.x or result["y"] != player.y:
            moved = True
        if not result["blocked"]:
            moved = True
        name = _walk_name_for(dx, dy)
        if name is not None:
            _set_walk(app, app.sprite, name)
        app._wasMoving = True
        app.stepCount += 1
        if app.stepCount % 8 == 0:
            _play_footstep(app)
    elif app.moveTarget is not None:
        if getattr(app, "movePath", None) and len(app.movePath) > 0:
            target_x, target_y = app.movePath[0]
        else:
            target_x, target_y = app.moveTarget
        player = app.world.get_actor("player")
        diff_x = target_x - player.x
        diff_y = target_y - player.y
        dist = (diff_x * diff_x + diff_y * diff_y) ** 0.5
        if dist <= PLAYER_SPEED:
            result = app.world.try_move("player", diff_x, diff_y)
            player = app.world.get_actor("player")
            app.playerX = player.x
            app.playerY = player.y
            if getattr(app, "movePath", None) and len(app.movePath) > 0:
                app.movePath.pop(0)
                if len(app.movePath) == 0:
                    app.moveTarget = None
                    if was_moving:
                        _stand(app, app.sprite)
                        app._wasMoving = False
            else:
                app.moveTarget = None
                if was_moving:
                    _stand(app, app.sprite)
                    app._wasMoving = False
        else:
            step_x = int(diff_x / dist * PLAYER_SPEED)
            step_y = int(diff_y / dist * PLAYER_SPEED)
            result = app.world.try_move("player", step_x, step_y)
            player = app.world.get_actor("player")
            app.playerX = player.x
            app.playerY = player.y
            if abs(diff_y) > abs(diff_x):
                name = _walk_name_for(0, diff_y)
            else:
                name = _walk_name_for(diff_x, 0)
            if name is not None:
                _set_walk(app, app.sprite, name)
            app._wasMoving = True
            app.stepCount += 1
            if app.stepCount % 8 == 0:
                _play_footstep(app)
            moved = True
    else:
        _stand(app, app.sprite)
        app._wasMoving = False
    events = app.world.check_triggers("player")
    if len(app.world.event_log) > 200:
        del app.world.event_log[:len(app.world.event_log) - 200]
    for event in events:
        if event.get("handler_result") == "throttled":
            continue
        if event["message"] != "":
            app.message = event["message"]
        if event["sound"] != "":
            _play_sound(app, event["sound"], seed=app.tick)
        if event["kind"] == "door":
            _play_sound(app, "scifi.portal_open", seed=app.tick)
    for npc_id in ["npc_1", "npc_2"]:
        try:
            npc = app.world.get_actor(npc_id)
        except Exception:
            continue
        if npc.scene_name != app.world.current_scene_name:
            continue
        app.npcSteps[npc_id] += 1
        if app.npcSteps[npc_id] >= 90:
            app.npcSteps[npc_id] = 0
            cycle = [(1, 0), (0, 1), (-1, 0), (0, -1)]
            idx = (app.tick // 90 + (0 if npc_id == "npc_1" else 2)) % 4
            app.npcDirs[npc_id] = cycle[idx]
        ndx, ndy = app.npcDirs[npc_id]
        if ndx != 0 or ndy != 0:
            result = app.world.try_move(npc_id, ndx * NPC_SPEED, ndy * NPC_SPEED)
            if result["blocked"]:
                app.npcSteps[npc_id] = 90
            sprite = app.npcSprites.get(npc_id, None)
            name = _walk_name_for(ndx, ndy)
            if name is not None:
                _set_walk(app, sprite, name)
            if sprite is not None and sprite.playing:
                sprite.advance(1)
        npc_events = app.world.check_triggers(npc_id)
        if len(app.world.event_log) > 200:
            del app.world.event_log[:len(app.world.event_log) - 200]
        for event in npc_events:
            if event.get("handler_result") == "throttled":
                continue
            if event["kind"] == "quicksand":
                _play_sound(app, event["sound"], seed=app.tick)
                app.npcSteps[npc_id] = 90
            if event["kind"] == "campfire":
                _play_sound(app, event["sound"], seed=app.tick)
    scene = app.world.current_scene()
    app.sceneName = scene.name
    world_w = scene.cols * TILE
    world_h = scene.rows * TILE
    player = app.world.get_actor("player")
    app.playerX = player.x
    app.playerY = player.y
    app.cameraX = _clamp(player.x - APP_WIDTH // 2, 0, max(0, world_w - APP_WIDTH))
    app.cameraY = _clamp(player.y - APP_HEIGHT // 2, 0, max(0, world_h - APP_HEIGHT))
    if app.sprite is not None and app.sprite.playing:
        app.sprite.advance(1)

def onMousePress(app, x, y):
    if app.sfx is not None:
        try:
            app.sfx.resume()
        except Exception:
            pass
    if 0 <= x <= 1050 and 0 <= y <= 56:
        if 860 <= x <= 1040 and 8 <= y <= 48:
            app.showHelp = not app.showHelp
            return
        if 700 <= x <= 850 and 8 <= y <= 48:
            app.muted = not app.muted
            app.message = "Muted." if app.muted else "Sound on."
            return
        return
    if app.showHelp:
        app.showHelp = False
        return
    world_x = x + app.cameraX
    world_y = y + app.cameraY
    _set_move_path(app, world_x, world_y)

def _draw_hud(app):
    drawRect(0, 0, APP_WIDTH, 56, fill=rgb(10, 12, 16), align="topLeft")
    drawLabel("SPRITELAND", 16, 28, fill=rgb(255, 255, 255), size=20, bold=True, align="left")
    drawLabel(app.sceneName, 220, 20, fill=rgb(174, 184, 198), size=13, align="left")
    drawLabel(app.message, 220, 40, fill=rgb(255, 220, 120), size=12, align="left")
    try:
        player = app.world.get_actor("player")
        drawLabel("Stamina " + str(int(player.stamina)), 560, 28, fill=rgb(255, 255, 255), size=13, align="left")
        drawLabel("Warmth " + str(int(player.warmth)), 560, 44, fill=rgb(255, 180, 120), size=12, align="left")
    except Exception:
        pass
    drawRect(700, 8, 150, 40, fill=rgb(40, 50, 65), align="topLeft")
    drawLabel("MUTE" if not app.muted else "UNMUTE", 775, 28, fill=rgb(255, 255, 255), size=13, bold=True)
    drawRect(860, 8, 180, 40, fill=rgb(40, 50, 65), align="topLeft")
    drawLabel("HELP", 950, 28, fill=rgb(255, 255, 255), size=13, bold=True)

def _draw_help(app):
    drawRect(225, 120, 600, 420, fill=rgb(10, 12, 16), border=rgb(255, 215, 94), borderWidth=2, align="topLeft")
    drawLabel("SPRITELAND HELP", 525, 150, fill=rgb(255, 255, 255), size=20, bold=True)
    lines = [
        "WASD or arrows: move.",
        "Click ground: set a move target.",
        "Step on a door: enter or exit a building.",
        "Campfire: restores stamina and warmth.",
        "Quicksand: drains stamina. Move out fast.",
        "Water, walls, trees, bushes, hedges block you.",
        "Roads and paths are open.",
        "H: help. M: mute. O or 0: shadow on/off. R: reset to village. Space: pause.",
        "P: show or hide path. T: show or hide target.",
        "Click HELP again to close.",
    ]
    y = 190
    for line in lines:
        drawLabel(line, 525, y, fill=rgb(220, 228, 240), size=14)
        y += 30

def redrawAll(app):
    if app.world is None:
        drawLabel("No world.", 525, 350, fill="white", size=20, bold=True)
        return
    scene = app.world.current_scene()
    app.world.draw_scene(scene.name, app.cameraX, app.cameraY, APP_WIDTH, APP_HEIGHT)
    if getattr(app, "showPath", True) and getattr(app, "movePath", None):
        for px, py in app.movePath[:-1]:
            drawCircle(px - app.cameraX, py - app.cameraY, 4, fill=SCENE_STYLES["hud"]["move_target"])
    if getattr(app, "showTarget", True) and app.moveTarget is not None:
        tx, ty = app.moveTarget
        drawCircle(tx - app.cameraX, ty - app.cameraY, 10, fill=None, border=SCENE_STYLES["hud"]["move_target"], borderWidth=3)
        drawCircle(tx - app.cameraX, ty - app.cameraY, 3, fill=SCENE_STYLES["hud"]["move_target"])
    if app.sheet is not None and app.sprite is not None:
        for npc_id in ["npc_1", "npc_2"]:
            try:
                npc = app.world.get_actor(npc_id)
            except Exception:
                continue
            if npc.scene_name != scene.name:
                continue
            sx = npc.x - app.cameraX
            sy = npc.y - app.cameraY
            npc_sheet = app.npcSheets.get(npc_id, app.sheet)
            npc_scale = app.displayScales.get(npc_id, DISPLAY_SCALE)
            base_dw = BASE_FRAME * DISPLAY_SCALE
            base_dh = BASE_FRAME * DISPLAY_SCALE
            dw = npc_sheet.frame_width * npc_scale
            dh = npc_sheet.frame_height * npc_scale
            center_y = sy - dh // 2 + 8
            off_x, off_y = CHARACTER_VISUAL_OFFSETS.get(npc_id, (0, 0))
            draw_x = sx - off_x * npc_scale
            draw_y = center_y - off_y * npc_scale
            _draw_shadow(app, sx, sy, base_dw)
            sprite = app.npcSprites.get(npc_id, None)
            if sprite is not None:
                spritesheet_ext.draw_sprite(sprite, draw_x, draw_y, dw, dh)
            drawLabel(npc.label, sx, sy - base_dh // 2 - 14, fill=rgb(255, 255, 255), size=11, bold=True)
        player = app.world.get_actor("player")
        sx = player.x - app.cameraX
        sy = player.y - app.cameraY
        player_scale = app.displayScales.get("player", DISPLAY_SCALE)
        base_dw = BASE_FRAME * DISPLAY_SCALE
        base_dh = BASE_FRAME * DISPLAY_SCALE
        dw = app.sheet.frame_width * player_scale
        dh = app.sheet.frame_height * player_scale
        center_y = sy - dh // 2 + 8
        off_x, off_y = CHARACTER_VISUAL_OFFSETS.get("player", (0, 0))
        draw_x = sx - off_x * player_scale
        draw_y = center_y - off_y * player_scale
        _draw_shadow(app, sx, sy, base_dw)
        spritesheet_ext.draw_sprite(app.sprite, draw_x, draw_y, dw, dh)
    if app.loading:
        drawLabel("Loading sheet.", 525, 350, fill="white", size=22, bold=True)
    if len(app.labErrors) > 0:
        drawRect(225, 300, 600, 120, fill=rgb(60, 10, 10), align="topLeft")
        drawLabel("Sheet failed to load.", 525, 330, fill=rgb(255, 180, 180), size=16, bold=True)
        for line in _split_lines(app.labErrors[0], 70)[:3]:
            drawLabel(line, 525, 360, fill=rgb(255, 200, 200), size=12)
    _draw_hud(app)
    drawLabel(app.labStatus, 16, 680, fill=rgb(174, 184, 198), size=12, align="left")
    if app.showHelp:
        _draw_help(app)

def main():
    runApp(APP_WIDTH, APP_HEIGHT)

main()
