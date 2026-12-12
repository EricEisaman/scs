"""Bloon types, pop rules, economy, and rounds for tower defense.

App agnostic. Owns no rendering, no audio, no game loop. The app
decides when to spawn a bloon, where it is on the track, and what a
hit means. This extension decides what a pop pays, what children a
pop spawns, and what a leak costs.

RBE is total pops to fully pop a bloon, including children.
Ceramic shell is 10 HP. MOAB shell is 200 HP.
"""

class BloonError(Exception):
    def __init__(self, message, code="bloons_error"):
        super().__init__(message)
        self.message = message
        self.code = code

def _require_int(value, name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise BloonError(name + " must be an int, got %r." % (value,), code="bad_metadata")
    return value

def _require_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BloonError(name + " must be a number, got %r." % (value,), code="bad_metadata")
    return value

def _require_positive_int(value, name):
    _require_int(value, name)
    if value <= 0:
        raise BloonError(name + " must be positive, got %r." % (value,), code="bad_metadata")
    return value

def _require_str(value, name):
    if not isinstance(value, str) or value == "":
        raise BloonError(name + " must be a non-empty string.", code="bad_metadata")
    return value

def _require_dict(value, name):
    if not isinstance(value, dict):
        raise BloonError(name + " must be a dict, got %r." % (value,), code="bad_metadata")
    return value

BLOON_TYPES = {
    "red": {"speed": 1.0, "hp": 1, "contains": [], "immunities": [], "radius": 14, "cash_per_hit": 1},
    "blue": {"speed": 1.0, "hp": 1, "contains": ["red"], "immunities": [], "radius": 14, "cash_per_hit": 1},
    "green": {"speed": 1.0, "hp": 1, "contains": ["blue"], "immunities": [], "radius": 14, "cash_per_hit": 1},
    "yellow": {"speed": 1.8, "hp": 1, "contains": ["green"], "immunities": [], "radius": 14, "cash_per_hit": 1},
    "pink": {"speed": 2.2, "hp": 1, "contains": ["yellow"], "immunities": [], "radius": 14, "cash_per_hit": 1},
    "black": {"speed": 1.8, "hp": 1, "contains": ["pink", "pink"], "immunities": ["bomb"], "radius": 14, "cash_per_hit": 1},
    "white": {"speed": 2.0, "hp": 1, "contains": ["pink", "pink"], "immunities": ["freeze"], "radius": 14, "cash_per_hit": 1},
    "lead": {"speed": 1.0, "hp": 1, "contains": ["black", "black"], "immunities": ["sharp"], "radius": 14, "cash_per_hit": 1},
    "zebra": {"speed": 1.8, "hp": 1, "contains": ["black", "white"], "immunities": ["bomb", "freeze"], "radius": 14, "cash_per_hit": 1},
    "rainbow": {"speed": 2.2, "hp": 1, "contains": ["zebra", "zebra"], "immunities": [], "radius": 14, "cash_per_hit": 1},
    "ceramic": {"speed": 2.2, "hp": 10, "contains": ["rainbow", "rainbow"], "immunities": [], "radius": 16, "cash_per_hit": 1},
    "moab": {"speed": 1.0, "hp": 200, "contains": ["ceramic", "ceramic", "ceramic", "ceramic"], "immunities": [], "radius": 28, "cash_per_hit": 1},
}

def bloon_rbe(type_name):
    _require_str(type_name, "type_name")
    if type_name not in BLOON_TYPES:
        raise BloonError("Unknown bloon type " + type_name + ".", code="bad_metadata")
    spec = BLOON_TYPES[type_name]
    total = spec["hp"]
    for child in spec["contains"]:
        total += bloon_rbe(child)
    return total

def bloon_speed(type_name):
    _require_str(type_name, "type_name")
    if type_name not in BLOON_TYPES:
        raise BloonError("Unknown bloon type " + type_name + ".", code="bad_metadata")
    return BLOON_TYPES[type_name]["speed"]

class Bloon:
    def __init__(self, type_name, distance=0.0, camo=False, regrow=False, fortified=False):
        _require_str(type_name, "type_name")
        if type_name not in BLOON_TYPES:
            raise BloonError("Unknown bloon type " + type_name + ".", code="bad_metadata")
        spec = BLOON_TYPES[type_name]
        self.type_name = type_name
        self.hp = spec["hp"]
        self.max_hp = spec["hp"]
        self.distance = float(_require_number(distance, "distance"))
        self.speed = spec["speed"]
        self.radius = spec["radius"]
        self.camo = bool(camo)
        self.regrow = bool(regrow)
        self.fortified = bool(fortified)
        if self.fortified:
            self.hp = self.hp * 2
            self.max_hp = self.max_hp * 2
        self.alive = True

    def is_moab_class(self):
        return self.type_name == "moab"

    def rbe(self):
        return bloon_rbe(self.type_name)

    def pop(self, damage, damage_type="sharp"):
        _require_positive_int(damage, "damage")
        _require_str(damage_type, "damage_type")
        if not self.alive:
            return {"cash": 0, "children": [], "destroyed": False, "immune": False}
        spec = BLOON_TYPES[self.type_name]
        if damage_type in spec["immunities"]:
            return {"cash": 0, "children": [], "destroyed": False, "immune": True}
        applied = damage
        if applied > self.hp:
            applied = self.hp
        cash = applied * spec["cash_per_hit"]
        self.hp -= applied
        if self.hp > 0:
            return {"cash": cash, "children": [], "destroyed": False, "immune": False}
        self.alive = False
        children = []
        for child_type in spec["contains"]:
            child = Bloon(child_type, distance=self.distance, camo=self.camo, regrow=self.regrow, fortified=self.fortified)
            children.append(child)
        return {"cash": cash, "children": children, "destroyed": True, "immune": False}

    def leak_cost(self):
        return self.rbe()

    def to_dict(self):
        return {"type": self.type_name, "hp": self.hp, "max_hp": self.max_hp, "distance": self.distance, "speed": self.speed, "radius": self.radius, "camo": self.camo, "regrow": self.regrow, "fortified": self.fortified, "alive": self.alive, "rbe": self.rbe()}

class Economy:
    def __init__(self, cash=650, lives=150):
        self.cash = _require_int(cash, "cash")
        self.lives = _require_int(lives, "lives")
        if self.cash < 0 or self.lives < 0:
            raise BloonError("cash and lives must not be negative.", code="bad_metadata")

    def earn(self, amount):
        _require_int(amount, "amount")
        if amount < 0:
            raise BloonError("earn amount must not be negative.", code="bad_metadata")
        self.cash += amount
        return self.cash

    def can_afford(self, cost):
        _require_int(cost, "cost")
        return self.cash >= cost

    def spend(self, cost):
        _require_int(cost, "cost")
        if cost < 0:
            raise BloonError("spend cost must not be negative.", code="bad_metadata")
        if self.cash < cost:
            raise BloonError("Not enough cash. Have " + str(self.cash) + ", need " + str(cost) + ".", code="not_enough_cash")
        self.cash -= cost
        return self.cash

    def lose_lives(self, amount):
        _require_positive_int(amount, "amount")
        self.lives -= amount
        if self.lives < 0:
            self.lives = 0
        return self.lives

    def to_dict(self):
        return {"cash": self.cash, "lives": self.lives}

ROUNDS = {
    1: [("red", 10)],
    2: [("red", 15), ("blue", 5)],
    3: [("red", 10), ("blue", 15), ("green", 5)],
    4: [("blue", 20), ("green", 15)],
    5: [("green", 10), ("yellow", 10)],
    6: [("yellow", 15), ("pink", 10)],
    7: [("pink", 20), ("black", 5)],
    8: [("black", 15), ("white", 15)],
    9: [("lead", 10), ("zebra", 10)],
    10: [("zebra", 15), ("rainbow", 10)],
    11: [("rainbow", 10), ("ceramic", 5)],
    12: [("ceramic", 10), ("moab", 1)],
}

def round_spawn_list(round_number):
    _require_positive_int(round_number, "round_number")
    if round_number not in ROUNDS:
        raise BloonError("No round " + str(round_number) + ".", code="bad_metadata")
    out = []
    for type_name, count in ROUNDS[round_number]:
        for _ in range(count):
            out.append(type_name)
    return out

def round_rbe(round_number):
    total = 0
    for type_name in round_spawn_list(round_number):
        total += bloon_rbe(type_name)
    return total
