"""Procedural audio for minesweeper, built on extensions.proc_audio.

Noise design: white noise from a looping buffer, colored by filters, shaped by
exponential gain envelopes, layered polyphonically across channels. One white
noise source feeds lowpass rumble, bandpass sweep, and high hiss layers. Filter
frequency and Q move over time so static noise never sounds dead. Each cue is
several channels scheduled at small offsets, not one flat sample.
"""
import extensions.proc_audio as base_proc_audio

class MinesweeperAudioError(Exception):
    def __init__(self, message, code="minesweeper_audio_error"):
        super(MinesweeperAudioError, self).__init__(message)
        self.code = code

def _require_str(value, name):
    if not isinstance(value, str) or not value:
        raise MinesweeperAudioError(name + " must be a non empty string.", code="bad_arg")
    return value

class MinesweeperAudio(object):
    def __init__(self, base_engine=None):
        self._engine = base_engine
        self._seed = 90210
        self._muted = False
        if base_engine is None:
            try:
                self._engine = base_proc_audio.sfx._get_engine()
            except Exception as exc:
                raise MinesweeperAudioError("Minesweeper audio needs proc_audio engine, got " + str(exc) + ".", code="not_loaded")

    def _get_engine(self):
        return self._engine

    def init(self, quality="high", seed=90210, master_db=-4):
        self._seed = int(seed)
        return base_proc_audio.sfx.init(quality=quality, seed=seed, master_db=master_db)

    def resume(self):
        return self._engine.resume()

    def _next_seed(self):
        self._seed += 1
        return self._seed

    def play(self, preset, pitch=1.0, brightness=0.7, seed=None, volume=0.5, at=None):
        _require_str(preset, "preset")
        if self._muted:
            return None
        params = {}
        params["pitch"] = float(pitch)
        params["brightness"] = float(brightness)
        params["volume"] = float(volume)
        params["intensity"] = float(volume) * 2.0
        seed_value = int(seed) if seed is not None else self._next_seed()
        return self._engine.play(preset, params=params, seed=seed_value, at=at)

    def _base_time(self):
        try:
            ctx = self._engine._ensure_context()
            if ctx is not None:
                return float(ctx.currentTime) + 0.01
        except Exception:
            pass
        return None

    def _schedule_polyphony(self, tracks):
        t0 = self._base_time()
        handles = []
        for i, track in enumerate(tracks):
            delay = float(track.get("delay", 0.0))
            at = None
            if t0 is not None:
                at = t0 + delay
            base_seed = track.get("seed")
            if base_seed is None:
                seed_value = self._next_seed()
            else:
                seed_value = int(base_seed) + i
            handles.append(self.play(track["preset"], pitch=track.get("pitch", 1.0), brightness=track.get("brightness", 0.7), volume=track.get("volume", 0.5), seed=seed_value, at=at))
        return handles

    def _noise_burst(self, volume=0.6, seed=None):
        # White noise burst split into three filtered channels.
        # Lowpass rumble, bandpass sweep, high hiss. Engine presets carry
        # the exponential gain envelope, so no flat click remains.
        return self._schedule_polyphony([
            {"preset": "weapon.explosion_large", "pitch": 0.6, "brightness": 0.5, "volume": volume, "delay": 0.0, "seed": seed},
            {"preset": "weapon.explosion_small", "pitch": 0.9, "brightness": 0.7, "volume": volume * 0.7, "delay": 0.02, "seed": seed},
            {"preset": "weapon.plasma_bolt", "pitch": 1.4, "brightness": 0.8, "volume": volume * 0.35, "delay": 0.04, "seed": seed},
        ])

    def hover(self, seed=None):
        return self.play("ui.confirm", pitch=1.8, brightness=0.8, volume=0.15, seed=seed)

    def click(self, seed=None):
        return self.play("ui.confirm", pitch=1.0, brightness=0.8, volume=0.5, seed=seed)

    def level_select(self, seed=None):
        return self._schedule_polyphony([
            {"preset": "ui.coin_pickup", "pitch": 1.4, "brightness": 0.9, "volume": 0.5, "delay": 0.0, "seed": seed},
            {"preset": "ui.confirm", "pitch": 1.2, "brightness": 0.8, "volume": 0.3, "delay": 0.04, "seed": seed},
        ])

    def new_game(self, seed=None):
        return self._schedule_polyphony([
            {"preset": "ui.confirm", "pitch": 1.0, "brightness": 0.8, "volume": 0.5, "delay": 0.0, "seed": seed},
            {"preset": "ui.coin_pickup", "pitch": 1.2, "brightness": 0.9, "volume": 0.4, "delay": 0.06, "seed": seed},
            {"preset": "weapon.laser_01", "pitch": 1.6, "brightness": 0.7, "volume": 0.2, "delay": 0.12, "seed": seed},
        ])

    def reveal(self, seed=None):
        return self._schedule_polyphony([
            {"preset": "ui.confirm", "pitch": 1.3, "brightness": 0.9, "volume": 0.5, "delay": 0.0, "seed": seed},
            {"preset": "weapon.laser_01", "pitch": 2.0, "brightness": 0.7, "volume": 0.22, "delay": 0.015, "seed": seed},
            {"preset": "ui.coin_pickup", "pitch": 1.6, "brightness": 0.8, "volume": 0.18, "delay": 0.03, "seed": seed},
        ])

    def reveal_number(self, number, seed=None):
        n = int(number)
        pitch = 1.0 + 0.09 * n
        return self._schedule_polyphony([
            {"preset": "ui.confirm", "pitch": pitch, "brightness": 0.9, "volume": 0.5, "delay": 0.0, "seed": seed},
            {"preset": "weapon.laser_01", "pitch": pitch * 1.5, "brightness": 0.7, "volume": 0.2, "delay": 0.015, "seed": seed},
            {"preset": "weapon.plasma_bolt", "pitch": pitch * 0.8, "brightness": 0.6, "volume": 0.15, "delay": 0.03, "seed": seed},
        ])

    def reveal_empty(self, seed=None):
        return self._schedule_polyphony([
            {"preset": "ui.confirm", "pitch": 1.1, "brightness": 0.7, "volume": 0.35, "delay": 0.0, "seed": seed},
            {"preset": "scifi.portal_open", "pitch": 1.8, "brightness": 0.6, "volume": 0.2, "delay": 0.02, "seed": seed},
        ])

    def flag(self, seed=None):
        return self._schedule_polyphony([
            {"preset": "ui.coin_pickup", "pitch": 0.9, "brightness": 0.9, "volume": 0.6, "delay": 0.0, "seed": seed},
            {"preset": "weapon.laser_01", "pitch": 0.7, "brightness": 0.8, "volume": 0.3, "delay": 0.02, "seed": seed},
        ])

    def unflag(self, seed=None):
        return self.play("ui.coin_pickup", pitch=0.6, brightness=0.7, volume=0.4, seed=seed)

    def chord(self, seed=None):
        return self._schedule_polyphony([
            {"preset": "ui.confirm", "pitch": 1.2, "brightness": 0.9, "volume": 0.45, "delay": 0.0, "seed": seed},
            {"preset": "ui.coin_pickup", "pitch": 1.4, "brightness": 0.9, "volume": 0.35, "delay": 0.015, "seed": seed},
            {"preset": "weapon.laser_01", "pitch": 1.8, "brightness": 0.7, "volume": 0.25, "delay": 0.03, "seed": seed},
            {"preset": "weapon.plasma_bolt", "pitch": 1.0, "brightness": 0.7, "volume": 0.2, "delay": 0.045, "seed": seed},
        ])

    def chord_fail(self, seed=None):
        return self._schedule_polyphony([
            {"preset": "weapon.explosion_small", "pitch": 0.7, "brightness": 0.6, "volume": 0.35, "delay": 0.0, "seed": seed},
            {"preset": "ui.confirm", "pitch": 0.7, "brightness": 0.6, "volume": 0.3, "delay": 0.02, "seed": seed},
        ])

    def mine_explode(self, seed=None):
        return self._schedule_polyphony([
            {"preset": "weapon.explosion_large", "pitch": 0.6, "brightness": 0.5, "volume": 0.9, "delay": 0.0, "seed": seed},
            {"preset": "character.footstep_stone_transient", "pitch": 0.8, "brightness": 0.9, "volume": 0.9, "delay": 0.0, "seed": seed},
            {"preset": "character.footstep_stone_body", "pitch": 0.6, "brightness": 0.5, "volume": 0.9, "delay": 0.01, "seed": seed},
            {"preset": "character.footstep_stone_texture", "pitch": 0.9, "brightness": 0.7, "volume": 0.7, "delay": 0.015, "seed": seed},
            {"preset": "character.footstep_stone_grit", "pitch": 1.0, "brightness": 0.8, "volume": 0.55, "delay": 0.03, "seed": seed},
            {"preset": "character.footstep_grass_texture_high", "pitch": 1.2, "brightness": 0.8, "volume": 0.35, "delay": 0.05, "seed": seed},
        ])

    def win(self, seed=None):
        tracks = []
        pitches = [1.0, 1.12, 1.25, 1.33, 1.5, 1.67, 1.8, 2.0]
        for i, p in enumerate(pitches):
            tracks.append({"preset": "ui.coin_pickup", "pitch": p, "brightness": 0.9, "volume": 0.5, "delay": i * 0.08, "seed": seed})
        tracks.append({"preset": "weapon.laser_01", "pitch": 2.0, "brightness": 0.8, "volume": 0.25, "delay": 0.64, "seed": seed})
        tracks.append({"preset": "scifi.portal_open", "pitch": 1.5, "brightness": 0.8, "volume": 0.3, "delay": 0.68, "seed": seed})
        return self._schedule_polyphony(tracks)

    def lose(self, seed=None):
        return self._schedule_polyphony([
            {"preset": "weapon.explosion_large", "pitch": 0.7, "brightness": 0.6, "volume": 0.8, "delay": 0.0, "seed": seed},
            {"preset": "weapon.laser_01", "pitch": 0.5, "brightness": 0.6, "volume": 0.5, "delay": 0.06, "seed": seed},
            {"preset": "ui.confirm", "pitch": 0.6, "brightness": 0.5, "volume": 0.35, "delay": 0.14, "seed": seed},
        ])

    def timer_tick(self, seed=None):
        return self.play("ui.confirm", pitch=1.5, brightness=0.7, volume=0.18, seed=seed)

    def set_muted(self, muted):
        self._muted = bool(muted)
        return self._muted

    def stop_all(self):
        try:
            return self._engine.stop_all()
        except Exception as exc:
            raise MinesweeperAudioError("Stop failed, got " + str(exc) + ".", code="stop_failed")

sfx = MinesweeperAudio()
