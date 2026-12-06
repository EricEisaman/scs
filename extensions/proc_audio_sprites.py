"""SCS extension: proc_audio_sprites. Clean sound definitions and control
API for sprite apps, built ON TOP of extensions/proc_audio.py core.
Does not modify proc_audio.py. One audio path only: this module calls
the core engine, apps call this module. No timeouts. No fakes.
No fallbacks. No second audio system.
"""
try:
    from extensions.proc_audio import Patch, AudioEngine, sfx as base_sfx
except Exception:
    try:
        from proc_audio import Patch, AudioEngine, sfx as base_sfx
    except Exception:
        from .proc_audio import Patch, AudioEngine, sfx as base_sfx

class SpriteAudioError(Exception):
    def __init__(self, message, code="proc_audio_sprites_error"):
        super(SpriteAudioError, self).__init__(message)
        self.message = message
        self.code = code

def _require_str(value, name):
    if type(value) is not str:
        raise SpriteAudioError("%s must be a str, got %r." % (name, value))
    return value

def _require_bool(value, name):
    if type(value) is not bool:
        raise SpriteAudioError("%s must be a bool, got %r." % (name, value))
    return value

def _require_int(value, name):
    if type(value) is not int:
        raise SpriteAudioError("%s must be an int, got %r." % (name, value))
    return value

SPRITE_SOUNDS = {
    "footstep_grass": "character.footstep_grass",
    "footstep_stone": "character.footstep_stone",
    "footstep_wood": "character.footstep_stone",
    "footstep_quicksand": "character.footstep_grass",
    "door_open": "scifi.portal_open",
    "door_close": "scifi.portal_open",
    "door": "scifi.portal_open",
    "campfire": "ui.coin_pickup",
    "campfire_warm": "ui.coin_pickup",
    "quicksand": "weapon.explosion_small",
    "pickup": "ui.coin_pickup",
    "coin": "ui.coin_pickup",
    "ui_click": "ui.hover",
    "ui_hover": "ui.hover",
    "portal": "scifi.portal_open",
}

FOOTSTEP_BY_GROUND = {
    "road": "footstep_stone",
    "path": "footstep_stone",
    "floor_stone": "footstep_stone",
    "floor_wood": "footstep_wood",
    "grass": "footstep_grass",
    "grass_dark": "footstep_grass",
    "quicksand": "footstep_quicksand",
    "water": "footstep_grass",
}

TRIGGER_SOUND_BY_KIND = {
    "door": "door_open",
    "campfire": "campfire",
    "quicksand": "quicksand",
}

def footstep_for_ground(ground):
    _require_str(ground, "ground")
    if ground in FOOTSTEP_BY_GROUND:
        return FOOTSTEP_BY_GROUND[ground]
    return "footstep_grass"

def preset_for_sprite_sound(name):
    _require_str(name, "sound name")
    if name == "":
        raise SpriteAudioError("Sound name must not be empty.")
    if name in SPRITE_SOUNDS:
        return SPRITE_SOUNDS[name]
    if "." in name:
        return name
    raise SpriteAudioError(
        "Unknown sprite sound %r. Known sounds are %s." % (name, sorted(SPRITE_SOUNDS.keys()))
    )

def sound_for_trigger(trigger_kind, trigger_sound=""):
    if type(trigger_sound) is str and trigger_sound != "":
        return trigger_sound
    _require_str(trigger_kind, "trigger kind")
    if trigger_kind in TRIGGER_SOUND_BY_KIND:
        return TRIGGER_SOUND_BY_KIND[trigger_kind]
    if trigger_kind == "":
        raise SpriteAudioError("Trigger kind and sound are both empty.")
    return trigger_kind

