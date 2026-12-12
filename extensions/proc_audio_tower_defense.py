"""Procedural audio for tower defense, built on extensions.proc_audio.

Footsteps use the same layered play_footstep as spriteland.
Intro and outro use Pac-Man style MML, 5 simultaneous pitched voices
at one clock time, same tempo, same 4-bar length. Baroque arrangement:
soprano and alto detached, tenor and baritone normal, bass legato
continuo, I-IV-V-I in C major for intro, i-iv-V-i in D minor for outro.
No timeouts. No fake audio.
"""

import extensions.proc_audio as base_proc_audio
try:
    from extensions.pacman_audio import PacManMMLParser
except Exception:
    PacManMMLParser = None

INTRO_SOPRANO = "T100L8MSO5C E G E C E G E F A C A F A C A G B D B G B D B G B C E G E C C"
INTRO_ALTO = "T100L8MSO4E G C E G E C E A F C F A F C F B G D G B G D G E C G E C G E C"
INTRO_TENOR = "T100L8MNO3C G E G C G E G F C A C F C A C G D B D G D B D C G E G C G E C"
INTRO_BARITONE = "T100L8MNO3E C G C E C G C F A C F F A C F D G B G D G B G E G C G E G C G"
INTRO_BASS = "T100L8MLO2C G C E C G C E F C F A F C F A G D G B G D G B C G C E G C G C"
OUTRO_SOPRANO = "T100L8MSO5D F A F D F A F G B- D B- G B- D B- A C+ E C+ A C+ E C+ D C+ D A F D A D"
OUTRO_ALTO = "T100L8MSO4F D A D F D A D B- G D G B- G D G C+ A E A C+ A E A F D A F D A F D"
OUTRO_TENOR = "T100L8MNO3D A F A D A F A G D B- D G D B- D A E C+ E A E C+ E D A F A D A F D"
OUTRO_BARITONE = "T100L8MNO3A D F D A D F D B- G D G B- G D G E A C+ A E A C+ A F D A D F D A D"
OUTRO_BASS = "T100L8MLO2D A D F D A D F G D G B- G D G B- A E A C+ A E A C+ D A D F D A D D"

class TowerAudioError(Exception):
    def __init__(self, message, code="tower_audio_error"):
        super().__init__(message)
        self.message = message
        self.code = code

def _require_str(value, name):
    if not isinstance(value, str) or value == "":
        raise TowerAudioError(name + " must be a non-empty string.", code="bad_metadata")
    return value

