"""SCS extension: spriteconfig. Easy configuration for sprite characters,
scene elements, and their dynamics. All characters and elements can be
animated. No timeouts. No fakes. No fallbacks. One config path only.
Used by apps/sprites.py and apps/spriteland.py.
"""
import json

class SpriteConfigError(Exception):
    def __init__(self, message, code="spriteconfig_error"):
        super(SpriteConfigError, self).__init__(message)
        self.message = message
        self.code = code

def _require_int(value, name):
    if type(value) is not int:
        raise SpriteConfigError("%s must be an int, got %r." % (name, value))
    return value

def _require_positive_int(value, name):
    _require_int(value, name)
    if value <= 0:
        raise SpriteConfigError("%s must be positive, got %r." % (name, value))
    return value

def _require_nonnegative_int(value, name):
    _require_int(value, name)
    if value < 0:
        raise SpriteConfigError("%s must be non negative, got %r." % (name, value))
    return value

def _require_number(value, name):
    if type(value) not in (int, float):
        raise SpriteConfigError("%s must be a number, got %r." % (name, value))
    return value

def _require_str(value, name):
    if type(value) is not str:
        raise SpriteConfigError("%s must be a str, got %r." % (name, value))
    return value

def _require_bool(value, name):
    if type(value) is not bool:
        raise SpriteConfigError("%s must be a bool, got %r." % (name, value))
    return value

def _require_dict(value, name):
    if type(value) is not dict:
        raise SpriteConfigError("%s must be a dict, got %r." % (name, value))
    return value

def _require_list(value, name):
    if type(value) is not list:
        raise SpriteConfigError("%s must be a list, got %r." % (name, value))
    return value

def _validate_no_unknown(value, allowed, name):
    _require_dict(value, name)
    for key in value:
        if key not in allowed:
            raise SpriteConfigError(
                "%s has unknown key %r. Allowed keys are %s." % (name, key, sorted(allowed))
            )

DYNAMIC_KINDS = [
    "static",
    "bob",
    "pulse",
    "flicker",
    "patrol",
    "wander",
    "spin",
    "shimmer",
    "breathe",
]

ELEMENT_KINDS = [
    "building",
    "tree",
    "bush",
    "plant",
    "hedge",
    "campfire",
    "water",
    "road",
    "path",
    "quicksand",
    "rock_wall",
    "fence",
    "door",
]

DEFAULT_BASE_FRAME = 32
DEFAULT_SCALE = 3.0
DEFAULT_LABEL_DY = -14
DEFAULT_FPS = 12

DEFAULT_WALK_ANIMATIONS = [
    {"name": "walk_down", "frames": "6-8", "fps": 12, "loop": True, "pingpong": False},
    {"name": "walk_up", "frames": "0-2", "fps": 12, "loop": True, "pingpong": False},
    {"name": "walk_left", "frames": "9-11", "fps": 12, "loop": True, "pingpong": False},
    {"name": "walk_right", "frames": "3-5", "fps": 12, "loop": True, "pingpong": False},
]

def parse_frame_spec(spec, name="frames"):
    if type(spec) is int:
        _require_nonnegative_int(spec, name)
        return [spec]
    if type(spec) is list:
        out = []
        for item in spec:
            _require_nonnegative_int(item, name)
            out.append(item)
        if len(out) == 0:
            raise SpriteConfigError("%s needs at least one frame." % (name,))
        return out
    if type(spec) is str:
        text = spec.strip()
        if text == "":
            raise SpriteConfigError("%s must not be empty." % (name,))
        out = []
        for part in text.split(","):
            part = part.strip()
            if part == "":
                continue
            if "-" in part:
                bits = part.split("-")
                if len(bits) != 2:
                    raise SpriteConfigError(
                        "%s range %r must look like 6-8." % (name, part)
                    )
                try:
                    start = int(bits[0].strip())
                    end = int(bits[1].strip())
                except Exception:
                    raise SpriteConfigError(
                        "%s range %r must be integers." % (name, part)
                    )
                if start < 0 or end < start:
                    raise SpriteConfigError(
                        "%s range %r is invalid." % (name, part)
                    )
                for f in range(start, end + 1):
                    out.append(f)
            else:
                try:
                    out.append(int(part))
                except Exception:
                    raise SpriteConfigError(
                        "%s frame %r must be an integer." % (name, part)
                    )
        if len(out) == 0:
            raise SpriteConfigError("%s needs at least one frame." % (name,))
        return out
    raise SpriteConfigError(
        "%s must be an int, a list of ints, or a string like 6-8." % (name,)
    )