class SpriteAudio(object):
    def __init__(self, engine=None, sfx=None, muted=False):
        self._engine = engine
        self._sfx = sfx
        self._muted = _require_bool(muted, "muted")
        self._initialized = False
        self._footstep_count = 0

    def init(self, quality="high", seed=90210, master_db=-4):
        _require_str(quality, "quality")
        _require_int(seed, "seed")
        if type(master_db) not in (int, float):
            raise SpriteAudioError("master_db must be a number.")
        if self._sfx is None:
            self._sfx = base_sfx
        if self._sfx is None:
            raise SpriteAudioError("No proc_audio sfx available.")
        self._sfx.init(quality=quality, seed=seed, master_db=master_db)
        try:
            self._engine = self._sfx._get_engine()
        except Exception as exc:
            raise SpriteAudioError("Sprite audio engine failed: " + str(exc))
        self._initialized = True
        return self

    @property
    def engine(self):
        return self._engine

    @property
    def sfx(self):
        return self._sfx

    @property
    def muted(self):
        return self._muted

    @property
    def initialized(self):
        return self._initialized

    def resume(self):
        if self._sfx is None:
            raise SpriteAudioError("Sprite audio is not initialized.")
        self._sfx.resume()

    def set_muted(self, muted):
        self._muted = _require_bool(muted, "muted")
        return self._muted

    def toggle_muted(self):
        self._muted = not self._muted
        return self._muted

    def set_volume(self, bus, db):
        _require_str(bus, "bus")
        if type(db) not in (int, float):
            raise SpriteAudioError("db must be a number.")
        if self._sfx is None:
            raise SpriteAudioError("Sprite audio is not initialized.")
        self._sfx.set_volume(bus, db)

    def mute_bus(self, bus, mute=True):
        _require_str(bus, "bus")
        _require_bool(mute, "mute")
        if self._sfx is None:
            raise SpriteAudioError("Sprite audio is not initialized.")
        self._sfx.mute(bus, mute)

    def play(self, name, seed=1):
        _require_str(name, "sound name")
        _require_int(seed, "seed")
        if self._muted:
            return False
        if self._sfx is None or not self._initialized:
            raise SpriteAudioError(
                "Sprite audio play %r called before init. Call init first." % (name,)
            )
        preset = preset_for_sprite_sound(name)
        self._sfx.play(preset, seed=seed)
        return True

    def play_footstep(self, ground, seed=1, speed=1.0, foot=None):
        _require_str(ground, "ground")
        _require_int(seed, "seed")
        if self._muted:
            return False
        if self._sfx is None or not self._initialized:
            raise SpriteAudioError("Sprite audio play_footstep called before init. Call init first.")
        if ground in ("road", "path", "floor_stone", "floor_wood"):
            surface = "stone"
        else:
            surface = "grass"
        if foot is None:
            foot = "left" if (self._footstep_count % 2 == 0) else "right"
        self._footstep_count += 1
        self._sfx.play_footstep(surface, seed=seed, speed=speed, foot=foot)
        return True

    def play_door(self, seed=1):
        return self.play("door_open", seed=seed)

    def play_campfire(self, seed=1):
        return self.play("campfire", seed=seed)

    def play_quicksand(self, seed=1):
        return self.play("quicksand", seed=seed)

    def play_pickup(self, seed=1):
        return self.play("pickup", seed=seed)

    def play_ui_click(self, seed=1):
        return self.play("ui_click", seed=seed)

    def play_trigger(self, trigger_kind, trigger_sound="", seed=1):
        name = sound_for_trigger(trigger_kind, trigger_sound)
        return self.play(name, seed=seed)

    def play_event(self, event, seed=1):
        if type(event) is not dict:
            raise SpriteAudioError("Event must be a dict with kind or sound.")
        kind = event.get("kind", "")
        sound = event.get("sound", "")
        if type(sound) is str and sound != "":
            return self.play(sound, seed=seed)
        if type(kind) is str and kind != "":
            if kind == "door":
                return self.play_door(seed=seed)
            if kind == "campfire":
                return self.play_campfire(seed=seed)
            if kind == "quicksand":
                return self.play_quicksand(seed=seed)
            return self.play(kind, seed=seed)
        raise SpriteAudioError("Event has no kind or sound.")

    def status(self):
        return {
            "initialized": self._initialized,
            "muted": self._muted,
            "engine": self._engine is not None,
            "sfx": self._sfx is not None,
            "sounds": sorted(SPRITE_SOUNDS.keys()),
        }

sprite_audio = SpriteAudio()

def create_sprite_audio(muted=False):
    return SpriteAudio(muted=muted)

def init_sprite_audio(quality="high", seed=90210, master_db=-4, muted=False):
    global sprite_audio
    sprite_audio = SpriteAudio(muted=muted)
    sprite_audio.init(quality=quality, seed=seed, master_db=master_db)
    return sprite_audio

def play_sprite_sound(name, seed=1):
    return sprite_audio.play(name, seed=seed)
