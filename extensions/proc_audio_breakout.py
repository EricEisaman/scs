"""Procedural sound cues for Breakout, powered by proc_audio."""

from extensions.proc_audio import Patch, sfx


def _tone(name, wave, frequency, duration, category="sfx"):
    patch = Patch(id="breakout." + name, category=category, duration=duration, polyphony=12)
    patch.graph = [
        {"id": "osc", "type": "oscillator", "wave": wave, "frequency": frequency},
        {"id": "amp", "type": "adsr", "attack": 0.003,
         "decay": duration * 0.65, "sustain": 0, "release": duration * 0.3},
    ]
    patch.routing = [["osc", "amp"], ["amp", "bus:" + category]]
    return patch


class BreakoutAudio:
    SCALE = (0, 2, 4, 7, 9, 12, 14, 16, 19, 21, 24, 26, 28)
    MELODIES = (
        (0, 4, 7, 4, 9, 7, 4, 2, 0, 4, 7, 12, 11, 7, 4, 2),
        (0, 7, 4, 9, 7, 4, 2, 4, 5, 9, 7, 4, 2, 4, 7, 9),
        (0, 4, 9, 7, 4, 7, 11, 9, 5, 9, 12, 9, 7, 4, 2, 4),
    )
    BASS = (0, 0, 5, 5, 7, 7, 5, 7)

    def __init__(self):
        self.engine = None
        self.seed = 731
        self.muted = False
        self.music_generation = 0
        self.music_handles = []
        self.cues = {
            "serve": _tone("serve", "triangle", 440, 0.10),
            "paddle": _tone("paddle", "triangle", 220, 0.10),
            "wall": _tone("wall", "sine", 440, 0.06),
            "brick": _tone("brick", "square", 440, 0.08),
        }
        self.sequences = {
            "power": ("triangle", 440, (0, 4, 7), 0.065),
            "lost": ("triangle", 220, (0, -3, -7), 0.09),
            "clear": ("triangle", 440, (0, 4, 7, 12), 0.09),
        }
        self.sequence_patches = {}
        for cue, (wave, frequency, notes, spacing) in self.sequences.items():
            self.sequence_patches[cue] = [
                _tone(cue + str(index), wave, frequency, 0.14)
                for index in range(len(notes))
            ]
        self.music_lead = [_tone("music_lead" + str(index), "square", 440, 0.15, "music")
                           for index in range(16)]
        self.music_bass = [_tone("music_bass" + str(index), "triangle", 110, 0.30, "music")
                           for index in range(8)]

    def unlock(self):
        if self.engine is None:
            self.engine = sfx.init(quality="high", seed=self.seed, master_db=-8)
        self.engine.resume()

    def stop_music(self):
        self.music_generation += 1
        if self.engine is not None:
            now = float(self.engine._ensure_context().currentTime)
            for handle in self.music_handles:
                handle.nodes["osc"].onended = None
                handle.nodes["osc"].stop(now)
        self.music_handles = []

    def start_music(self, wall, on_error):
        self.stop_music()
        if self.muted or self.engine is None:
            return
        generation = self.music_generation

        def schedule():
            if generation != self.music_generation:
                return
            try:
                start = float(self.engine._ensure_context().currentTime) + 0.02
                handles = []
                melody = self.MELODIES[(wall - 1) % len(self.MELODIES)]
                for index, note in enumerate(melody):
                    self.seed += 1
                    handle = self.engine.play(self.music_lead[index],
                                              params={"pitch": 2 ** (note / 12), "intensity": 0.035},
                                              seed=self.seed, at=start + index * 0.25)
                    if handle is None:
                        raise RuntimeError("music lead could not be scheduled")
                    handles.append(handle)
                for index, note in enumerate(self.BASS):
                    self.seed += 1
                    handle = self.engine.play(self.music_bass[index],
                                              params={"pitch": 2 ** (note / 12), "intensity": 0.055},
                                              seed=self.seed, at=start + index * 0.5)
                    if handle is None:
                        raise RuntimeError("music bass could not be scheduled")
                    handles.append(handle)
                self.music_handles = handles
                handles[15].nodes["osc"].onended = lambda event: schedule()
            except Exception as exc:
                self.stop_music()
                on_error(exc)

        schedule()

    def play(self, cue, combo=0):
        if self.muted or self.engine is None:
            return
        if cue in self.sequences:
            wave, frequency, notes, spacing = self.sequences[cue]
            start = float(self.engine._ensure_context().currentTime) + 0.01
            for index, note in enumerate(notes):
                self.seed += 1
                self.engine.play(self.sequence_patches[cue][index],
                                 params={"pitch": 2 ** (note / 12), "intensity": 0.22},
                                 seed=self.seed, at=start + index * spacing)
            return
        pitch = 1.0
        if cue == "brick":
            pitch = 2 ** (self.SCALE[min(max(0, combo - 1), len(self.SCALE) - 1)] / 12)
        volume = {"serve": 0.18, "paddle": 0.25, "wall": 0.10, "brick": 0.13}[cue]
        self.seed += 1
        self.engine.play(self.cues[cue], params={"pitch": pitch, "intensity": volume}, seed=self.seed)