class TowerDefenseAudio:
    def __init__(self, base_engine=None):
        if base_engine is not None:
            self._engine = base_engine
        else:
            try:
                self._engine = base_proc_audio.sfx._get_engine()
            except Exception as exc:
                raise TowerAudioError("Tower audio needs proc_audio engine, got " + str(exc) + ".", code="not_loaded")
        self._seed = 1000
        self.current_track = None
        self.muted = False
        self._active_nodes = []

    def _get_engine(self):
        return self._engine

    def init(self, quality="high", seed=90210, master_db=-4):
        try:
            return base_proc_audio.sfx.init(quality=quality, seed=seed, master_db=master_db)
        except Exception as exc:
            raise TowerAudioError("Tower audio init failed, " + str(exc) + ".", code="not_loaded")

    def resume(self):
        try:
            return self._engine.resume()
        except Exception:
            return False

    def _next_seed(self):
        self._seed += 1
        return self._seed

    def play(self, preset, pitch=1.0, brightness=0.7, seed=None, volume=0.5, at=None):
        _require_str(preset, "preset")
        if self.muted:
            return None
        try:
            self._engine.resume()
        except Exception:
            pass
        params = {"pitch": float(pitch), "brightness": float(brightness), "intensity": float(volume)}
        kw = {"params": params, "seed": seed if seed is not None else self._next_seed()}
        if at is not None:
            kw["at"] = at
        return self._engine.play(preset, **kw)

    def _base_time(self):
        try:
            ctx = self._engine._ensure_context()
            if ctx is None:
                return None
            return float(ctx.currentTime) + 0.05
        except Exception:
            return None

    def _schedule_notes(self, notes, preset):
        _require_str(preset, "preset")
        base = self._base_time()
        handles = []
        for offset, pitch, brightness, volume in notes:
            at = None
            if base is not None:
                at = base + float(offset)
            handle = self.play(preset, pitch=pitch, brightness=brightness, volume=volume, at=at)
            handles.append(handle)
        return handles

    def _schedule_polyphony(self, tracks):
        base = self._base_time()
        handles = []
        for preset, notes in tracks:
            for offset, pitch, brightness, volume in notes:
                at = None
                if base is not None:
                    at = base + float(offset)
                handles.append(self.play(preset, pitch=pitch, brightness=brightness, volume=volume, at=at))
        return handles

    def _schedule_mml_track(self, ctx, events, waveform, gain_val, t0):
        last_osc = None
        last_stop = t0
        tt = t0
        dest = getattr(self._engine, "master_gain", None)
        if dest is None:
            dest = getattr(self._engine, "_master_gain", None)
        if dest is None:
            dest = ctx.destination
        for ev in events:
            total_s = ev['total_duration'] / 1000.0
            sound_s = ev['sound_duration'] / 1000.0
            if ev['freq'] > 0 and sound_s > 0.002:
                try:
                    osc = ctx.createOscillator()
                    gain = ctx.createGain()
                    osc.type = waveform
                    osc.frequency.value = ev['freq']
                    gain.gain.value = gain_val
                    osc.connect(gain)
                    gain.connect(dest)
                    osc.start(tt)
                    osc.stop(tt + sound_s)
                    self._active_nodes.append((osc, gain))
                    last_osc = osc
                    last_stop = tt + sound_s
                except Exception:
                    pass
            tt = tt + total_s
        return last_osc, last_stop

    def _play_5part_mml(self, tracks):
        if PacManMMLParser is None:
            raise TowerAudioError("PacManMMLParser not available for baroque intro/outro.", code="not_loaded")
        try:
            self._engine.resume()
        except Exception:
            pass
        try:
            ctx = self._engine._ensure_context()
        except Exception:
            ctx = None
        if ctx is None:
            return None
        try:
            for osc, gain in list(self._active_nodes):
                try:
                    osc.stop()
                except Exception:
                    pass
        except Exception:
            pass
        self._active_nodes = []
        try:
            now = ctx.currentTime
        except Exception:
            now = 0
        t0 = now + 0.05
        last_osc = None
        for mml, waveform, gain_val in tracks:
            parser = PacManMMLParser()
            events = parser.parse(mml, carry_state=False)
            osc, _ = self._schedule_mml_track(ctx, events, waveform, gain_val, t0)
            if osc is not None:
                last_osc = osc
        return last_osc

    def trumpet_wave(self):
        notes = [
            (0.0, 1.0, 0.9, 0.7),
            (0.18, 1.25, 0.9, 0.7),
            (0.36, 1.5, 0.9, 0.9),
            (0.55, 2.0, 0.9, 0.9),
        ]
        self.current_track = "wave"
        return self._schedule_notes(notes, "ui.coin_pickup")

    def intro_4bar(self):
        self.current_track = "opening"
        return self._play_5part_mml([
            (INTRO_SOPRANO, "square", 0.22),
            (INTRO_ALTO, "square", 0.16),
            (INTRO_TENOR, "triangle", 0.18),
            (INTRO_BARITONE, "triangle", 0.16),
            (INTRO_BASS, "sine", 0.28),
        ])

    def outro_4bar_major(self):
        self.current_track = "victory"
        return self._play_5part_mml([
            (INTRO_SOPRANO, "square", 0.22),
            (INTRO_ALTO, "square", 0.16),
            (INTRO_TENOR, "triangle", 0.18),
            (INTRO_BARITONE, "triangle", 0.16),
            (INTRO_BASS, "sine", 0.28),
        ])

    def outro_4bar_minor(self):
        self.current_track = "loss"
        return self._play_5part_mml([
            (OUTRO_SOPRANO, "square", 0.22),
            (OUTRO_ALTO, "square", 0.16),
            (OUTRO_TENOR, "triangle", 0.18),
            (OUTRO_BARITONE, "triangle", 0.16),
            (OUTRO_BASS, "sine", 0.28),
        ])

    def opening_theme(self):
        return self.intro_4bar()

    def victory_theme(self):
        return self.outro_4bar_major()

    def loss_theme(self):
        return self.outro_4bar_minor()

    def play_bgm(self, name, **kw):
        _require_str(name, "name")
        if name == "opening":
            return self.opening_theme()
        if name == "victory":
            return self.victory_theme()
        if name == "loss":
            return self.loss_theme()
        if name == "wave":
            return self.trumpet_wave()
        raise TowerAudioError("Unknown tower BGM name " + name + ". Use opening, victory, loss, or wave.", code="bad_metadata")

    def stop_bgm(self):
        try:
            for osc, gain in list(self._active_nodes):
                try:
                    osc.stop()
                except Exception:
                    pass
        except Exception:
            pass
        self._active_nodes = []
        self.current_track = None
        return None

    def set_muted(self, muted):
        self.muted = bool(muted)
        return self.muted

    def wall_build(self, seed=None):
        return self.play("ui.confirm", pitch=1.0, brightness=0.8, volume=0.6, seed=seed)

    def wall_hit(self, seed=None):
        return self.play("weapon.explosion_small", pitch=0.9, brightness=0.6, volume=0.5, seed=seed)

    def wall_destroy(self, seed=None):
        return self.play("weapon.explosion_large", pitch=0.8, brightness=0.7, volume=0.8, seed=seed)

    def missile_fire(self, kind="blast-1", seed=None):
        _require_str(kind, "kind")
        if kind == "blast-1":
            return self.play("weapon.laser_01", pitch=1.2, brightness=0.9, volume=0.6, seed=seed)
        if kind == "blast-2":
            return self.play("weapon.plasma_bolt", pitch=0.9, brightness=0.8, volume=0.5, seed=seed)
        raise TowerAudioError("Missile kind must be pink or blue, got " + kind + ".", code="bad_metadata")

    def invader_hit(self, seed=None):
        return self.play("weapon.explosion_small", pitch=1.1, brightness=0.7, volume=0.5, seed=seed)

    def invader_destroy(self, seed=None):
        return self.play("weapon.explosion_large", pitch=1.0, brightness=0.8, volume=0.8, seed=seed)

    def hero_footstep(self, seed=None, surface="grass", speed=1.0, foot="left"):
        if self.muted:
            return None
        _require_str(surface, "surface")
        try:
            return base_proc_audio.sfx.play_footstep(surface, seed=seed if seed is not None else self._next_seed(), speed=float(speed), foot=foot)
        except Exception:
            preset = "character.footstep_" + surface
            if preset not in ("character.footstep_grass", "character.footstep_stone", "character.footstep_metal"):
                preset = "character.footstep_grass"
            return self.play(preset, pitch=1.0, brightness=0.6, volume=0.4, seed=seed)

    def pikachu_footstep(self, seed=None, surface="grass", speed=1.0, foot="left"):
        return self.hero_footstep(seed=seed, surface=surface, speed=speed, foot=foot)

    def door_enter(self, seed=None):
        return self.play("scifi.portal_open", pitch=1.0, brightness=0.8, volume=0.6, seed=seed)

    def tower_top_arrive(self, seed=None):
        return self.play("ui.coin_pickup", pitch=1.5, brightness=0.9, volume=0.7, seed=seed)

    def wave_start(self, seed=None):
        self.trumpet_wave()
        return self.play("weapon.laser_01", pitch=1.0, brightness=0.7, volume=0.4, seed=seed)

    def wave_clear(self, seed=None):
        return self.play("ui.coin_pickup", pitch=1.5, brightness=0.9, volume=0.7, seed=seed)

    def bloon_pop(self, seed=None):
        return self.play("weapon.explosion_small", pitch=1.4, brightness=0.8, volume=0.5, seed=seed)

    def cash_earn(self, seed=None):
        return self.play("ui.coin_pickup", pitch=1.2, brightness=0.9, volume=0.5, seed=seed)

    def tower_place(self, seed=None):
        return self.play("ui.confirm", pitch=1.0, brightness=0.8, volume=0.6, seed=seed)

    def tower_upgrade(self, seed=None):
        return self.play("ui.confirm", pitch=1.3, brightness=0.9, volume=0.6, seed=seed)

    def tower_sell(self, seed=None):
        return self.play("ui.coin_pickup", pitch=0.8, brightness=0.8, volume=0.6, seed=seed)

    def bloon_leak(self, seed=None):
        return self.play("weapon.explosion_large", pitch=0.7, brightness=0.6, volume=0.8, seed=seed)

    def tower_shot(self, damage_type="sharp", seed=None):
        _require_str(damage_type, "damage_type")
        if damage_type == "sharp":
            return self.play("weapon.laser_01", pitch=1.1, brightness=0.8, volume=0.5, seed=seed)
        if damage_type == "bomb":
            return self.play("weapon.explosion_small", pitch=0.8, brightness=0.7, volume=0.6, seed=seed)
        if damage_type == "freeze":
            return self.play("weapon.plasma_bolt", pitch=1.3, brightness=0.8, volume=0.5, seed=seed)
        raise TowerAudioError("Tower damage_type must be sharp, bomb, or freeze, got " + damage_type + ".", code="bad_metadata")

    def game_start(self):
        return self.opening_theme()

    def game_win(self):
        return self.victory_theme()

    def game_lose(self):
        return self.loss_theme()

sfx = TowerDefenseAudio()