def normalize_animations(animations, name="animations"):
    if animations is None:
        return {}
    _require_list(animations, name)
    out = {}
    for entry in animations:
        _require_dict(entry, name + " entry")
        _validate_no_unknown(
            entry,
            ["name", "frames", "fps", "loop", "pingpong", "direction", "tag", "durations"],
            name + " entry",
        )
        anim_name = _require_str(entry.get("name", ""), name + " name")
        if anim_name == "":
            raise SpriteConfigError("%s entry needs a non empty name." % (name,))
        if anim_name in out:
            raise SpriteConfigError("%s name %r is used twice." % (name, anim_name))
        frames = parse_frame_spec(entry.get("frames", []), name + " frames")
        fps = entry.get("fps", DEFAULT_FPS)
        _require_positive_int(fps, name + " fps")
        loop = entry.get("loop", True)
        _require_bool(loop, name + " loop")
        pingpong = entry.get("pingpong", False)
        _require_bool(pingpong, name + " pingpong")
        direction = entry.get("direction", "forward")
        _require_str(direction, name + " direction")
        if direction not in ("forward", "reverse", "pingpong"):
            raise SpriteConfigError(
                "%s direction %r must be forward, reverse, or pingpong." % (name, direction)
            )
        if direction == "pingpong":
            pingpong = True
        tag = entry.get("tag", "")
        _require_str(tag, name + " tag")
        durations = entry.get("durations", None)
        if durations is not None:
            _require_list(durations, name + " durations")
            if len(durations) != len(frames):
                raise SpriteConfigError(
                    "%s durations length must match frames length." % (name,)
                )
        out[anim_name] = {
            "name": anim_name,
            "frames": frames,
            "fps": fps,
            "loop": loop,
            "pingpong": pingpong,
            "direction": direction,
            "tag": tag,
            "durations": durations,
        }
    return out

class DynamicsConfig(object):
    def __init__(self, kind="static", amplitude=0, period_ms=1000, speed=1.0,
                 range_px=0, loop=True, pingpong=False, fps=12,
                 animation_name="", offset_x=0, offset_y=0):
        _require_str(kind, "dynamics kind")
        if kind not in DYNAMIC_KINDS:
            raise SpriteConfigError(
                "Dynamics kind %r is not in %s." % (kind, DYNAMIC_KINDS)
            )
        self.kind = kind
        self.amplitude = _require_number(amplitude, "dynamics amplitude")
        if self.amplitude < 0:
            raise SpriteConfigError("Dynamics amplitude must be non negative.")
        self.period_ms = _require_positive_int(period_ms, "dynamics period_ms")
        self.speed = _require_number(speed, "dynamics speed")
        self.range_px = _require_number(range_px, "dynamics range_px")
        if self.range_px < 0:
            raise SpriteConfigError("Dynamics range_px must be non negative.")
        self.loop = _require_bool(loop, "dynamics loop")
        self.pingpong = _require_bool(pingpong, "dynamics pingpong")
        self.fps = _require_positive_int(fps, "dynamics fps")
        self.animation_name = _require_str(animation_name, "dynamics animation_name")
        self.offset_x = _require_number(offset_x, "dynamics offset_x")
        self.offset_y = _require_number(offset_y, "dynamics offset_y")

    def to_dict(self):
        return {
            "kind": self.kind,
            "amplitude": self.amplitude,
            "period_ms": self.period_ms,
            "speed": self.speed,
            "range_px": self.range_px,
            "loop": self.loop,
            "pingpong": self.pingpong,
            "fps": self.fps,
            "animation_name": self.animation_name,
            "offset_x": self.offset_x,
            "offset_y": self.offset_y,
        }

    @classmethod
    def from_dict(cls, data):
        _require_dict(data, "dynamics")
        _validate_no_unknown(
            data,
            ["kind", "amplitude", "period_ms", "speed", "range_px", "loop",
             "pingpong", "fps", "animation_name", "offset_x", "offset_y"],
            "dynamics",
        )
        return cls(
            kind=data.get("kind", "static"),
            amplitude=data.get("amplitude", 0),
            period_ms=data.get("period_ms", 1000),
            speed=data.get("speed", 1.0),
            range_px=data.get("range_px", 0),
            loop=data.get("loop", True),
            pingpong=data.get("pingpong", False),
            fps=data.get("fps", 12),
            animation_name=data.get("animation_name", ""),
            offset_x=data.get("offset_x", 0),
            offset_y=data.get("offset_y", 0),
        )

