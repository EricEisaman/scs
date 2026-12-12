"""Sprite effects for SCS apps.

Missile shots, explosion effects, and fire effects built on
extensions.spritesheet. This extension is app agnostic. It owns no
game rules, no scoring, and no audio. The app decides when to spawn
an effect and what a collision means.

Measured sheet sizes, verified in apps/assets:
  blue-blast.png 32x288, 1 col by 9 rows, 32x32 frames
  pink-blast.png 32x288, 1 col by 9 rows, 32x32 frames
  explosion-effect-1.png 320x64, 5 cols by 1 row, 64x64 frames
  fire-effect.png 160x32, 5 cols by 1 row, 32x32 frames
"""

import math
from scs import drawImage
import extensions.spritesheet as spritesheet_ext

class EffectError(Exception):
    def __init__(self, message, code="sprite_effects_error"):
        super().__init__(message)
        self.message = message
        self.code = code

def _require_int(value, name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise EffectError(name + " must be an int, got %r." % (value,), code="bad_metadata")
    return value

def _require_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EffectError(name + " must be a number, got %r." % (value,), code="bad_metadata")
    return value

def _require_positive_number(value, name):
    _require_number(value, name)
    if value <= 0:
        raise EffectError(name + " must be positive, got %r." % (value,), code="bad_metadata")
    return value

def _require_str(value, name):
    if not isinstance(value, str) or value == "":
        raise EffectError(name + " must be a non-empty string.", code="bad_metadata")
    return value

def _require_dict(value, name):
    if not isinstance(value, dict):
        raise EffectError(name + " must be a dict, got %r." % (value,), code="bad_metadata")
    return value

SHEET_SPECS = {
    "blue": {
        "file_name": "blue-blast.png",
        "sheet_width": 32,
        "sheet_height": 288,
        "cols": 1,
        "rows": 9,
        "frame_width": 32,
        "frame_height": 32,
        "animation": "fly",
        "frames": [0, 1, 2, 3, 4, 5, 6, 7, 8],
        "fps": 12,
        "loop": True,
    },
    "pink": {
        "file_name": "pink-blast.png",
        "sheet_width": 32,
        "sheet_height": 288,
        "cols": 1,
        "rows": 9,
        "frame_width": 32,
        "frame_height": 32,
        "animation": "fly",
        "frames": [0, 1, 2, 3, 4, 5, 6, 7, 8],
        "fps": 12,
        "loop": True,
    },
    "explosion": {
        "file_name": "explosion-effect-1.png",
        "sheet_width": 320,
        "sheet_height": 64,
        "cols": 5,
        "rows": 1,
        "frame_width": 64,
        "frame_height": 64,
        "animation": "burst",
        "frames": [0, 1, 2, 3, 4],
        "fps": 10,
        "loop": False,
    },
    "fire": {
        "file_name": "fire-effect.png",
        "sheet_width": 160,
        "sheet_height": 32,
        "cols": 5,
        "rows": 1,
        "frame_width": 32,
        "frame_height": 32,
        "animation": "burn",
        "frames": [0, 1, 2, 3, 4],
        "fps": 10,
        "loop": True,
    },
}

async def load_effect_sheets(asset_urls):
    """Load all four effect sheets from explicit URLs.

    asset_urls must map blue, pink, explosion, fire to full URLs.
    Returns a dict of Spritesheet objects keyed by the same names.
    Raises EffectError when a sheet size does not match the measured spec.
    """
    _require_dict(asset_urls, "asset_urls")
    for key in ["blue", "pink", "explosion", "fire"]:
        if key not in asset_urls:
            raise EffectError("asset_urls is missing " + key + ".", code="bad_metadata")
        _require_str(asset_urls[key], "asset_urls[" + key + "]")
    sheets = {}
    for key in ["blue", "pink", "explosion", "fire"]:
        spec = SHEET_SPECS[key]
        url = asset_urls[key]
        sheet_w, sheet_h = await spritesheet_ext.measure_url(url)
        if sheet_w != spec["sheet_width"] or sheet_h != spec["sheet_height"]:
            raise EffectError(
                spec["file_name"] + " measured " + str(sheet_w) + "x" + str(sheet_h) +
                ", expected " + str(spec["sheet_width"]) + "x" + str(spec["sheet_height"]) + ".",
                code="bad_metadata",
            )
        sheet = await spritesheet_ext.Spritesheet.from_url(
            url,
            cols=spec["cols"], rows=spec["rows"],
            frame_width=spec["frame_width"], frame_height=spec["frame_height"],
            margin=0, spacing=0, origin_x=0, origin_y=0,
            animations={
                spec["animation"]: {
                    "frames": spec["frames"],
                    "fps": spec["fps"],
                    "loop": spec["loop"],
                    "pingpong": False,
                },
            },
            transparent_color=None, transparent_tolerance=0,
            transparent_mode="none",
            name=key,
            source_url=url,
            source_kind="effect",
            source_file_name=spec["file_name"],
        )
        sheets[key] = sheet
    return sheets

class Missile:
    """One missile shot. The blast art points up, so draw rotates it."""

    def __init__(self, kind, sheet, x, y, vx, vy, damage, owner, width=32, height=32, radius=12, life_ticks=180, ticks_per_frame=2):
        _require_str(kind, "kind")
        if kind not in ("blue", "pink"):
            raise EffectError("Missile kind must be blue or pink, got " + kind + ".", code="bad_metadata")
        _require_number(x, "x")
        _require_number(y, "y")
        _require_number(vx, "vx")
        _require_number(vy, "vy")
        _require_int(damage, "damage")
        _require_str(owner, "owner")
        self.kind = kind
        self.sheet = sheet
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.damage = damage
        self.owner = owner
        self.width = _require_positive_number(width, "width")
        self.height = _require_positive_number(height, "height")
        self.radius = _require_positive_number(radius, "radius")
        self.life_ticks = _require_int(life_ticks, "life_ticks")
        self.ticks_per_frame = _require_int(ticks_per_frame, "ticks_per_frame")
        self.frames = [0, 1, 2, 3, 4, 5, 6, 7, 8]
        self.age = 0
        self.alive = True
        self.angle_degrees = math.degrees(math.atan2(self.vy, self.vx)) + 90.0

    def frame_index(self):
        step = self.age // self.ticks_per_frame
        return self.frames[step % len(self.frames)]

    def update(self):
        if not self.alive:
            return
        self.age += 1
        self.x += self.vx
        self.y += self.vy
        self.life_ticks -= 1
        if self.life_ticks <= 0:
            self.alive = False

    def distance_to(self, ox, oy):
        dx = self.x - float(ox)
        dy = self.y - float(oy)
        return math.sqrt(dx * dx + dy * dy)

    def to_dict(self):
        return {
            "kind": self.kind,
            "x": self.x,
            "y": self.y,
            "vx": self.vx,
            "vy": self.vy,
            "damage": self.damage,
            "owner": self.owner,
            "age": self.age,
            "alive": self.alive,
            "frame_index": self.frame_index(),
        }

class Explosion:
    """One-shot explosion. Dead after the 5 frame burst plays once."""

    def __init__(self, sheet, x, y, scale=1.0, ticks_per_frame=2):
        _require_number(x, "x")
        _require_number(y, "y")
        self.sheet = sheet
        self.x = float(x)
        self.y = float(y)
        self.scale = _require_positive_number(scale, "scale")
        self.ticks_per_frame = _require_int(ticks_per_frame, "ticks_per_frame")
        self.frames = [0, 1, 2, 3, 4]
        self.width = 64.0 * self.scale
        self.height = 64.0 * self.scale
        self.age = 0
        self.alive = True

    def frame_index(self):
        step = self.age // self.ticks_per_frame
        if step >= len(self.frames):
            return self.frames[-1]
        return self.frames[step]

    def update(self):
        if not self.alive:
            return
        self.age += 1
        step = self.age // self.ticks_per_frame
        if step >= len(self.frames):
            self.alive = False

    def to_dict(self):
        return {"x": self.x, "y": self.y, "scale": self.scale, "age": self.age, "alive": self.alive, "frame_index": self.frame_index()}

class Fire:
    """Looping fire. Dead after ttl_ticks so the app controls burn time."""

    def __init__(self, sheet, x, y, scale=1.0, ttl_ticks=90, ticks_per_frame=3):
        _require_number(x, "x")
        _require_number(y, "y")
        self.sheet = sheet
        self.x = float(x)
        self.y = float(y)
        self.scale = _require_positive_number(scale, "scale")
        self.ttl_ticks = _require_int(ttl_ticks, "ttl_ticks")
        self.ticks_per_frame = _require_int(ticks_per_frame, "ticks_per_frame")
        self.frames = [0, 1, 2, 3, 4]
        self.width = 32.0 * self.scale
        self.height = 32.0 * self.scale
        self.age = 0
        self.alive = True

    def frame_index(self):
        step = self.age // self.ticks_per_frame
        return self.frames[step % len(self.frames)]

    def update(self):
        if not self.alive:
            return
        self.age += 1
        if self.age >= self.ttl_ticks:
            self.alive = False

    def to_dict(self):
        return {"x": self.x, "y": self.y, "scale": self.scale, "age": self.age, "alive": self.alive, "frame_index": self.frame_index()}

class EffectManager:
    """Owns all live missiles, explosions, and fires."""

    def __init__(self):
        self.sheets = {}
        self.missiles = []
        self.explosions = []
        self.fires = []

    def has_sheets(self):
        for key in ["blue", "pink", "explosion", "fire"]:
            if key not in self.sheets:
                return False
        return True

    async def load(self, asset_urls):
        self.sheets = await load_effect_sheets(asset_urls)
        return self.sheets

    def _require_sheets(self):
        if not self.has_sheets():
            raise EffectError("EffectManager has no sheets. Call load first.", code="not_loaded")

    def spawn_missile(self, kind, x, y, target_x, target_y, speed, damage, owner, life_ticks=180):
        self._require_sheets()
        _require_str(kind, "kind")
        if kind not in ("blue", "pink"):
            raise EffectError("Missile kind must be blue or pink, got " + kind + ".", code="bad_metadata")
        _require_number(target_x, "target_x")
        _require_number(target_y, "target_y")
        _require_positive_number(speed, "speed")
        _require_str(owner, "owner")
        dx = float(target_x) - float(x)
        dy = float(target_y) - float(y)
        dist = math.sqrt(dx * dx + dy * dy)
        if dist == 0:
            raise EffectError("Missile target equals start position.", code="bad_metadata")
        vx = dx / dist * float(speed)
        vy = dy / dist * float(speed)
        missile = Missile(kind, self.sheets[kind], x, y, vx, vy, damage, owner, life_ticks=life_ticks)
        self.missiles.append(missile)
        return missile

    def spawn_missile_velocity(self, kind, x, y, vx, vy, damage, owner, life_ticks=180):
        self._require_sheets()
        _require_str(kind, "kind")
        if kind not in ("blue", "pink"):
            raise EffectError("Missile kind must be blue or pink, got " + kind + ".", code="bad_metadata")
        if float(vx) == 0 and float(vy) == 0:
            raise EffectError("Missile velocity must not be zero.", code="bad_metadata")
        missile = Missile(kind, self.sheets[kind], x, y, vx, vy, damage, owner, life_ticks=life_ticks)
        self.missiles.append(missile)
        return missile

    def spawn_explosion(self, x, y, scale=1.0):
        self._require_sheets()
        explosion = Explosion(self.sheets["explosion"], x, y, scale=scale)
        self.explosions.append(explosion)
        return explosion

    def spawn_fire(self, x, y, scale=1.0, ttl_ticks=90):
        self._require_sheets()
        fire = Fire(self.sheets["fire"], x, y, scale=scale, ttl_ticks=ttl_ticks)
        self.fires.append(fire)
        return fire

    def update(self, world_width=None, world_height=None):
        for missile in list(self.missiles):
            missile.update()
            if world_width is not None and world_height is not None:
                margin = 64
                if missile.x < -margin or missile.x > float(world_width) + margin:
                    missile.alive = False
                if missile.y < -margin or missile.y > float(world_height) + margin:
                    missile.alive = False
        for explosion in list(self.explosions):
            explosion.update()
        for fire in list(self.fires):
            fire.update()
        self.missiles = [m for m in self.missiles if m.alive]
        self.explosions = [e for e in self.explosions if e.alive]
        self.fires = [f for f in self.fires if f.alive]
        return self.counts()

    def draw(self, camera_x, camera_y):
        self._require_sheets()
        for missile in self.missiles:
            sx = missile.x - float(camera_x)
            sy = missile.y - float(camera_y)
            drawImage(
                missile.sheet.frame_data_url(missile.frame_index()),
                sx, sy, missile.width, missile.height,
                align="center", rotateAngle=missile.angle_degrees,
            )
        for explosion in self.explosions:
            sx = explosion.x - float(camera_x)
            sy = explosion.y - float(camera_y)
            spritesheet_ext.draw_frame(explosion.sheet, explosion.frame_index(), sx, sy, explosion.width, explosion.height)
        for fire in self.fires:
            sx = fire.x - float(camera_x)
            sy = fire.y - float(camera_y)
            spritesheet_ext.draw_frame(fire.sheet, fire.frame_index(), sx, sy, fire.width, fire.height)

    def clear(self):
        self.missiles = []
        self.explosions = []
        self.fires = []

    def counts(self):
        return {"missiles": len(self.missiles), "explosions": len(self.explosions), "fires": len(self.fires)}

    def to_dict(self):
        return {
            "counts": self.counts(),
            "missiles": [m.to_dict() for m in self.missiles],
            "explosions": [e.to_dict() for e in self.explosions],
            "fires": [f.to_dict() for f in self.fires],
        }
