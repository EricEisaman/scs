"""SCS app: spriteland. Village plus interiors with spritescene.

Showcases three extensions together: spritescene for tile worlds,
obstacles, and triggers, spritesheet for the player and NPC animation,
and proc_audio for footsteps, doors, campfires, and quicksand.

World: an outdoor village scene plus two interior scenes, a house and
a shop. Doors are triggers. Stepping on a door switches scenes.
Campfires warm the player. Quicksand drains stamina. Rock walls,
buildings, trees, bushes, and hedges block movement. Water blocks
movement. Roads and paths are open ground.

Controls: WASD or arrows to move, click ground to set a move target,
H for help, M to mute, R to reset to the village start. Animations
change only on key or click. No autoswitch.

There are no timeouts. Movement is driven by onStep. Triggers fire
from onStep after a move. Three sheet URLs, one shared load path, one audio path.
On load failure the canvas shows the error and stops.
"""

from scs import *
from browser import window, document, aio
import extensions.spritesheet as spritesheet_ext
import extensions.spritescene as spritescene_ext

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

def _build_world(app):
    world = spritescene_ext.Spritescene()

    village = spritescene_ext.Scene("village", VILLAGE_COLS, VILLAGE_ROWS, tile_size=TILE, ground="grass")
    village.label = "Village"
    village.fill_ground("grass")
    village.add_road("main_road", 0, 9, 30, 2, label="Main Road")
    village.add_path("house_path", 6, 8, 1, 1, label="House Path")
    village.add_path("shop_path", 20, 8, 1, 1, label="Shop Path")
    village.add_path("pond_path", 5, 12, 1, 1, label="Pond Path")
    village.add_building("house", 4, 3, 6, 5, door_tx=6, door_ty=7, interior_scene="house_inside", label="House", entry_tx=7, entry_ty=8)
    village.add_building("shop", 18, 3, 6, 5, door_tx=20, door_ty=7, interior_scene="shop_inside", label="Shop", entry_tx=7, entry_ty=8)
    village.add_water("pond", 2, 13, 4, 3, label="Pond")
    village.add_quicksand("quicksand_pit", 14, 15, 3, 2, label="Quicksand")
    village.add_campfire("campfire_north", 12, 12, label="Campfire")
    village.add_campfire("campfire_south", 22, 13, label="Campfire")
    village.add_hedge_row("hedge_house", 4, 9, 6, 1, label="Hedge")
    village.add_hedge_row("hedge_shop", 18, 9, 6, 1, label="Hedge")
    village.add_tree("tree_1", 2, 2, label="Tree")
    village.add_tree("tree_2", 12, 2, label="Tree")
    village.add_tree("tree_3", 26, 2, label="Tree")
    village.add_tree("tree_4", 2, 10, label="Tree")
    village.add_tree("tree_5", 27, 11, label="Tree")
    village.add_tree("tree_6", 10, 17, label="Tree")
    village.add_tree("tree_7", 25, 17, label="Tree")
    village.add_bush("bush_1", 10, 5, label="Bush")
    village.add_bush("bush_2", 15, 4, label="Bush")
    village.add_bush("bush_3", 26, 5, label="Bush")
    village.add_bush("bush_4", 12, 16, label="Bush")
    village.add_rock_wall("wall_top", 0, 0, 30, 1, label="Rock wall")
    village.add_rock_wall("wall_bottom", 0, 19, 30, 1, label="Rock wall")
    village.add_rock_wall("wall_left", 0, 0, 1, 20, label="Rock wall")
    village.add_rock_wall("wall_right", 29, 0, 1, 20, label="Rock wall")
    village.add_fence("fence_1", 8, 12, 3, 1, label="Fence")
    world.add_scene(village)

    house = spritescene_ext.Scene("house_inside", HOUSE_COLS, HOUSE_ROWS, tile_size=TILE, ground="floor_wood")
    house.label = "House Inside"
    house.is_interior = True
    house.interior_of = "house"
    house.fill_ground("floor_wood")
    house.add_door("house_exit", 7, 9, target_scene="village", entry_tx=6, entry_ty=8, label="Exit")
    house.add_campfire("fireplace", 12, 2, label="Fireplace")
    house.add_rock_wall("bed", 2, 2, 3, 1, label="Bed")
    house.add_rock_wall("table", 10, 5, 2, 1, label="Table")
    house.add_plant("plant_1", 2, 7, label="Plant")
    world.add_scene(house)

    shop = spritescene_ext.Scene("shop_inside", HOUSE_COLS, HOUSE_ROWS, tile_size=TILE, ground="floor_stone")
    shop.label = "Shop Inside"
    shop.is_interior = True
    shop.interior_of = "shop"
    shop.fill_ground("floor_stone")
    shop.add_door("shop_exit", 7, 9, target_scene="village", entry_tx=20, entry_ty=8, label="Exit")
    shop.add_rock_wall("counter", 3, 2, 6, 1, label="Counter")
    shop.add_rock_wall("shelf_1", 2, 5, 2, 1, label="Shelf")
    shop.add_rock_wall("shelf_2", 10, 5, 2, 1, label="Shelf")
    shop.add_plant("plant_shop", 12, 7, label="Plant")
    world.add_scene(shop)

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
        actor.warmth = 100
        actor.stamina = _clamp(actor.stamina + 20, 0, 100)
        if actor.id != "player":
            return "NPC warmed by the fire."
        app.message = "Warm by the campfire. Stamina restored."
        return app.message

    def on_quicksand(manager, actor, trigger):
        actor.stamina = _clamp(actor.stamina - 25, 0, 100)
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

    village.on_trigger("door:house", on_house_door)
    village.on_trigger("door:shop", on_shop_door)
    village.on_trigger("campfire:campfire_north", on_campfire)
    village.on_trigger("campfire:campfire_south", on_campfire)
    village.on_trigger("quicksand:quicksand_pit", on_quicksand)
    house.on_trigger("door:house_exit", on_house_exit)
    house.on_trigger("campfire:fireplace", on_campfire)
    shop.on_trigger("door:shop_exit", on_shop_exit)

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
    if not HAS_PROC_AUDIO or app.muted:
        return
    try:
        if app.sfx is not None:
            app.sfx.play(preset, seed=seed)
    except Exception:
        pass

def _play_footstep(app):
    ground = app.world.actor_ground("player")
    if ground in ("road", "path", "floor_stone", "floor_wood"):
        _play_sound(app, "character.footstep_stone", seed=app.stepCount)
    elif ground == "quicksand":
        _play_sound(app, "weapon.explosion_small", seed=app.stepCount)
    else:
        _play_sound(app, "character.footstep_grass", seed=app.stepCount)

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
    app.sheet = None
    app.sprite = None
    app.npcSprites = {}
    app.npcSheets = {}
    app.displayScales = {}
    app.loading = False
    app.labStatus = "Loading sheet."
    app.labErrors = []
    app.message = "Walk with WASD or arrows. Click ground to move. Step on a door to enter."
    app.muted = False
    app.showShadow = True
    app.showHelp = False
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
    for event in events:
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
        for event in npc_events:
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
    app.moveTarget = (world_x, world_y)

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
    if app.moveTarget is not None:
        tx, ty = app.moveTarget
        drawCircle(tx - app.cameraX, ty - app.cameraY, 10, fill=None, border=rgb(255, 215, 94), borderWidth=3)
        drawCircle(tx - app.cameraX, ty - app.cameraY, 3, fill=rgb(255, 215, 94))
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
            drawLabel(npc.label, sx, sy - base_dh // 2 - 2, fill=rgb(255, 255, 255), size=11, bold=True)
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