def _coerce_dynamics(value, name="dynamics"):
    if value is None:
        return DynamicsConfig(kind="static")
    if type(value) is DynamicsConfig:
        return value
    if type(value) is dict:
        return DynamicsConfig.from_dict(value)
    raise SpriteConfigError("%s must be a dict or DynamicsConfig." % (name,))

class CharacterConfig(object):
    def __init__(self, character_id, label="", url="", file_name="",
                 base_frame=DEFAULT_BASE_FRAME, scale=DEFAULT_SCALE,
                 visual_offset=(0, 0), label_dy=DEFAULT_LABEL_DY,
                 show_shadow=True, speed=4, radius=16,
                 start_x=0, start_y=0, scene_name="", is_npc=False,
                 animations=None, idle_animation="", dynamics=None, tags=None):
        self.character_id = _require_str(character_id, "character_id")
        if self.character_id == "":
            raise SpriteConfigError("character_id must not be empty.")
        self.label = _require_str(label, "character label")
        self.url = _require_str(url, "character url")
        self.file_name = _require_str(file_name, "character file_name")
        self.base_frame = _require_positive_int(base_frame, "character base_frame")
        self.scale = _require_number(scale, "character scale")
        if self.scale <= 0:
            raise SpriteConfigError("Character scale must be positive.")
        if type(visual_offset) not in (list, tuple) or len(visual_offset) != 2:
            raise SpriteConfigError("Character visual_offset must be (x, y).")
        self.visual_offset = (
            _require_number(visual_offset[0], "visual_offset x"),
            _require_number(visual_offset[1], "visual_offset y"),
        )
        self.label_dy = _require_int(label_dy, "character label_dy")
        self.show_shadow = _require_bool(show_shadow, "character show_shadow")
        self.speed = _require_number(speed, "character speed")
        self.radius = _require_positive_int(radius, "character radius")
        self.start_x = _require_number(start_x, "character start_x")
        self.start_y = _require_number(start_y, "character start_y")
        self.scene_name = _require_str(scene_name, "character scene_name")
        self.is_npc = _require_bool(is_npc, "character is_npc")
        if animations is None:
            self.animations = normalize_animations(DEFAULT_WALK_ANIMATIONS)
        else:
            self.animations = normalize_animations(animations)
        self.idle_animation = _require_str(idle_animation, "character idle_animation")
        self.dynamics = _coerce_dynamics(dynamics, "character dynamics")
        if tags is None:
            self.tags = []
        else:
            _require_list(tags, "character tags")
            self.tags = list(tags)

    def animation_names(self):
        return sorted(self.animations.keys())

    def get_animation(self, name):
        _require_str(name, "animation name")
        if name not in self.animations:
            raise SpriteConfigError(
                "Character %r has no animation %r." % (self.character_id, name)
            )
        return self.animations[name]

    def to_dict(self):
        return {
            "character_id": self.character_id,
            "label": self.label,
            "url": self.url,
            "file_name": self.file_name,
            "base_frame": self.base_frame,
            "scale": self.scale,
            "visual_offset": list(self.visual_offset),
            "label_dy": self.label_dy,
            "show_shadow": self.show_shadow,
            "speed": self.speed,
            "radius": self.radius,
            "start_x": self.start_x,
            "start_y": self.start_y,
            "scene_name": self.scene_name,
            "is_npc": self.is_npc,
            "animations": [
                {
                    "name": a["name"],
                    "frames": list(a["frames"]),
                    "fps": a["fps"],
                    "loop": a["loop"],
                    "pingpong": a["pingpong"],
                    "direction": a["direction"],
                    "tag": a["tag"],
                    "durations": a["durations"],
                }
                for a in self.animations.values()
            ],
            "idle_animation": self.idle_animation,
            "dynamics": self.dynamics.to_dict(),
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data):
        _require_dict(data, "character")
        _validate_no_unknown(
            data,
            ["character_id", "label", "url", "file_name", "base_frame", "scale",
             "visual_offset", "label_dy", "show_shadow", "speed", "radius",
             "start_x", "start_y", "scene_name", "is_npc", "animations",
             "idle_animation", "dynamics", "tags"],
            "character",
        )
        return cls(
            character_id=data.get("character_id", ""),
            label=data.get("label", ""),
            url=data.get("url", ""),
            file_name=data.get("file_name", ""),
            base_frame=data.get("base_frame", DEFAULT_BASE_FRAME),
            scale=data.get("scale", DEFAULT_SCALE),
            visual_offset=tuple(data.get("visual_offset", (0, 0))),
            label_dy=data.get("label_dy", DEFAULT_LABEL_DY),
            show_shadow=data.get("show_shadow", True),
            speed=data.get("speed", 4),
            radius=data.get("radius", 16),
            start_x=data.get("start_x", 0),
            start_y=data.get("start_y", 0),
            scene_name=data.get("scene_name", ""),
            is_npc=data.get("is_npc", False),
            animations=data.get("animations", None),
            idle_animation=data.get("idle_animation", ""),
            dynamics=data.get("dynamics", None),
            tags=data.get("tags", []),
        )

