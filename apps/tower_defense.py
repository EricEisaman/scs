"""Pikachu tower defense.

1050x700 four-way scroller. Pikachu builds walls on the ground,
enters the central tower door to reach the rooftop, then defends
the tower from invader waves by clicking to fire blast-1
missiles. Invaders shoot blast-2 missiles that degrade walls.

Controls: WASD move Pikachu, arrows pan camera on rooftop, arrows move on ground,
B or click near Pikachu to build a wall, ENTER to start a wave on the rooftop,
click to fire during a wave, H help, M mute, R restart.
"""

from scs import *
from browser import window, document, aio
import extensions.spritesheet as spritesheet_ext
import extensions.sprite_effects as effects_ext
import extensions.proc_audio_tower_defense as tower_audio
import extensions.spritescene as spritescene_ext
import extensions.pathfinding_2d as pathfinding_ext
import extensions.spritescene_layout as layout_ext
import extensions.bloons as bloons_ext
import extensions.towers as towers_ext
import extensions.track as track_ext

APP_WIDTH = 1050
APP_HEIGHT = 700
TILE = 70
WORLD_W = 30 * TILE
WORLD_H = 20 * TILE
PLAYER_SPEED = 6
PLAYER_RADIUS = 20
TOWER_TX = 13
TOWER_TY = 8
TOWER_TW = 4
TOWER_TH = 4
TOWER_DOOR_TX = 15
TOWER_DOOR_TY = 11
TOWER_EXIT_TX = 15
TOWER_EXIT_TY = 12
TOWER_CX = 1050
TOWER_CY = 700
TOWER_W = TOWER_TW * TILE
TOWER_H = TOWER_TH * TILE
TOWER_X0 = TOWER_TX * TILE
TOWER_X1 = (TOWER_TX + TOWER_TW) * TILE
TOWER_Y0 = TOWER_TY * TILE
TOWER_Y1 = (TOWER_TY + TOWER_TH) * TILE
DOOR_X0 = TOWER_DOOR_TX * TILE
DOOR_X1 = (TOWER_DOOR_TX + 1) * TILE
DOOR_Y0 = TOWER_DOOR_TY * TILE
DOOR_Y1 = (TOWER_DOOR_TY + 1) * TILE
ROOFTOP_X0 = TOWER_X0 + TILE
ROOFTOP_X1 = TOWER_X1 - TILE
ROOFTOP_Y0 = TOWER_Y0 + TILE
ROOFTOP_Y1 = TOWER_Y1 - TILE
ROOFTOP_Y = (TOWER_Y0 + TOWER_Y1) // 2
BATTLEFIELD_ROWS = [
    "##############################",
    "#............................#",
    "#.T.........T.............T..#",
    "#===========================:#",
    "#....WWWW...................:#",
    "#....WWWW......QQQ..........:#",
    "#...........................:#",
    "#....:.............:........:#",
    "#............HHHH...........:#",
    "#............HHHH...........:#",
    "#............HHHH...........:#",
    "#............HHDH...........:#",
    "#..............:............:#",
    "#....:=======================#",
    "#====:=======================#",
    "#====:=======================#",
    "#.T.E:EEEE........EEEEEE...T.#",
    "#....========================#",
    "#............................#",
    "##############################",
]
TRACK_TILES = [(1, 3), (28, 3), (28, 13), (5, 13), (5, 17), (28, 17)]
def _track_waypoints_from_layout():
    pts = []
    pts.append((-50.0, float(3 * TILE + TILE // 2)))
    for xy in TRACK_TILES:
        tx, ty = xy
        pts.append((float(tx * TILE + TILE // 2), float(ty * TILE + TILE // 2)))
    pts.append((float(WORLD_W + 50), float(17 * TILE + TILE // 2)))
    return pts

ROOFTOP_ROWS = [
    "##############################",
    "#............................#",
    "#.T.........T.............T..#",
    "#............B...............#",
    "#....WWWW....................#",
    "#....WWWW......QQQ...........#",
    "#............................#",
    "#....:.............:.........#",
    "#............................#",
    "#............................#",
    "#............................#",
    "#............................#",
    "#............................#",
    "#............................#",
    "#============================#",
    "#============================#",
    "#.T.EEEEEE........EEEEEE...T.#",
    "#....:..FFF.C................#",
    "#............................#",
    "##############################",
]
TOWER_LAYOUT_SET = layout_ext.LayoutSet()
TOWER_LAYOUT_SET.add_layout({"name": "battlefield", "rows": BATTLEFIELD_ROWS, "label": "Battlefield", "ground": "grass", "is_interior": False, "interior_of": None, "doors": {(15, 11): ("tower_rooftop", 15, 10)}})
TOWER_LAYOUT_SET.add_layout({"name": "tower_rooftop", "rows": ROOFTOP_ROWS, "label": "Tower Rooftop", "ground": "grass", "is_interior": True, "interior_of": "tower", "doors": {(15, 10): ("battlefield", 15, 12)}})
MAX_WAVES = 5
TOWER_MAX_HP = 20
MAX_WALLS = 40

HERO_URL = "apps/assets/charizard-spritesheet.png"
INVADER1_URL = "apps/assets/invader-1.png"
INVADER2_URL = "apps/assets/invader-2.png"
BLUE_URL = "apps/assets/blast-2.png"
PINK_URL = "apps/assets/blast-1.png"
EXPLOSION_URL = "apps/assets/explosion-effect-1.png"
FIRE_URL = "apps/assets/fire-effect.png"

def _clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value

def _dist(x1, y1, x2, y2):
    dx = x1 - x2
    dy = y1 - y2
    return (dx * dx + dy * dy) ** 0.5

def _point_in(x, y, x0, y0, x1, y1):
    return x >= x0 and x <= x1 and y >= y0 and y <= y1

def _walk_name_for(dx, dy):
    if abs(dx) >= abs(dy):
        if dx > 0:
            return "walk_right"
        return "walk_left"
    if dy > 0:
        return "walk_down"
    return "walk_up"

def _set_walk(app, sprite, name):
    if sprite is None:
        return
    if sprite.animation_name != name:
        try:
            sprite.play(name)
        except Exception:
            pass
        try:
            sprite.jump_to_position(0)
        except Exception:
            pass
    if not sprite.playing:
        try:
            sprite.resume()
        except Exception:
            pass

def _stand(app):
    if app.sprite is None:
        return
    try:
        if app.sprite.playing:
            app.sprite.pause()
    except Exception:
        pass
    try:
        app.sprite.jump_to_position(0)
    except Exception:
        pass

def _debug(app, msg):
    try:
        window.console.log(msg)
        return
    except Exception:
        pass
    try:
        print(msg)
    except Exception:
        pass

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


def _build_scene_from_layout(world, scene_name):
    layout = TOWER_LAYOUT_SET.get_layout(scene_name)
    scene = spritescene_ext.Scene(scene_name, layout.width(), layout.height(), tile_size=TILE, ground=layout.ground)
    scene.label = layout.label
    scene.is_interior = layout.is_interior
    scene.interior_of = layout.interior_of
    scene.fill_ground(layout.ground)
    grid = layout.rows
    if scene_name == "battlefield":
        for (tx, ty, w, h) in _rects_for_char(grid, "H", extra={"D"}):
            for dy in range(h):
                for dx in range(w):
                    _ttx = tx + dx
                    _tty = ty + dy
                    if grid[_tty][_ttx] == "D":
                        scene.fill_rect(_ttx, _tty, 1, 1, "path")
                        target, entry_tx, entry_ty = layout.doors.get((_ttx, _tty), ("tower_rooftop", 15, 10))
                        scene.add_door("tower_door", _ttx, _tty, target, entry_tx, entry_ty, label="Tower Door")
                        continue
                    scene.add_rock_wall("tower_wall_%d_%d" % (_ttx, _tty), _ttx, _tty, 1, 1, label="Tower Wall")
    if scene_name == "tower_rooftop":
        scene.fill_rect(TOWER_TX + 1, TOWER_TY + 1, TOWER_TW - 2, TOWER_TH - 2, "floor_stone")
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
    world.add_scene(scene)
    return scene


async def _load_one_sheet(url, name, file_name, cols, rows, animations):
    sheet_w, sheet_h = await spritesheet_ext.measure_url(url)
    frame_w = sheet_w // cols
    frame_h = sheet_h // rows
    if frame_w <= 0 or frame_h <= 0:
        raise ValueError("Sheet size " + str(sheet_w) + "x" + str(sheet_h) + " does not fit grid.")
    sheet = await spritesheet_ext.Spritesheet.from_url(
        url,
        cols=cols, rows=rows,
        frame_width=frame_w, frame_height=frame_h,
        margin=0, spacing=0, origin_x=0, origin_y=0,
        animations=animations,
        transparent_color=None, transparent_tolerance=0,
        transparent_mode="none",
        name=name,
        source_url=url,
        source_kind="tower_defense",
        source_file_name=file_name,
    )
    return sheet, sheet_w, sheet_h

async def _load_sheets(app):
    app.labStatus = "Loading Hero."
    hero_sheet, _, _ = await _load_one_sheet(
        HERO_URL, "hero", "charizard-spritesheet.png", 3, 4,
        {
            "walk_down": {"frames": [6, 7, 8], "fps": 12, "loop": True, "pingpong": False},
            "walk_up": {"frames": [0, 1, 2], "fps": 12, "loop": True, "pingpong": False},
            "walk_left": {"frames": [9, 10, 11], "fps": 12, "loop": True, "pingpong": False},
            "walk_right": {"frames": [3, 4, 5], "fps": 12, "loop": True, "pingpong": False},
        },
    )
    app.sheet = hero_sheet
    app.sprite = spritesheet_ext.Sprite(hero_sheet, "walk_down", steps_per_second=50)
    app.labStatus = "Loading invaders."
    invader_anims = {
        "walk": {"frames": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15], "fps": 10, "loop": True, "pingpong": False},
    }
    invader1, _, _ = await _load_one_sheet(INVADER1_URL, "invader1", "invader-1.png", 4, 4, invader_anims)
    invader2, _, _ = await _load_one_sheet(INVADER2_URL, "invader2", "invader-2.png", 4, 4, invader_anims)
    app.invaderSheets = {"invader1": invader1, "invader2": invader2}
    app.labStatus = "Loading effects."
    await app.effects.load({
        "blast-2": BLUE_URL,
        "blast-1": PINK_URL,
        "explosion": EXPLOSION_URL,
        "fire": FIRE_URL,
    })
    app.loading = False
    app.labStatus = "Ready."
    app.message = "Build walls with B, enter the tower door, press ENTER to start wave 1."
    try:
        if app.sfx is not None:
            app.sfx.opening_theme()
    except Exception as exc:
        app.labErrors.append("opening theme failed: " + str(exc))

def _build_world(app):
    app.walls = []
    app.invaders = []
    app.wave = 1
    app.score = 0
    app.kills = 0
    app.tower_hp = TOWER_MAX_HP
    app.phase = "build"
    app.on_rooftop = False
    app.playerX = 1050
    app.playerY = 950
    app.facingX = 0
    app.facingY = 1
    app.wave_total_to_spawn = 0
    app.wave_spawned = 0
    app.wave_spawn_timer = 0
    app.last_fire_tick = -100
    app.last_build_tick = -100
    app.economy = bloons_ext.Economy()
    app.track = track_ext.Track(waypoints=_track_waypoints_from_layout())
    app.towers = []
    app.bloons = []
    app.bloon_spawn_queue = []
    app.bloon_spawn_timer = 0
    app.selected_tower_type = "dart"
    app.selected_tower = None
    app.target_mode = "first"
    app.last_footstep_tick = -100
    app.message = "Build walls with B, enter the tower door, press ENTER to start wave 1."
    world = spritescene_ext.Spritescene()
    _build_scene_from_layout(world, "battlefield")
    _build_scene_from_layout(world, "tower_rooftop")
    world.set_current("battlefield")
    world.add_actor("player", 1050, 950, radius=PLAYER_RADIUS, scene_name="battlefield", label="Hero")
    app.world = world
    app.tower_tiles = {}
    for _ty in range(TOWER_TY, TOWER_TY + TOWER_TH):
        for _tx in range(TOWER_TX, TOWER_TX + TOWER_TW):
            if _tx == TOWER_DOOR_TX and _ty == TOWER_DOOR_TY:
                continue
            _cx = _tx * TILE + TILE // 2
            _cy = _ty * TILE + TILE // 2
            app.tower_tiles[(_tx, _ty)] = {"tx": _tx, "ty": _ty, "x": float(_cx), "y": float(_cy), "hp": 5, "max_hp": 5}
    app.tower_hp = sum(v["hp"] for v in app.tower_tiles.values())
    def on_tower_door(manager, actor, trigger):
        if actor.id != "player":
            return "NPC at tower door."
        if app.on_rooftop:
            return "Already on rooftop."
        if app.phase != "build":
            return "Door locked during wave."
        _enter_tower(app)
        return app.message
    try:
        world.get_scene("battlefield").on_trigger("door:tower_door", on_tower_door)
    except Exception as exc:
        app.labErrors.append("tower door trigger failed: " + str(exc))

def _reset_game(app):
    _build_world(app)
    if app.effects is not None:
        app.effects.clear()
    if app.sfx is not None:
        try:
            app.sfx.opening_theme()
        except Exception:
            pass

def _wall_at(app, tx, ty):
    # Track is tiles from layout
    try:
        _tiles = []
        for _ry, _row in enumerate(BATTLEFIELD_ROWS):
            for _rx, _ch in enumerate(_row):
                if _ch in ("=", ":", "-", "|"):
                    _tiles.append((_rx, _ry))
        for _tx, _ty in _tiles:
            _sx = float(_tx * 60 - app.cameraX)
            _sy = float(_ty * 60 - app.cameraY)
            drawRect(_sx, _sy, 60, 60, fill="#C2A878", border="#8A6D3B")
    except Exception as exc:
        app.labErrors.append("track draw failed: " + str(exc))
    for wall in app.walls:
        if wall["tx"] == tx and wall["ty"] == ty:
            return wall
    return None

def _place_wall(app, world_x, world_y):
    if app.phase != "build":
        app.message = "Build only between waves."
        return False
    if app.on_rooftop:
        app.message = "Leave the rooftop to build. Waves clear first."
        return False
    if len(app.walls) >= MAX_WALLS:
        app.message = "Wall limit reached."
        return False
    if app.tick - app.last_build_tick < 8:
        return False
    tx = int(world_x // TILE)
    ty = int(world_y // TILE)
    if tx < 0 or tx >= WORLD_W // TILE or ty < 0 or ty >= WORLD_H // TILE:
        return False
    cx = tx * TILE + TILE // 2
    cy = ty * TILE + TILE // 2
    if tx == TOWER_DOOR_TX and ty == TOWER_DOOR_TY:
        app.message = "Keep the door clear."
        return False
    try:
        if app.world.current_scene().is_obstacle(tx, ty):
            app.message = "Cannot build on tower, tree, water, or rock."
            return False
    except Exception:
        pass
    if _wall_at(app, tx, ty) is not None:
        app.message = "Wall already there."
        return False
    if _dist(cx, cy, app.playerX, app.playerY) < 30:
        app.message = "Step aside to build."
        return False
    wall = {"tx": tx, "ty": ty, "x": float(cx), "y": float(cy), "hp": 3, "max_hp": 3}
    app.walls.append(wall)
    try:
        scene = app.world.get_scene("battlefield")
        scene.add_rock_wall("wall_%d_%d" % (tx, ty), tx, ty, 1, 1, label="Wall")
    except Exception as exc:
        app.labErrors.append("wall element failed: " + str(exc))
        try:
            app.world.current_scene().set_obstacle(tx, ty, True)
        except Exception:
            pass
    app.last_build_tick = app.tick
    app.message = "Wall built. Walls: " + str(len(app.walls)) + " of " + str(MAX_WALLS) + "."
    try:
        if app.sfx is not None:
            app.sfx.wall_build()
    except Exception:
        pass
    return True

def _place_tower(app, world_x, world_y):
    if app.phase != "build":
        app.message = "Place towers between waves."
        return False
    if app.track is None:
        app.message = "Track not ready."
        return False
    if app.track.is_on_track(world_x, world_y, tolerance=35):
        app.message = "Cannot place on the track."
        return False
    for tower in app.towers:
        if _dist(world_x, world_y, tower.x, tower.y) < 40:
            app.message = "Too close to another tower."
            return False
    cost = towers_ext.TOWER_TYPES[app.selected_tower_type]["cost"]
    if not app.economy.can_afford(cost):
        app.message = "Not enough cash. Need " + str(cost) + "."
        return False
    try:
        app.economy.spend(cost)
    except Exception as exc:
        app.message = "Spend failed: " + str(exc)
        return False
    tower = towers_ext.Tower(app.selected_tower_type, world_x, world_y, target_mode=app.target_mode)
    app.towers.append(tower)
    app.selected_tower = tower
    app.message = app.selected_tower_type + " placed. Cash " + str(app.economy.cash) + "."
    try:
        if app.sfx is not None:
            app.sfx.tower_place()
    except Exception:
        pass
    return True

def _update_bloons(app):
    if app.bloon_spawn_queue:
        app.bloon_spawn_timer += 1
        if app.bloon_spawn_timer >= 30:
            app.bloon_spawn_timer = 0
            type_name = app.bloon_spawn_queue.pop(0)
            bloon = bloons_ext.Bloon(type_name, distance=0.0)
            bloon.x = 0.0
            bloon.y = 0.0
            app.bloons.append(bloon)
    for bloon in list(app.bloons):
        bloon.distance += bloon.speed * 2.0
        try:
            x, y, _angle = app.track.point_at(bloon.distance)
            bloon.x = x
            bloon.y = y
        except Exception as exc:
            app.labErrors.append("bloon point failed: " + str(exc))
            continue
        if bloon.distance >= app.track.total_length:
            app.bloons.remove(bloon)
            app.economy.lose_lives(bloon.leak_cost())
            app.message = "Bloon leaked. Lives " + str(app.economy.lives) + "."
            try:
                if app.sfx is not None:
                    app.sfx.bloon_leak()
            except Exception:
                pass
            if app.economy.lives <= 0:
                app.phase = "defeat"
                try:
                    if app.sfx is not None:
                        app.sfx.loss_theme()
                except Exception:
                    pass

def _update_towers(app):
    import math as _math
    for tower in app.towers:
        tower.tick()
        if not tower.ready_to_fire():
            continue
        target = towers_ext.choose_target(app.bloons, tower.x, tower.y, tower.range, tower.target_mode)
        _inv_target = None
        _inv_dist = None
        if target is None:
            for _inv in getattr(app, "invaders", []):
                _d = _dist(tower.x, tower.y, _inv["x"], _inv["y"])
                if _d <= tower.range and (_inv_dist is None or _d < _inv_dist):
                    _inv_dist = _d
                    _inv_target = _inv
            if _inv_target is not None:
                class _T: pass
                target = _T()
                target.x = _inv_target["x"]
                target.y = _inv_target["y"]
        if target is None:
            continue
        try:
            tower.fire()
        except Exception:
            continue
        kind = "blast-1" if tower.damage_type == "sharp" else "blast-2"
        try:
            if tower.type_name == "tack":
                for i in range(tower.projectiles):
                    angle = (2.0 * _math.pi * float(i)) / float(tower.projectiles)
                    vx = _math.cos(angle) * float(tower.projectile_speed)
                    vy = _math.sin(angle) * float(tower.projectile_speed)
                    missile = app.effects.spawn_missile_velocity(kind, tower.x, tower.y, vx, vy, tower.damage, "tower")
                    missile.pierce_remaining = tower.pierce
                    missile.damage_type = tower.damage_type
                    missile.splash = tower.splash
                    missile.freeze_ticks = tower.freeze_ticks
            else:
                for _i in range(tower.projectiles):
                    missile = app.effects.spawn_missile(kind, tower.x, tower.y, target.x, target.y, tower.projectile_speed, tower.damage, "tower")
                    missile.pierce_remaining = tower.pierce
                    missile.damage_type = tower.damage_type
                    missile.splash = tower.splash
                    missile.freeze_ticks = tower.freeze_ticks
            if app.sfx is not None:
                app.sfx.tower_shot(tower.damage_type)
        except Exception as exc:
            app.labErrors.append("tower fire failed: " + str(exc))

def _enter_tower(app):
    app.on_rooftop = True
    try:
        app.world.switch_current_scene("tower_rooftop", actor_id="player", entry_tx=15, entry_ty=10)
        actor = app.world.get_actor("player")
        app.playerX = float(actor.x)
        app.playerY = float(actor.y)
    except Exception as exc:
        app.labErrors.append("enter tower failed: " + str(exc))
        app.playerX = float(TOWER_CX)
        app.playerY = float(ROOFTOP_Y)
    app.facingX = 0
    app.facingY = 1
    app.cameraX = _clamp(float(TOWER_CX) - APP_WIDTH // 2, 0, WORLD_W - APP_WIDTH)
    app.cameraY = _clamp(float(TOWER_CY) - APP_HEIGHT // 2, 0, WORLD_H - APP_HEIGHT)
    app.message = "On the rooftop. Arrows pan camera. Press ENTER to start wave " + str(app.wave) + ". Click to fire."
    try:
        if app.sfx is not None:
            app.sfx.door_enter()
            app.sfx.tower_top_arrive()
    except Exception:
        pass

def _leave_tower_to_ground(app):
    app.on_rooftop = False
    try:
        app.world.switch_current_scene("battlefield", actor_id="player", entry_tx=TOWER_EXIT_TX, entry_ty=TOWER_EXIT_TY)
        actor = app.world.get_actor("player")
        app.playerX = float(actor.x)
        app.playerY = float(actor.y)
    except Exception as exc:
        app.labErrors.append("leave tower failed: " + str(exc))
        app.playerX = float(TOWER_CX)
        app.playerY = 920.0
    app.facingX = 0
    app.facingY = 1
    app.cameraX = _clamp(float(app.playerX) - APP_WIDTH // 2, 0, WORLD_W - APP_WIDTH)
    app.cameraY = _clamp(float(app.playerY) - APP_HEIGHT // 2, 0, WORLD_H - APP_HEIGHT)
    app.message = "Wave cleared. Build more walls, then re-enter the tower."

def _start_wave(app):
    if app.phase != "build":
        return False
    if not app.on_rooftop:
        app.message = "Enter the tower door first, then press ENTER."
        return False
    app.phase = "wave"
    app.wave_total_to_spawn = 2 + app.wave * 3
    app.wave_spawned = 0
    app.wave_spawn_timer = 0
    try:
        round_no = app.wave if app.wave <= 12 else 12
        app.bloon_spawn_queue = bloons_ext.round_spawn_list(round_no)
        app.bloon_spawn_timer = 0
    except Exception as exc:
        app.labErrors.append("bloon wave setup failed: " + str(exc))
    app.message = "Wave " + str(app.wave) + " incoming. Click in front of invaders to fire."
    try:
        if app.sfx is not None:
            app.sfx.trumpet_wave()
    except Exception:
        pass
    return True

def _spawn_invader(app):
    import random as _random
    edge = _random.randint(0, 3)
    _m = TILE + 35
    if edge == 0:
        x = float(_random.randint(_m, WORLD_W - _m))
        y = float(_m)
    elif edge == 1:
        x = float(_random.randint(_m, WORLD_W - _m))
        y = float(WORLD_H - _m)
    elif edge == 2:
        x = float(_m)
        y = float(_random.randint(_m, WORLD_H - _m))
    else:
        x = float(WORLD_W - _m)
        y = float(_random.randint(_m, WORLD_H - _m))
    kind = "invader1" if _random.randint(0, 1) == 0 else "invader2"
    hp = 2 + app.wave // 2
    speed = 1.2 + float(app.wave) * 0.2
    if speed > 3.0:
        speed = 3.0
    invader = {
        "x": x, "y": y, "hp": hp, "max_hp": hp, "kind": kind,
        "speed": speed, "age": 0, "fire_cooldown": 40, "dir_x": 0, "dir_y": 1,
        "path": None, "path_idx": 0, "path_age": 0, "lane_offset": float(_random.randint(-18, 18)),
    }
    app.invaders.append(invader)
    app.wave_spawned += 1
    return invader

def _invader_frame_index(invader):
    dx = invader["dir_x"]
    dy = invader["dir_y"]
    if abs(dx) >= abs(dy):
        if dx > 0:
            row = 3
        else:
            row = 2
    else:
        if dy > 0:
            row = 1
        else:
            row = 0
    step = (invader["age"] // 4) % 4
    return row * 4 + step

def _update_invaders(app):
    scene = app.world.get_scene("battlefield")
    try:
        grid = pathfinding_ext.from_spritescene(scene, allow_diagonal=True, allow_corner_cut=False)
    except Exception as exc:
        app.labErrors.append("path grid failed: " + str(exc))
        grid = None
    for invader in list(app.invaders):
        invader["age"] += 1
        invader["path_age"] = invader.get("path_age", 0) + 1
        # separation so invaders do not stack
        _sep_x = 0.0
        _sep_y = 0.0
        for _other in list(app.invaders):
            if _other is invader:
                continue
            _dx = invader["x"] - _other["x"]
            _dy = invader["y"] - _other["y"]
            _d = (_dx * _dx + _dy * _dy) ** 0.5
            if _d > 0.01 and _d < 36:
                _push = (36.0 - _d) / 36.0
                _sep_x += (_dx / _d) * _push * 2.0
                _sep_y += (_dy / _d) * _push * 2.0
        invader["x"] += _sep_x
        invader["y"] += _sep_y
        nearest_target = None
        nearest_dist = 100000.0
        for wall in app.walls:
            d = _dist(invader["x"], invader["y"], wall["x"], wall["y"])
            if d < nearest_dist:
                nearest_dist = d
                nearest_target = wall
        for tile in app.tower_tiles.values():
            d = _dist(invader["x"], invader["y"], tile["x"], tile["y"])
            if d < nearest_dist:
                nearest_dist = d
                nearest_target = tile
        _hd = _dist(invader["x"], invader["y"], app.playerX, app.playerY)
        if _hd < nearest_dist:
            nearest_dist = _hd
            nearest_target = {"x": float(app.playerX), "y": float(app.playerY)}
        if nearest_target is not None and nearest_dist < 260:
            invader["dir_x"] = 0
            invader["dir_y"] = 0
            invader["fire_cooldown"] -= 1
            if invader["fire_cooldown"] <= 0:
                invader["fire_cooldown"] = 60
                try:
                    app.effects.spawn_missile("blast-2", invader["x"], invader["y"], nearest_target["x"], nearest_target["y"], 6, 1, "invader")
                    if app.sfx is not None:
                        app.sfx.missile_fire("blast-2")
                except Exception as exc:
                    app.labErrors.append("invader fire failed: " + str(exc))
            continue
        cur_tx = int(invader["x"] // TILE)
        cur_ty = int(invader["y"] // TILE)
        goal = (TOWER_DOOR_TX, TOWER_DOOR_TY)
        need = invader.get("path") is None or invader.get("path_idx", 0) >= len(invader.get("path") or []) or invader["path_age"] > 60
        if not need and invader.get("path") and grid is not None:
            try:
                if grid.is_blocked(invader["path"][invader["path_idx"]]):
                    need = True
            except Exception:
                pass
        if need and grid is not None:
            try:
                res = grid.find_path((cur_tx, cur_ty), goal, straight_line_first=True)
                if res.found and len(res.path) > 1:
                    invader["path"] = res.path
                    invader["path_idx"] = 1
                    invader["path_age"] = 0
                else:
                    invader["path"] = None
            except Exception:
                invader["path"] = None
        use_straight = False
        if grid is not None:
            try:
                use_straight = grid.has_line_of_sight((cur_tx, cur_ty), goal)
            except Exception:
                use_straight = False
        if use_straight:
            target_x = float(TOWER_CX)
            target_y = float(TOWER_CY)
        elif invader.get("path") and invader.get("path_idx", 0) < len(invader["path"]):
            nt = invader["path"][invader["path_idx"]]
            try:
                target_x, target_y = grid.tile_center(nt)
            except Exception:
                target_x = float(nt[0] * TILE + TILE // 2)
                target_y = float(nt[1] * TILE + TILE // 2)
            if _dist(invader["x"], invader["y"], target_x, target_y) < 14:
                invader["path_idx"] += 1
                continue
        else:
            target_x = float(TOWER_CX)
            target_y = float(TOWER_CY)
        dx = target_x - invader["x"]
        dy = target_y - invader["y"]
        dist = _dist(invader["x"], invader["y"], target_x, target_y)
        if dist == 0:
            continue
        vx = dx / dist * invader["speed"]
        vy = dy / dist * invader["speed"]
        test_x = invader["x"] + vx
        test_y = invader["y"] + vy
        test_tx = int(test_x // TILE)
        test_ty = int(test_y // TILE)
        if (test_tx, test_ty) == goal:
            invader["dir_x"] = 0
            invader["dir_y"] = 0
            continue
        if scene.box_hits_obstacle(test_x, test_y, 18):
            invader["path"] = None
            invader["path_age"] = 999
            if not scene.box_hits_obstacle(invader["x"] + vx, invader["y"], 18):
                invader["x"] += vx
                invader["dir_x"] = vx
                invader["dir_y"] = 0
            elif not scene.box_hits_obstacle(invader["x"], invader["y"] + vy, 18):
                invader["y"] += vy
                invader["dir_x"] = 0
                invader["dir_y"] = vy
            else:
                invader["dir_x"] = 0
                invader["dir_y"] = 0
            continue
        invader["x"] = test_x
        invader["y"] = test_y
        invader["dir_x"] = vx
        invader["dir_y"] = vy



def _remove_tower_tile(app, tx, ty):
    try:
        scene = app.world.get_scene("battlefield")
        scene.obstacles.discard((tx, ty))
        eid = "tower_wall_%d_%d" % (tx, ty)
        if eid in scene.elements:
            del scene.elements[eid]
        if "tower" in scene.elements:
            scene.elements["tower"].obstacle_tiles.discard((tx, ty))
    except Exception as exc:
        app.labErrors.append("tower tile remove failed: " + str(exc))



def _remove_wall_tile(app, wall):
    tx = wall["tx"]
    ty = wall["ty"]
    try:
        scene = app.world.get_scene("battlefield")
        eid = "wall_%d_%d" % (tx, ty)
        if eid in scene.elements:
            del scene.elements[eid]
        scene.obstacles.discard((tx, ty))
    except Exception as exc:
        app.labErrors.append("wall remove failed: " + str(exc))

def _check_collisions(app):
    for missile in list(app.effects.missiles):
        if getattr(missile, "owner", "") != "tower":
            continue
        if not missile.alive:
            continue
        if not hasattr(missile, "hit_ids"):
            missile.hit_ids = set()
        if not hasattr(missile, "pierce_remaining"):
            missile.pierce_remaining = 1
        for bloon in list(app.bloons) + list(getattr(app, 'invaders', []) or []) + list(getattr(app, 'enemies', []) or []):
            if id(bloon) in missile.hit_ids:
                continue
            if _dist(missile.x, missile.y, getattr(bloon, "x", 0), getattr(bloon, "y", 0)) > 30:
                continue
            damage_type = getattr(missile, "damage_type", "sharp")
            result = bloon.pop(missile.damage, damage_type)
            if result.get("immune"):
                continue
            missile.hit_ids.add(id(bloon))
            if result.get("cash"):
                app.economy.earn(result["cash"])
                app.score += result["cash"]
            try:
                if app.sfx is not None:
                    app.sfx.bloon_pop()
            except Exception:
                pass
            if result.get("destroyed"):
                if bloon in app.bloons:
                    app.bloons.remove(bloon)
                for child in result.get("children", []):
                    child.x = getattr(bloon, "x", 0)
                    child.y = getattr(bloon, "y", 0)
                    app.bloons.append(child)
                app.effects.spawn_explosion(getattr(bloon, "x", 0), getattr(bloon, "y", 0), scale=1.0)
            missile.pierce_remaining -= 1
            if missile.pierce_remaining <= 0:
                missile.alive = False
                break
    for missile in list(app.effects.missiles):
        if not missile.alive:
            continue
        if getattr(missile, "owner", "") == "tower":
            for invader in list(app.invaders):
                if _dist(missile.x, missile.y, invader["x"], invader["y"]) < 40:
                    missile.alive = False
                    invader["hp"] -= 1
                    if invader["hp"] <= 0:
                        app.invaders.remove(invader)
                        app.kills += 1
                        app.score += 100
                        app.effects.spawn_explosion(invader["x"], invader["y"], scale=1.5)
                        try:
                            if app.sfx is not None:
                                app.sfx.invader_destroy()
                        except Exception:
                            pass
                    else:
                        try:
                            if app.sfx is not None:
                                app.sfx.invader_hit()
                        except Exception:
                            pass
                    break
        if getattr(missile, "owner", "") == "invader" and missile.kind == "blast-2":
            hit_wall = None
            mtx = int(missile.x // TILE)
            mty = int(missile.y // TILE)
            for wall in list(app.walls):
                if mtx == wall["tx"] and mty == wall["ty"]:
                    hit_wall = wall
                    break
            if hit_wall is not None:
                missile.alive = False
                hit_wall["hp"] -= 1
                app.effects.spawn_fire(hit_wall["x"], hit_wall["y"], scale=1.0, ttl_ticks=30)
                try:
                    if app.sfx is not None:
                        app.sfx.wall_hit()
                except Exception:
                    pass
                if hit_wall["hp"] <= 0:
                    app.walls.remove(hit_wall)
                    _remove_wall_tile(app, hit_wall)
                    app.effects.spawn_explosion(hit_wall["x"], hit_wall["y"], scale=1.2)
                    try:
                        if app.sfx is not None:
                            app.sfx.wall_destroy()
                    except Exception:
                        pass
                continue
            hit_tower = app.tower_tiles.get((mtx, mty))
            if hit_tower is not None:
                missile.alive = False
                hit_tower["hp"] -= 1
                app.tower_hp = sum(v["hp"] for v in app.tower_tiles.values())
                app.effects.spawn_fire(hit_tower["x"], hit_tower["y"], scale=1.0, ttl_ticks=30)
                app.message = "Tower wall hit. Tower HP " + str(app.tower_hp) + "."
                if hit_tower["hp"] <= 0:
                    del app.tower_tiles[(mtx, mty)]
                    _remove_tower_tile(app, mtx, mty)
                    app.effects.spawn_explosion(hit_tower["x"], hit_tower["y"], scale=1.2)
                if app.tower_hp <= 0:
                    app.phase = "defeat"
                    try:
                        if app.sfx is not None:
                            app.sfx.loss_theme()
                    except Exception:
                        pass

def onAppStart(app):
    app.width = APP_WIDTH
    app.height = APP_HEIGHT
    app.background = rgb(18, 22, 28)
    app.stepsPerSecond = 50
    app.tick = 0
    app.stepCount = 0
    app.cameraX = 525
    app.cameraY = 350
    app.heldKeys = set()
    app.playerX = 1050
    app.playerY = 950
    app.facingX = 0
    app.facingY = 1
    app.sheet = None
    app.sprite = None
    app.invaderSheets = {}
    app.effects = effects_ext.EffectManager()
    app.loading = True
    app.labStatus = "Loading."
    app.labErrors = []
    app.message = "Loading tower defense."
    app.muted = False
    app.showHelp = True
    app.sfx = None
    app.audio = None
    try:
        app.sfx = tower_audio.sfx
        app.sfx.init(quality="high", seed=90210, master_db=-4)
        app.audio = app.sfx._get_engine()
    except Exception as exc:
        _debug(app, "[tower_defense] audio init failed: " + str(exc))
        app.sfx = None
        app.audio = None
    _build_world(app)
    try:
        aio.run(_load_sheets(app))
    except Exception as exc:
        app.labErrors = ["onAppStart load failed: " + str(exc)]
        app.labStatus = "Load failed."
        _debug(app, "[tower_defense] load failed: " + str(exc))

def onKeyHold(app, keys):

    if isinstance(keys, str):
        keys = {keys}
    try:
        norm = set()
        for k in keys:
            try:
                norm.add(str(k).lower().replace("arrow", ""))
            except Exception:
                pass
        app.heldKeys = norm
    except Exception:
        pass

def onKeyRelease(app, key):
    try:
        k = str(key).lower().replace("arrow", "") if isinstance(key, str) else key
        app.heldKeys.discard(key)
        app.heldKeys.discard(k)
    except Exception:
        pass
    try:
        held = getattr(app, "heldKeys", set())
        if not any(x in held for x in ("w", "a", "s", "d")):
            _stand(app)
    except Exception:
        pass

def onKeyPress(app, key):
    key = str(key).lower()

    try:
        _nk = str(key).lower().replace("arrow", "")
        if _nk in ("w", "a", "s", "d", "up", "down", "left", "right"):
            if getattr(app, "heldKeys", None) is None:
                app.heldKeys = set()
            app.heldKeys.add(_nk)
    except Exception:
        pass
    if key == "h":
        app.showHelp = not app.showHelp
        return
    if key == "m":
        app.muted = not app.muted
        if app.sfx is not None:
            try:
                app.sfx.set_muted(app.muted)
            except Exception:
                pass
        app.message = "Muted." if app.muted else "Sound on."
        return
    if key == "r":
        _reset_game(app)
        return
    if app.loading:
        return
    if app.phase in ("victory", "defeat"):
        if key == "enter":
            _reset_game(app)
        return
    if key == "b":
        fx = app.playerX + app.facingX * 70
        fy = app.playerY + app.facingY * 70
        _place_wall(app, fx, fy)
        return
    if key in ("1", "2", "3", "4", "5"):
        mapping = {"1": "dart", "2": "tack", "3": "sniper", "4": "bomb", "5": "ice"}
        app.selected_tower_type = mapping[key]
        cost = towers_ext.TOWER_TYPES[app.selected_tower_type]["cost"]
        app.message = app.selected_tower_type + " selected. Cost " + str(cost) + ". Click to place."
        return
    if key == "t":
        modes = ["first", "last", "close", "strong"]
        try:
            idx = modes.index(app.target_mode)
        except Exception:
            idx = 0
        app.target_mode = modes[(idx + 1) % len(modes)]
        if getattr(app, "selected_tower", None) is not None:
            app.selected_tower.target_mode = app.target_mode
        app.message = "Target " + app.target_mode + "."
        return
    if key == "u":
        tower = getattr(app, "selected_tower", None)
        if tower is None:
            app.message = "Select a tower first, then press U."
            return
        try:
            if not tower.can_upgrade("top"):
                app.message = "Top path maxed."
                return
            cost = tower.upgrade_cost("top")
            if not app.economy.can_afford(cost):
                app.message = "Need " + str(cost) + " cash to upgrade."
                return
            app.economy.spend(cost)
            tower.upgrade("top")
            if app.sfx is not None:
                app.sfx.tower_upgrade()
            app.message = tower.type_name + " upgraded. Level " + str(tower.levels) + ". Cash " + str(app.economy.cash) + "."
        except Exception as exc:
            app.message = "Upgrade failed: " + str(exc)
        return
    if key == "x":
        tower = getattr(app, "selected_tower", None)
        if tower is None:
            app.message = "Select a tower first, then press X."
            return
        try:
            value = tower.sell_value()
            app.economy.earn(value)
            if tower in app.towers:
                app.towers.remove(tower)
            app.selected_tower = None
            if app.sfx is not None:
                app.sfx.tower_sell()
            app.message = "Tower sold for " + str(value) + ". Cash " + str(app.economy.cash) + "."
        except Exception as exc:
            app.message = "Sell failed: " + str(exc)
        return
    if key == "enter":
        if app.phase == "build":
            _start_wave(app)
        return

def onStep(app):
    if app.loading:
        return
    app.tick += 1
    if app.phase == "victory" or app.phase == "defeat":
        try:
            app.effects.update(WORLD_W, WORLD_H)
        except Exception:
            pass
        app.cameraX = _clamp(app.cameraX, 0, WORLD_W - APP_WIDTH)
        app.cameraY = _clamp(app.cameraY, 0, WORLD_H - APP_HEIGHT)
        return
    held = getattr(app, "heldKeys", set())
    cam_dx = 0
    cam_dy = 0
    dx = 0
    dy = 0
    if getattr(app, "on_rooftop", False):
        if "up" in held:
            cam_dy -= 1
        if "down" in held:
            cam_dy += 1
        if "left" in held:
            cam_dx -= 1
        if "right" in held:
            cam_dx += 1
        if cam_dx != 0 or cam_dy != 0:
            if cam_dx != 0 and cam_dy != 0:
                cam_dx = cam_dx * 0.7071
                cam_dy = cam_dy * 0.7071
            app.cameraX = _clamp(app.cameraX + cam_dx * 10, 0, WORLD_W - APP_WIDTH)
            app.cameraY = _clamp(app.cameraY + cam_dy * 10, 0, WORLD_H - APP_HEIGHT)
            app.cameraX = _clamp(app.cameraX, app.playerX - APP_WIDTH + 64, app.playerX - 64)
            app.cameraX = _clamp(app.cameraX, 0, WORLD_W - APP_WIDTH)
            app.cameraY = _clamp(app.cameraY, app.playerY - APP_HEIGHT + 64, app.playerY - 64)
            app.cameraY = _clamp(app.cameraY, 0, WORLD_H - APP_HEIGHT)
        if "w" in held:
            dy -= 1
        if "s" in held:
            dy += 1
        if "a" in held:
            dx -= 1
        if "d" in held:
            dx += 1
    else:
        if "w" in held or "up" in held:
            dy -= 1
        if "s" in held or "down" in held:
            dy += 1
        if "a" in held or "left" in held:
            dx -= 1
        if "d" in held or "right" in held:
            dx += 1
    moved = False
    if dx != 0 or dy != 0:
        if dx != 0 and dy != 0:
            dx = dx * 0.7071
            dy = dy * 0.7071
        app.facingX = dx
        app.facingY = dy
        new_x = app.playerX + dx * PLAYER_SPEED
        new_y = app.playerY + dy * PLAYER_SPEED
        blocked = False
        if app.on_rooftop:
            new_x = _clamp(new_x, ROOFTOP_X0 + 20, ROOFTOP_X1 - 20)
            new_y = _clamp(new_y, ROOFTOP_Y0 + 10, ROOFTOP_Y1 - 10)
        else:
            new_x = _clamp(new_x, 20, WORLD_W - 20)
            new_y = _clamp(new_y, 20, WORLD_H - 20)
            if _point_in(new_x, new_y, TOWER_X0, TOWER_Y0, TOWER_X1, TOWER_Y1):
                if not _point_in(new_x, new_y, DOOR_X0, DOOR_Y0, DOOR_X1, DOOR_Y1):
                    blocked = True
            if not blocked:
                try:
                    _scene = app.world.get_scene("battlefield")
                    if _scene.box_hits_obstacle(new_x, new_y, 18):
                        _x_ok = not _scene.box_hits_obstacle(new_x, app.playerY, 18)
                        _y_ok = not _scene.box_hits_obstacle(app.playerX, new_y, 18)
                        if _x_ok and not _y_ok:
                            new_y = app.playerY
                        elif _y_ok and not _x_ok:
                            new_x = app.playerX
                        else:
                            blocked = True
                except Exception as exc:
                    app.labErrors.append("hero wall check failed: " + str(exc))
        if not blocked:
            app.cameraX = _clamp(app.cameraX + (new_x - app.playerX), 0, WORLD_W - APP_WIDTH)
            app.cameraY = _clamp(app.cameraY + (new_y - app.playerY), 0, WORLD_H - APP_HEIGHT)
            app.playerX = new_x
            app.playerY = new_y
            name = _walk_name_for(dx, dy)
            _set_walk(app, app.sprite, name)
            app.stepCount += 1
            if app.stepCount % 8 == 0:
                try:
                    if app.sfx is not None:
                        try:
                            _ftx = int(app.playerX // TILE)
                            _fty = int(app.playerY // TILE)
                            _rows = ROOFTOP_ROWS if app.on_rooftop else BATTLEFIELD_ROWS
                            _ch = _rows[_fty][_ftx] if 0 <= _fty < len(_rows) and 0 <= _ftx < len(_rows[_fty]) else "."
                            if _ch in ("=", ":"):
                                surf = "stone"
                            elif app.on_rooftop:
                                surf = "stone"
                            else:
                                surf = "grass"
                        except Exception:
                            surf = "stone" if app.on_rooftop else "grass"
                        foot = "left" if ((app.stepCount // 8) % 2 == 0) else "right"
                        app.sfx.hero_footstep(seed=app.stepCount, surface=surf, speed=1.0, foot=foot)
                except Exception:
                    pass
            moved = True
    if not moved and dx == 0 and dy == 0:
        _stand(app)
    if app.sprite is not None and app.sprite.playing:
        try:
            app.sprite.advance(1)
        except Exception:
            pass
    if app.phase == "build" and not app.on_rooftop:
        if _point_in(app.playerX, app.playerY, DOOR_X0, DOOR_Y0, DOOR_X1, DOOR_Y1):
            _enter_tower(app)
    if app.phase == "wave":
        app.wave_spawn_timer += 1
        if app.wave_spawned < app.wave_total_to_spawn and app.wave_spawn_timer >= 30:
            app.wave_spawn_timer = 0
            _spawn_invader(app)
        _update_invaders(app)
        _update_bloons(app)
        _update_towers(app)
        if app.phase == "wave" and app.wave_spawned >= app.wave_total_to_spawn and len(app.invaders) == 0 and len(app.bloons) == 0 and len(app.bloon_spawn_queue) == 0:
            app.score += app.wave * 200
            try:
                app.economy.earn(100 + app.wave * 20)
                if app.sfx is not None:
                    app.sfx.cash_earn()
            except Exception:
                pass
            try:
                if app.sfx is not None:
                    app.sfx.wave_clear()
            except Exception:
                pass
            if app.wave >= MAX_WAVES:
                app.phase = "victory"
                app.message = "Victory. Tower defended. Score " + str(app.score) + ". Press ENTER to play again."
                try:
                    if app.sfx is not None:
                        app.sfx.victory_theme()
                except Exception:
                    pass
            else:
                app.wave += 1
                app.phase = "build"
                _leave_tower_to_ground(app)
    try:
        app.effects.update(WORLD_W, WORLD_H)
    except Exception as exc:
        app.labErrors.append("effects update failed: " + str(exc))
    _check_collisions(app)
    app.cameraX = _clamp(app.cameraX, 0, WORLD_W - APP_WIDTH)
    app.cameraY = _clamp(app.cameraY, 0, WORLD_H - APP_HEIGHT)

def onMousePress(app, x, y):
    if app.loading:
        return
    if app.phase in ("victory", "defeat"):
        return
    if app.sfx is not None:
        try:
            app.sfx.resume()
        except Exception:
            pass
    world_x = x + app.cameraX
    world_y = y + app.cameraY
    if x >= 850 and x <= 1030 and y >= 8 and y <= 42:
        if app.phase == "build":
            _start_wave(app)
        return
    if app.phase == "build":
        for tower in getattr(app, "towers", []):
            if _dist(world_x, world_y, tower.x, tower.y) < 30:
                app.selected_tower = tower
                app.message = tower.type_name + " selected. Level " + str(tower.level) + ". U upgrade, X sell."
                return
        _place_tower(app, world_x, world_y)
        return
    if app.phase == "wave":
        for tower in getattr(app, "towers", []):
            if _dist(world_x, world_y, tower.x, tower.y) < 30:
                app.selected_tower = tower
                app.message = tower.type_name + " selected. Level " + str(tower.level) + ". U upgrade, X sell."
                return
        app.message = "Towers auto-fire. Click a tower to select it."
        return

def _draw_hud(app):
    drawRect(0, 0, APP_WIDTH, 52, fill=rgb(10, 14, 20), border=None)
    cash = getattr(getattr(app, "economy", None), "cash", 0)
    lives = getattr(getattr(app, "economy", None), "lives", 0)
    bloon_count = len(getattr(app, "bloons", [])) + len(getattr(app, "bloon_spawn_queue", []))
    drawLabel("WAVE " + str(app.wave) + " / " + str(MAX_WAVES), 60, 26, fill="white", size=15, bold=True)
    drawLabel("CASH " + str(cash), 165, 26, fill=rgb(255, 215, 94), size=15, bold=True)
    drawLabel("LIVES " + str(lives), 275, 26, fill=rgb(255, 120, 120), size=15, bold=True)
    drawLabel("BLOONS " + str(bloon_count), 385, 26, fill="white", size=15, bold=True)
    drawLabel("SCORE " + str(app.score), 495, 26, fill="white", size=15, bold=True)
    drawLabel("TOWER " + str(app.tower_hp) + " / " + str(TOWER_MAX_HP), 610, 26, fill="white", size=15, bold=True)
    drawLabel("START WAVE", 940, 26, fill=rgb(255, 215, 94), size=14, bold=True)
    drawRect(850, 8, 180, 34, fill=None, border=rgb(255, 215, 94), borderWidth=2)
    drawRect(0, 52, APP_WIDTH, 26, fill=rgb(10, 14, 20), border=None)
    phase_text = "BUILD" if app.phase == "build" else "WAVE" if app.phase == "wave" else app.phase.upper()
    drawLabel(phase_text + ("  ROOFTOP" if app.on_rooftop else "  GROUND"), 70, 66, fill=rgb(255, 215, 94), size=13, bold=True)
    drawLabel(app.message, 520, 66, fill="white", size=13)
    drawRect(0, 78, APP_WIDTH, 20, fill=rgb(10, 14, 20), border=None)
    drawLabel("1 Dart $200  2 Tack $250  3 Sniper $350  4 Bomb $500  5 Ice $300  |  Selected " + str(getattr(app, "selected_tower_type", "dart")) + "  Target " + str(getattr(app, "target_mode", "first")) + "  T target  U upgrade  X sell", 525, 88, fill="white", size=12)
    if app.showHelp:
        drawRect(0, APP_HEIGHT - 30, APP_WIDTH, 30, fill=rgb(10, 14, 20), border=None)
        drawLabel("WASD move  Arrows pan camera on rooftop  B build  ENTER start wave  Click fire / build  H help  M mute  R restart", 525, APP_HEIGHT - 15, fill="white", size=12)


def _draw_path_overlay(app):
    # Path is tiles, one drawRect per tile, never one big bar
    # Snake (1,3)-(28,3)-(28,13)-(5,13)-(5,17)-(28,17) in tile coords
    ts = globals().get("TILE_SIZE", 48)
    camx = getattr(app, "cameraX", 0) or 0
    camy = getattr(app, "cameraY", 0) or 0
    if hasattr(app, "camX"):
        camx = app.camX or 0
    if hasattr(app, "camY"):
        camy = app.camY or 0
    building = set()
    for bx in range(13, 17):
        for by in range(8, 12):
            building.add((bx, by))
    tiles = []
    for x in range(1, 29):
        tiles.append((x, 3))
    for y in range(3, 14):
        tiles.append((28, y))
    for x in range(5, 29):
        tiles.append((x, 13))
    for y in range(13, 18):
        tiles.append((5, y))
    for x in range(5, 29):
        tiles.append((x, 17))
    seen = set()
    for (tx, ty) in tiles:
        if (tx, ty) in seen:
            continue
        seen.add((tx, ty))
        if (tx, ty) in building:
            continue
        px = tx * ts - camx
        py = ty * ts - camy
        drawRect(px, py, ts, ts, fill="tan", border="saddlebrown", borderWidth=2)
        drawRect(px + 4, py + 4, ts - 8, ts - 8, fill="#D2B48C", border=None)

def _draw_building_tiles(app):
    # Building is tiles, one drawRect per tile, drawn after path so it stays on top
    ts = globals().get("TILE_SIZE", 48)
    camx = getattr(app, "cameraX", 0) or 0
    camy = getattr(app, "cameraY", 0) or 0
    if hasattr(app, "camX"):
        camx = app.camX or 0
    if hasattr(app, "camY"):
        camy = app.camY or 0
    # Outer building 13-16, 8-11, TOP 14-15, 9-10, DOOR 15, 11
    for bx in range(13, 17):
        for by in range(8, 12):
            px = bx * ts - camx
            py = by * ts - camy
            if (bx, by) == (15, 11):
                drawRect(px, py, ts, ts, fill="tan", border="saddlebrown", borderWidth=3)
                drawRect(px + 8, py + 8, ts - 16, ts - 16, fill="saddlebrown", border=None)
            elif bx in (14, 15) and by in (9, 10):
                drawRect(px, py, ts, ts, fill="#4A4A5A", border="gold", borderWidth=2)
            else:
                drawRect(px, py, ts, ts, fill="gray", border="black", borderWidth=2)


def _draw_battlefield_from_layout(app):
    layout = TOWER_LAYOUT_SET.get_layout("battlefield")
    for ty in range(layout.height()):
        for tx in range(layout.width()):
            kind = layout.kind_at(tx, ty)
            if kind == "ground":
                continue
            px = tx * TILE - app.cameraX
            py = ty * TILE - app.cameraY
            if kind == "road" or kind == "path":
                drawRect(px, py, TILE, TILE, fill="tan", border="saddlebrown", borderWidth=2)
                drawRect(px + 4, py + 4, TILE - 8, TILE - 8, fill="#D2B48C", border=None)
            elif kind == "building":
                drawRect(px, py, TILE, TILE, fill="#8D8D8D", border="black", borderWidth=2)
            elif kind == "door":
                drawRect(px, py, TILE, TILE, fill="tan", border="saddlebrown", borderWidth=3)
            elif kind == "water":
                drawRect(px, py, TILE, TILE, fill="#2E7CF6", border="#1A4FA0", borderWidth=2)
            elif kind == "quicksand":
                drawRect(px, py, TILE, TILE, fill="#E8C85A", border="#B89A2E", borderWidth=2)
            elif kind == "bush":
                left = layout.kind_at(tx - 1, ty)
                right = layout.kind_at(tx + 1, ty)
                if left == "road" or left == "path" or right == "road" or right == "path":
                    drawRect(px, py, TILE, TILE, fill="tan", border="saddlebrown", borderWidth=2)
                drawCircle(px + 35, py + 40, 24, fill="darkgreen", border="green", borderWidth=2)
            elif kind == "tree":
                drawRect(px + 28, py + 36, 14, 30, fill="saddlebrown", border=None)
                drawCircle(px + 35, py + 28, 26, fill="forestgreen", border="darkgreen", borderWidth=2)
            elif kind == "hedge":
                drawRect(px + 4, py + 14, TILE - 8, 42, fill="green", border="darkgreen", borderWidth=2)
            elif kind == "fence":
                drawRect(px + 4, py + 28, TILE - 8, 12, fill="saddlebrown", border="black", borderWidth=1)
            elif kind == "plant":
                drawCircle(px + 35, py + 32, 14, fill="limegreen", border=None)
            elif kind == "campfire":
                drawCircle(px + 35, py + 32, 16, fill="orange", border="red", borderWidth=2)
            elif kind == "rock_wall":
                drawRect(px, py, TILE, TILE, fill="#6E6E6E", border="black", borderWidth=2)

def redrawAll(app):

    if app.loading:
        drawRect(0, 0, APP_WIDTH, APP_HEIGHT, fill=rgb(18, 22, 28), border=None)
        drawLabel("Loading tower defense.", 525, 320, fill="white", size=22, bold=True)
        drawLabel(app.labStatus, 525, 360, fill="white", size=14)
        return
    drawRect(0, 0, APP_WIDTH, APP_HEIGHT, fill=rgb(34, 120, 45), border=None)
    start_tx = int(app.cameraX // TILE)
    end_tx = int((app.cameraX + APP_WIDTH) // TILE) + 1
    start_ty = int(app.cameraY // TILE)
    end_ty = int((app.cameraY + APP_HEIGHT) // TILE) + 1
    for ty in range(start_ty, end_ty + 1):
        for tx in range(start_tx, end_tx + 1):
            if tx < 0 or tx >= WORLD_W // TILE or ty < 0 or ty >= WORLD_H // TILE:
                continue
            sx = tx * TILE - app.cameraX
            sy = ty * TILE - app.cameraY
            if (tx + ty) % 2 == 0:
                fill = rgb(40, 135, 55)
            else:
                fill = rgb(34, 120, 45)
            drawRect(sx, sy, TILE, TILE, fill=fill, border=None)
    tower_sx = TOWER_X0 - app.cameraX
    tower_sy = TOWER_Y0 - app.cameraY
    _draw_battlefield_from_layout(app)
    drawRect(tower_sx, tower_sy, TOWER_W, TOWER_H, fill=rgb(120, 120, 130), border=rgb(60, 60, 70), borderWidth=3)
    for _tile in app.tower_tiles.values():
        _tsx = _tile["x"] - TILE // 2 - app.cameraX
        _tsy = _tile["y"] - TILE // 2 - app.cameraY
        drawRect(_tsx, _tsy, TILE, TILE, fill=rgb(120, 120, 130), border=rgb(30, 30, 40), borderWidth=2)
    drawLabel("TOWER", TOWER_CX - app.cameraX, TOWER_CY - 120 - app.cameraY, fill="white", size=20, bold=True)
    roof_sx = ROOFTOP_X0 - app.cameraX
    roof_sy = ROOFTOP_Y0 - app.cameraY
    drawRect(roof_sx, roof_sy, ROOFTOP_X1 - ROOFTOP_X0, ROOFTOP_Y1 - ROOFTOP_Y0, fill=rgb(70, 70, 80), border=rgb(255, 215, 94), borderWidth=3)
    drawLabel("TOP", TOWER_CX - app.cameraX, (ROOFTOP_Y0 + ROOFTOP_Y1) // 2 - app.cameraY, fill=rgb(255, 215, 94), size=14, bold=True)
    door_sx = DOOR_X0 - app.cameraX
    door_sy = DOOR_Y0 - app.cameraY
    drawRect(door_sx - 6, door_sy - 6, DOOR_X1 - DOOR_X0 + 12, DOOR_Y1 - DOOR_Y0 + 12, fill=rgb(255, 215, 94), border=rgb(60, 30, 0), borderWidth=4)
    drawRect(door_sx + 8, door_sy + 8, DOOR_X1 - DOOR_X0 - 16, DOOR_Y1 - DOOR_Y0 - 16, fill=rgb(90, 50, 20), border=rgb(255, 215, 94), borderWidth=2)
    drawLabel("DOOR", (DOOR_X0 + DOOR_X1) // 2 - app.cameraX, (DOOR_Y0 + DOOR_Y1) // 2 - app.cameraY, fill="white", size=14, bold=True)
    drawLabel("ENTER", (DOOR_X0 + DOOR_X1) // 2 - app.cameraX, DOOR_Y1 + 16 - app.cameraY, fill=rgb(255, 215, 94), size=13, bold=True)
    for wall in app.walls:
        sx = wall["x"] - app.cameraX
        sy = wall["y"] - app.cameraY
        if wall["hp"] == 3:
            fill = rgb(180, 220, 255)
        elif wall["hp"] == 2:
            fill = rgb(255, 170, 60)
        else:
            fill = rgb(255, 80, 80)
        drawRect(sx - 30, sy - 30, 60, 60, fill=fill, border=rgb(30, 30, 40), borderWidth=2)
        drawLabel(str(wall["hp"]), sx, sy, fill="black", size=16, bold=True)
    for invader in app.invaders:
        sx = invader["x"] - app.cameraX
        sy = invader["y"] - app.cameraY
        sheet = app.invaderSheets.get(invader["kind"]) if app.invaderSheets else None
        if sheet is not None:
            try:
                spritesheet_ext.draw_frame(sheet, _invader_frame_index(invader), sx, sy, 64, 64)
            except Exception:
                drawRect(sx - 28, sy - 28, 56, 56, fill=rgb(200, 40, 80), border=None)
        else:
            drawRect(sx - 28, sy - 28, 56, 56, fill=rgb(200, 40, 80), border=None)
        drawRect(sx - 24, sy - 44, 48, 6, fill=rgb(20, 20, 20), border=None)
        hp_w = 48 * invader["hp"] // invader["max_hp"]
        drawRect(sx - 24, sy - 44, hp_w, 6, fill=rgb(255, 60, 60), border=None)
    player_sx = app.playerX - app.cameraX
    player_sy = app.playerY - app.cameraY
    if app.sprite is not None and app.sheet is not None:
        try:
            pass
            spritesheet_ext.draw_sprite(app.sprite, player_sx, player_sy, 64, 64)
        except Exception:
            drawRect(player_sx - 24, player_sy - 24, 48, 48, fill=rgb(255, 220, 40), border=None)
    else:
        drawRect(player_sx - 24, player_sy - 24, 48, 48, fill=rgb(255, 220, 40), border=None)
    try:
        app.effects.draw(app.cameraX, app.cameraY)
    except Exception as exc:
        if len(app.labErrors) < 5:
            app.labErrors.append("effects draw failed: " + str(exc))
    for tower in getattr(app, "towers", []):
        sx = tower.x - app.cameraX
        sy = tower.y - app.cameraY
        if tower is getattr(app, "selected_tower", None):
            drawCircle(sx, sy, tower.range, fill=None, border=rgb(255, 255, 255), borderWidth=2)
        if tower.type_name == "dart":
            fill = rgb(140, 90, 50)
            label = "D"
        elif tower.type_name == "tack":
            fill = rgb(120, 120, 130)
            label = "T"
        elif tower.type_name == "sniper":
            fill = rgb(60, 140, 60)
            label = "S"
        elif tower.type_name == "bomb":
            fill = rgb(30, 30, 30)
            label = "B"
        elif tower.type_name == "ice":
            fill = rgb(170, 220, 255)
            label = "I"
        else:
            fill = rgb(200, 200, 200)
            label = "?"
        drawCircle(sx, sy, 22, fill=fill, border=rgb(20, 20, 20), borderWidth=2)
        drawLabel(label, sx, sy, fill="white", size=16, bold=True)
        drawLabel(str(tower.level), sx, sy + 30, fill="white", size=11, bold=True)
    _BLOON_COLORS = {"red": rgb(255, 60, 60), "blue": rgb(60, 120, 255), "green": rgb(60, 200, 80), "yellow": rgb(255, 220, 40), "pink": rgb(255, 120, 200), "black": rgb(30, 30, 30), "white": rgb(240, 240, 240), "lead": rgb(120, 120, 120), "zebra": rgb(240, 240, 240), "rainbow": rgb(255, 120, 200), "ceramic": rgb(170, 110, 60), "moab": rgb(60, 120, 255)}
    for bloon in getattr(app, "bloons", []):
        sx = getattr(bloon, "x", 0) - app.cameraX
        sy = getattr(bloon, "y", 0) - app.cameraY
        radius = getattr(bloon, "radius", 14)
        if getattr(bloon, "type_name", "") == "moab":
            radius = 30
        fill = _BLOON_COLORS.get(getattr(bloon, "type_name", ""), rgb(255, 60, 60))
        drawCircle(sx, sy, radius, fill=fill, border=rgb(20, 20, 20), borderWidth=2)
        drawCircle(sx - radius // 3, sy - radius // 3, max(3, radius // 4), fill=rgb(255, 255, 255), border=None)
    _draw_hud(app)
    if app.phase == "victory":
        drawRect(150, 250, 750, 200, fill=rgb(10, 14, 20), border=rgb(255, 215, 94), borderWidth=3)
        drawLabel("VICTORY", 525, 310, fill=rgb(255, 215, 94), size=32, bold=True)
        drawLabel("Tower defended. Score " + str(app.score) + ". Press ENTER to play again.", 525, 360, fill="white", size=16)
    if app.phase == "defeat":
        drawRect(150, 250, 750, 200, fill=rgb(10, 14, 20), border=rgb(255, 60, 60), borderWidth=3)
        drawLabel("TOWER FALLEN", 525, 310, fill=rgb(255, 60, 60), size=32, bold=True)
        drawLabel("Score " + str(app.score) + ". Press ENTER to try again.", 525, 360, fill="white", size=16)
    if len(app.labErrors) > 0:
        drawRect(0, 102, APP_WIDTH, 22, fill=rgb(10, 14, 20), border=None)
        drawLabel(app.labErrors[-1], 525, 113, fill=rgb(255, 120, 120), size=11)

def main():
    runApp(APP_WIDTH, APP_HEIGHT)

main()
