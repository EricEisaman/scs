"""Tower types, targeting, upgrades, and sell for tower defense.

App agnostic. Owns no rendering, no audio, no game loop. The app
decides placement, collision, and projectile spawn. This extension
decides cost, range, fire rate, damage, pierce, which bloon a tower
targets, what an upgrade changes, and sell value.
"""

class TowerError(Exception):
    def __init__(self, message, code="towers_error"):
        super().__init__(message)
        self.message = message
        self.code = code

def _require_int(value, name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TowerError(name + " must be an int, got %r." % (value,), code="bad_metadata")
    return value

def _require_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TowerError(name + " must be a number, got %r." % (value,), code="bad_metadata")
    return value

def _require_str(value, name):
    if not isinstance(value, str) or value == "":
        raise TowerError(name + " must be a non-empty string.", code="bad_metadata")
    return value

TOWER_TYPES = {
    "dart": {"cost": 200, "range": 180, "cooldown": 30, "damage": 1, "pierce": 1, "projectile_speed": 12, "damage_type": "sharp", "projectiles": 1, "splash": 0, "freeze_ticks": 0, "radius": 20},
    "tack": {"cost": 360, "range": 160, "cooldown": 70, "damage": 1, "pierce": 1, "projectile_speed": 8, "damage_type": "sharp", "projectiles": 8, "splash": 0, "freeze_ticks": 0, "radius": 20},
    "sniper": {"cost": 380, "range": 10000, "cooldown": 90, "damage": 2, "pierce": 1, "projectile_speed": 30, "damage_type": "sharp", "projectiles": 1, "splash": 0, "freeze_ticks": 0, "radius": 20},
    "bomb": {"cost": 650, "range": 200, "cooldown": 75, "damage": 1, "pierce": 20, "projectile_speed": 10, "damage_type": "bomb", "projectiles": 1, "splash": 45, "freeze_ticks": 0, "radius": 22},
    "ice": {"cost": 300, "range": 170, "cooldown": 80, "damage": 1, "pierce": 30, "projectile_speed": 10, "damage_type": "freeze", "projectiles": 1, "splash": 0, "freeze_ticks": 60, "radius": 20},
}

UPGRADES = {
    "dart": {
        "top": [
            {"name": "Sharp Shots", "cost": 140, "pierce": 1},
            {"name": "Razor Sharp", "cost": 220, "pierce": 1, "range": 10},
            {"name": "Spike-o-pult", "cost": 350, "damage": 1, "pierce": 2, "cooldown": 10, "range": 10},
        ],
        "middle": [
            {"name": "Quick Shots", "cost": 100, "cooldown": -4},
            {"name": "Very Quick Shots", "cost": 190, "cooldown": -5},
            {"name": "Triple Shot", "cost": 400, "projectiles": 2, "cooldown": 5},
        ],
        "bottom": [
            {"name": "Long Range Darts", "cost": 90, "range": 15},
            {"name": "Enhanced Eyesight", "cost": 120, "range": 15, "damage_type": "sharp"},
            {"name": "Crossbow", "cost": 800, "damage": 2, "range": 20, "cooldown": -5},
        ],
    },
    "tack": {
        "top": [
            {"name": "Faster Shooting", "cost": 150, "cooldown": -10},
            {"name": "Even Faster Shooting", "cost": 350, "cooldown": -10},
            {"name": "Tack Sprayer", "cost": 600, "projectiles": 4, "cooldown": 10},
        ],
        "middle": [
            {"name": "Longer Range", "cost": 100, "range": 10},
            {"name": "Super Range", "cost": 225, "range": 10},
            {"name": "Blade Shooter", "cost": 550, "damage": 1, "pierce": 1},
        ],
        "bottom": [
            {"name": "Tack Awinder", "cost": 200, "projectiles": 2},
            {"name": "Tack Spinner", "cost": 500, "cooldown": -8, "projectiles": 2},
            {"name": "Overdrive", "cost": 1200, "cooldown": -20, "projectiles": 2},
        ],
    },
    "sniper": {
        "top": [
            {"name": "Full Metal Jacket", "cost": 350, "damage": 1},
            {"name": "Large Calibre", "cost": 1500, "damage": 2},
            {"name": "Deadly Precision", "cost": 2500, "damage": 4},
        ],
        "middle": [
            {"name": "Faster Firing", "cost": 350, "cooldown": -15},
            {"name": "Even Faster Firing", "cost": 350, "cooldown": -15},
            {"name": "Semi-Automatic", "cost": 3500, "cooldown": -30, "damage": 1},
        ],
        "bottom": [
            {"name": "Night Vision", "cost": 300, "range": 0},
            {"name": "Shrapnel Shot", "cost": 2000, "pierce": 2},
            {"name": "Cripple MOAB", "cost": 4500, "damage": 2, "pierce": 2},
        ],
    },
    "bomb": {
        "top": [
            {"name": "Bigger Bombs", "cost": 650, "splash": 15},
            {"name": "Heavy Bombs", "cost": 650, "damage": 1, "splash": 10},
            {"name": "Really Big Bombs", "cost": 1200, "damage": 1, "splash": 15},
        ],
        "middle": [
            {"name": "Faster Reload", "cost": 250, "cooldown": -10},
            {"name": "Missile Launcher", "cost": 500, "range": 20, "projectile_speed": 5},
            {"name": "MOAB Mauler", "cost": 1200, "damage": 4},
        ],
        "bottom": [
            {"name": "Extra Range", "cost": 200, "range": 15},
            {"name": "Cluster Bombs", "cost": 800, "pierce": 5, "splash": 10},
            {"name": "Bomb Blitz", "cost": 2500, "cooldown": -15, "pierce": 5},
        ],
    },
    "ice": {
        "top": [
            {"name": "Enhanced Freeze", "cost": 225, "freeze_ticks": 20, "pierce": 5},
            {"name": "Deep Freeze", "cost": 350, "freeze_ticks": 30, "pierce": 5},
            {"name": "Arctic Wind", "cost": 1750, "range": 20, "freeze_ticks": 30, "pierce": 10},
        ],
        "middle": [
            {"name": "Larger Radius", "cost": 175, "range": 10},
            {"name": "Re-Freeze", "cost": 225, "cooldown": -10},
            {"name": "Viral Frost", "cost": 1500, "pierce": 10, "freeze_ticks": 20},
        ],
        "bottom": [
            {"name": "Permafrost", "cost": 175, "freeze_ticks": 10},
            {"name": "Cryo Cannon", "cost": 1250, "damage": 1, "range": 15},
            {"name": "Icicles", "cost": 2000, "pierce": 10, "damage": 1},
        ],
    },
}

TARGET_MODES = ["first", "last", "close", "strong"]

def _get_field(item, key, default=0):
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)