class ElementConfig(object):
    def __init__(self, element_id, kind, label="", tiles=None, rect=None,
                 obstacle=True, trigger_id="", trigger_kind="",
                 trigger_sound="", trigger_message="", dynamics=None,
                 animation_name="", fps=DEFAULT_FPS, loop=True, pingpong=False):
        self.element_id = _require_str(element_id, "element_id")
        if self.element_id == "":
            raise SpriteConfigError("element_id must not be empty.")
        _require_str(kind, "element kind")
        if kind not in ELEMENT_KINDS:
            raise SpriteConfigError(
                "Element kind %r is not in %s." % (kind, ELEMENT_KINDS)
            )
        self.kind = kind
        self.label = _require_str(label, "element label")
        if tiles is None:
            self.tiles = []
        else:
            _require_list(tiles, "element tiles")
            self.tiles = list(tiles)
        if rect is None:
            self.rect = None
        else:
            _require_list(rect, "element rect")
            if len(rect) != 4:
                raise SpriteConfigError("Element rect must be [tx, ty, w, h].")
            self.rect = list(rect)
        self.obstacle = _require_bool(obstacle, "element obstacle")
        self.trigger_id = _require_str(trigger_id, "element trigger_id")
        self.trigger_kind = _require_str(trigger_kind, "element trigger_kind")
        self.trigger_sound = _require_str(trigger_sound, "element trigger_sound")
        self.trigger_message = _require_str(trigger_message, "element trigger_message")
        self.dynamics = _coerce_dynamics(dynamics, "element dynamics")
        self.animation_name = _require_str(animation_name, "element animation_name")
        self.fps = _require_positive_int(fps, "element fps")
        self.loop = _require_bool(loop, "element loop")
        self.pingpong = _require_bool(pingpong, "element pingpong")

    def to_dict(self):
        return {
            "element_id": self.element_id,
            "kind": self.kind,
            "label": self.label,
            "tiles": list(self.tiles),
            "rect": list(self.rect) if self.rect is not None else None,
            "obstacle": self.obstacle,
            "trigger_id": self.trigger_id,
            "trigger_kind": self.trigger_kind,
            "trigger_sound": self.trigger_sound,
            "trigger_message": self.trigger_message,
            "dynamics": self.dynamics.to_dict(),
            "animation_name": self.animation_name,
            "fps": self.fps,
            "loop": self.loop,
            "pingpong": self.pingpong,
        }

    @classmethod
    def from_dict(cls, data):
        _require_dict(data, "element")
        _validate_no_unknown(
            data,
            ["element_id", "kind", "label", "tiles", "rect", "obstacle",
             "trigger_id", "trigger_kind", "trigger_sound", "trigger_message",
             "dynamics", "animation_name", "fps", "loop", "pingpong"],
            "element",
        )
        return cls(
            element_id=data.get("element_id", ""),
            kind=data.get("kind", "tree"),
            label=data.get("label", ""),
            tiles=data.get("tiles", []),
            rect=data.get("rect", None),
            obstacle=data.get("obstacle", True),
            trigger_id=data.get("trigger_id", ""),
            trigger_kind=data.get("trigger_kind", ""),
            trigger_sound=data.get("trigger_sound", ""),
            trigger_message=data.get("trigger_message", ""),
            dynamics=data.get("dynamics", None),
            animation_name=data.get("animation_name", ""),
            fps=data.get("fps", DEFAULT_FPS),
            loop=data.get("loop", True),
            pingpong=data.get("pingpong", False),
        )