def choose_target(bloons, tower_x, tower_y, tower_range, mode="first"):
    _require_number(tower_x, "tower_x")
    _require_number(tower_y, "tower_y")
    _require_number(tower_range, "tower_range")
    _require_str(mode, "mode")
    if mode not in TARGET_MODES:
        raise TowerError("Unknown target mode " + mode + ".", code="bad_metadata")
    best = None
    best_key = None
    for item in bloons:
        x = _get_field(item, "x", 0)
        y = _get_field(item, "y", 0)
        dx = float(x) - float(tower_x)
        dy = float(y) - float(tower_y)
        dist = (dx * dx + dy * dy) ** 0.5
        if dist > float(tower_range):
            continue
        distance = _get_field(item, "distance", 0)
        rbe = _get_field(item, "rbe", 0)
        if callable(rbe):
            rbe = rbe()
        hp = _get_field(item, "hp", 0)
        if mode == "first":
            key = float(distance)
        elif mode == "last":
            key = -float(distance)
        elif mode == "close":
            key = -float(dist)
        else:
            key = float(rbe) * 1000.0 + float(hp)
        if best is None or key > best_key:
            best = item
            best_key = key
    return best

class Tower:
    @property
    def level(self):
        if hasattr(self, "_level"):
            return self._level
        for name in ("levels", "upgrade_levels", "path_levels"):
            v = getattr(self, name, None)
            if isinstance(v, dict):
                try:
                    return sum(v.values())
                except Exception:
                    return 0
            if isinstance(v, (int, float)):
                return int(v)
        return 0

    @level.setter
    def level(self, value):
        self._level = value


    def __init__(self, type_name, x, y, target_mode="first"):
        _require_str(type_name, "type_name")
        if type_name not in TOWER_TYPES:
            raise TowerError("Unknown tower type " + type_name + ".", code="bad_metadata")
        _require_str(target_mode, "target_mode")
        if target_mode not in TARGET_MODES:
            raise TowerError("Unknown target mode " + target_mode + ".", code="bad_metadata")
        spec = TOWER_TYPES[type_name]
        self.type_name = type_name
        self.x = float(_require_number(x, "x"))
        self.y = float(_require_number(y, "y"))
        self.target_mode = target_mode
        self.range = spec["range"]
        self.cooldown = spec["cooldown"]
        self.cooldown_remaining = 0
        self.damage = spec["damage"]
        self.pierce = spec["pierce"]
        self.projectile_speed = spec["projectile_speed"]
        self.damage_type = spec["damage_type"]
        self.projectiles = spec["projectiles"]
        self.splash = spec["splash"]
        self.freeze_ticks = spec["freeze_ticks"]
        self.radius = spec["radius"]
        self.levels = {"top": 0, "middle": 0, "bottom": 0}
        self.total_spent = spec["cost"]
        self.alive = True

    def tick(self):
        if self.cooldown_remaining > 0:
            self.cooldown_remaining -= 1

    def ready_to_fire(self):
        return self.cooldown_remaining <= 0

    def fire(self):
        if not self.ready_to_fire():
            raise TowerError("Tower is on cooldown.", code="cooldown")
        self.cooldown_remaining = self.cooldown
        return True

    def can_upgrade(self, path):
        _require_str(path, "path")
        if path not in ("top", "middle", "bottom"):
            raise TowerError("Unknown upgrade path " + path + ".", code="bad_metadata")
        current = self.levels[path]
        if current >= len(UPGRADES[self.type_name][path]):
            return False
        if current + 1 >= 3:
            for other in ("top", "middle", "bottom"):
                if other != path and self.levels[other] >= 3:
                    return False
        return True

    def upgrade_cost(self, path):
        _require_str(path, "path")
        if not self.can_upgrade(path):
            raise TowerError("Cannot upgrade " + path + ".", code="bad_metadata")
        return UPGRADES[self.type_name][path][self.levels[path]]["cost"]

    def upgrade(self, path):
        cost = self.upgrade_cost(path)
        spec = UPGRADES[self.type_name][path][self.levels[path]]
        for key in ("range", "damage", "pierce", "cooldown", "projectile_speed", "projectiles", "splash", "freeze_ticks"):
            if key in spec:
                current = getattr(self, key)
                setattr(self, key, current + spec[key])
        if self.cooldown < 5:
            self.cooldown = 5
        if "damage_type" in spec:
            self.damage_type = spec["damage_type"]
        self.levels[path] += 1
        self.total_spent += cost
        return cost

    def sell_value(self):
        return int(self.total_spent * 0.7)

    def to_dict(self):
        return {"type": self.type_name, "x": self.x, "y": self.y, "target_mode": self.target_mode, "range": self.range, "cooldown": self.cooldown, "cooldown_remaining": self.cooldown_remaining, "damage": self.damage, "pierce": self.pierce, "projectile_speed": self.projectile_speed, "damage_type": self.damage_type, "projectiles": self.projectiles, "splash": self.splash, "freeze_ticks": self.freeze_ticks, "levels": dict(self.levels), "total_spent": self.total_spent, "sell_value": self.sell_value()}