class SpriteConfig(object):
    def __init__(self, name="", characters=None, elements=None):
        self.name = _require_str(name, "sprite config name")
        self.characters = {}
        self.elements = {}
        if characters is not None:
            _require_list(characters, "characters")
            for entry in characters:
                self.add_character(entry)
        if elements is not None:
            _require_list(elements, "elements")
            for entry in elements:
                self.add_element(entry)

    def add_character(self, entry):
        if type(entry) is dict:
            cfg = CharacterConfig.from_dict(entry)
        elif type(entry) is CharacterConfig:
            cfg = entry
        else:
            raise SpriteConfigError("Character entry must be dict or CharacterConfig.")
        if cfg.character_id in self.characters:
            raise SpriteConfigError(
                "Character %r is already in config." % (cfg.character_id,)
            )
        self.characters[cfg.character_id] = cfg
        return cfg

    def add_element(self, entry):
        if type(entry) is dict:
            cfg = ElementConfig.from_dict(entry)
        elif type(entry) is ElementConfig:
            cfg = entry
        else:
            raise SpriteConfigError("Element entry must be dict or ElementConfig.")
        if cfg.element_id in self.elements:
            raise SpriteConfigError(
                "Element %r is already in config." % (cfg.element_id,)
            )
        self.elements[cfg.element_id] = cfg
        return cfg

    def get_character(self, character_id):
        _require_str(character_id, "character_id")
        if character_id not in self.characters:
            raise SpriteConfigError("No character %r in config." % (character_id,))
        return self.characters[character_id]

    def get_element(self, element_id):
        _require_str(element_id, "element_id")
        if element_id not in self.elements:
            raise SpriteConfigError("No element %r in config." % (element_id,))
        return self.elements[element_id]

    def character_ids(self):
        return sorted(self.characters.keys())

    def element_ids(self):
        return sorted(self.elements.keys())

    def to_dict(self):
        return {
            "name": self.name,
            "characters": [c.to_dict() for c in self.characters.values()],
            "elements": [e.to_dict() for e in self.elements.values()],
        }

    def to_json(self):
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data):
        _require_dict(data, "sprite config")
        _validate_no_unknown(data, ["name", "characters", "elements"], "sprite config")
        return cls(
            name=data.get("name", ""),
            characters=data.get("characters", []),
            elements=data.get("elements", []),
        )

    @classmethod
    def from_json(cls, text):
        _require_str(text, "sprite config json")
        try:
            data = json.loads(text)
        except Exception as exc:
            raise SpriteConfigError("Sprite config json failed: " + str(exc))
        return cls.from_dict(data)

def make_character(character_id, label="", url="", **kw):
    kw["character_id"] = character_id
    kw["label"] = label
    kw["url"] = url
    return CharacterConfig.from_dict(kw)

def make_element(element_id, kind, label="", **kw):
    kw["element_id"] = element_id
    kw["kind"] = kind
    kw["label"] = label
    return ElementConfig.from_dict(kw)

def default_sprite_config():
    cfg = SpriteConfig(name="sprites")
    cfg.add_character({
        "character_id": "player",
        "label": "Charizard",
        "url": "apps/assets/charizard-spritesheet.png",
        "file_name": "charizard-spritesheet.png",
        "scale": 3.0,
        "label_dy": -14,
        "is_npc": False,
    })
    cfg.add_character({
        "character_id": "npc_1",
        "label": "Pikachu",
        "url": "apps/assets/pikachu-spritesheet.png",
        "file_name": "pikachu-spritesheet.png",
        "scale": 3.0,
        "label_dy": -14,
        "is_npc": True,
    })
    cfg.add_character({
        "character_id": "npc_2",
        "label": "Jigglypuff",
        "url": "apps/assets/jigglypuff-spritesheet.png",
        "file_name": "jigglypuff-spritesheet.png",
        "scale": 3.0,
        "label_dy": -14,
        "is_npc": True,
    })
    return cfg
