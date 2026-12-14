"""A two-wall, arcade-style game of Breakout."""

from scs import *
from browser import document
from extensions.proc_audio_breakout import BreakoutAudio
import math


LEFT = 206
RIGHT = 844
TOP = 108
BOTTOM = 640
PADDLE_Y = 604
BALL_RADIUS = 6
BRICK_LEFT = 214
BRICK_TOP = 156
BRICK_W = 44
BRICK_H = 16
BRICK_GAP = 1
BRICK_RADIUS = 4
ROW_COLORS = ("#ed5c58", "#ed5c58", "#f3a24e", "#f3a24e",
              "#6fc993", "#6fc993", "#f0d166", "#f0d166")
ROW_POINTS = (7, 7, 5, 5, 3, 3, 1, 1)


def _new_wall(app):
    app.bricks = []
    app.brick_max = []
    app.remaining = 0
    for row in range(8):
        brick_row = []
        for column in range(14):
            strength = 1
            if app.wall == 2 and row < 4 and (row + column) % 3 == 0:
                strength = 2
            elif app.wall == 3:
                if row in (2, 5) and column in (3, 10):
                    strength = -1
                elif (row + column) % 3 == 0:
                    strength = 2
            brick_row.append(strength)
            if strength > 0:
                app.remaining += 1
        app.bricks.append(brick_row)
        app.brick_max.append(brick_row[:])
    app.powerups = []
    app.particles = []
    app.flashes = []
    app.popups = []
    app.trail = []
    app.combo = 0


def _ready_ball(app):
    app.ball_x = app.paddle_x
    app.ball_y = PADDLE_Y - BALL_RADIUS - 1
    app.ball_dx = 0
    app.ball_dy = 0
    app.trail = []
    app.phase = "ready"


def _new_game(app):
    app.score = 0
    app.lives = 5
    app.wall = 1
    app.paddle_x = (LEFT + RIGHT) / 2
    app.paddle_width = 88
    app.hits = 0
    app.fast_row = False
    app.ceiling_hit = False
    app.slow_ball = False
    app.error = ""
    _new_wall(app)
    _ready_ball(app)


def onAppStart(app):
    app.stepsPerSecond = 60
    if hasattr(app, "pointer_handlers"):
        canvas, move, press, change, error = app.pointer_handlers
        canvas.unbind("mousemove", move)
        canvas.unbind("mousedown", press)
        document.unbind("pointerlockchange", change)
        document.unbind("pointerlockerror", error)
    if hasattr(app, "audio"):
        app.audio.stop_music()
    app.audio = BreakoutAudio()
    app.audio_failed = False
    _new_game(app)
    _setup_pointer(app)


def _setup_pointer(app):
    canvas = document.getElementById("canvas")
    if canvas is None:
        app.error = "Pointer capture: canvas not found"
        app.phase = "error"
        return
    app.pointer_locked = document.pointerLockElement == canvas

    def move(event):
        if app.pointer_locked and app.phase in ("ready", "playing"):
            width = float(canvas.getBoundingClientRect().width)
            if width <= 0:
                app.error = "Pointer capture: canvas has no displayed width"
                app.phase = "error"
                return
            _move_paddle(app, app.paddle_x + float(event.movementX) * 1050 / width)

    def press(event):
        if not app.pointer_locked and app.phase in ("ready", "playing"):
            try:
                canvas.requestPointerLock()
            except Exception as exc:
                app.error = "Pointer capture: " + str(exc)
                app.phase = "error"
                _stop_music(app)

    def change(event):
        was_locked = app.pointer_locked
        app.pointer_locked = document.pointerLockElement == canvas
        if was_locked and not app.pointer_locked and app.phase == "playing":
            app.phase = "paused"
            _stop_music(app)

    def error(event):
        app.error = "Pointer capture: browser denied pointer lock"
        app.phase = "error"
        _stop_music(app)

    canvas.bind("mousemove", move)
    canvas.bind("mousedown", press)
    document.bind("pointerlockchange", change)
    document.bind("pointerlockerror", error)
    app.pointer_handlers = (canvas, move, press, change, error)


def _sound(app, cue):
    try:
        app.audio.play(cue, combo=app.combo)
    except Exception as exc:
        app.error = "Audio playback: " + str(exc)
        app.audio_failed = True
        app.phase = "error"


def _unlock_audio(app):
    if app.audio_failed:
        return False
    try:
        app.audio.unlock()
        return True
    except Exception as exc:
        app.error = "Audio initialization: " + str(exc)
        app.audio_failed = True
        app.phase = "error"
        return False


def _music_error(app, exc):
    app.error = "Music playback: " + str(exc)
    app.audio_failed = True
    app.phase = "error"


def _start_music(app):
    try:
        app.audio.start_music(app.wall, lambda exc: _music_error(app, exc))
    except Exception as exc:
        _music_error(app, exc)


def _stop_music(app):
    try:
        app.audio.stop_music()
    except Exception as exc:
        _music_error(app, exc)


def _speed(app):
    speed = 5.2 + min(app.hits, 12) * 0.13 + (0.8 if app.fast_row else 0)
    return speed * (0.75 if app.slow_ball else 1)


def _launch(app):
    app.ball_dx = _speed(app) * 0.45
    app.ball_dy = -math.sqrt(_speed(app) ** 2 - app.ball_dx ** 2)
    app.phase = "playing"
    _sound(app, "serve")
    if app.phase == "playing":
        _start_music(app)


def _move_paddle(app, x):
    half = app.paddle_width / 2
    app.paddle_x = max(LEFT + half, min(RIGHT - half, x))
    if app.phase == "ready":
        app.ball_x = app.paddle_x


def _burst(app, x, y, color, count, speed=1.5):
    for index in range(count):
        angle = index * 2 * math.pi / count
        app.particles.append({"x": x, "y": y, "dx": math.cos(angle) * speed,
                              "dy": math.sin(angle) * speed, "life": 18, "color": color})
    app.particles = app.particles[-240:]


def onKeyHold(app, keys):
    if isinstance(keys, str):
        keys = [keys]
    held = {str(key).lower().replace("arrow", "") for key in keys}
    if app.phase in ("ready", "playing"):
        direction = int("right" in held or "d" in held) - int("left" in held or "a" in held)
        _move_paddle(app, app.paddle_x + direction * 9)


def onMouseMove(app, x, y):
    if not app.pointer_locked and app.phase in ("ready", "playing"):
        _move_paddle(app, x)


def onMouseDrag(app, x, y):
    onMouseMove(app, x, y)


def onMousePress(app, x, y):
    if app.phase == "error":
        return
    if not _unlock_audio(app):
        return
    if app.phase in ("gameover", "won"):
        _new_game(app)
    elif app.phase == "ready":
        if not app.pointer_locked:
            _move_paddle(app, x)
        _launch(app)


def onKeyPress(app, key):
    key = str(key).lower()
    if app.phase == "error":
        return
    if key == "m":
        app.audio.muted = not app.audio.muted
        if app.audio.muted:
            _stop_music(app)
        elif app.phase == "playing":
            _start_music(app)
        return
    if key in ("p", "escape"):
        if app.phase == "playing":
            app.phase = "paused"
            _stop_music(app)
            if app.pointer_locked:
                document.exitPointerLock()
        elif app.phase == "paused" and key == "p":
            app.phase = "playing"
            _start_music(app)
        return
    if key in (" ", "space", "enter", "return"):
        if not _unlock_audio(app):
            return
        if app.phase in ("gameover", "won"):
            _new_game(app)
        elif app.phase == "ready":
            _launch(app)


def _hit_brick(app, old_x, old_y):
    for row in range(8):
        brick_y = BRICK_TOP + row * (BRICK_H + BRICK_GAP)
        if app.ball_y + BALL_RADIUS < brick_y or app.ball_y - BALL_RADIUS > brick_y + BRICK_H:
            continue
        for column in range(14):
            strength = app.bricks[row][column]
            if strength == 0:
                continue
            brick_x = BRICK_LEFT + column * (BRICK_W + BRICK_GAP)
            if app.ball_x + BALL_RADIUS < brick_x or app.ball_x - BALL_RADIUS > brick_x + BRICK_W:
                continue
            nearest_x = max(brick_x + BRICK_RADIUS,
                            min(brick_x + BRICK_W - 1 - BRICK_RADIUS, app.ball_x))
            nearest_y = max(brick_y + BRICK_RADIUS,
                            min(brick_y + BRICK_H - 1 - BRICK_RADIUS, app.ball_y))
            normal_x = app.ball_x - nearest_x
            normal_y = app.ball_y - nearest_y
            distance = math.sqrt(normal_x ** 2 + normal_y ** 2)
            if distance > BRICK_RADIUS + BALL_RADIUS:
                continue
            if strength > 0:
                app.bricks[row][column] -= 1
                app.combo += 1
                app.hits += 1
                app.flashes.append({"x": brick_x, "y": brick_y, "life": 5})
                if app.bricks[row][column] == 0:
                    app.remaining -= 1
                    app.score += ROW_POINTS[row]
                    app.popups.append({"x": brick_x + BRICK_W / 2, "y": brick_y,
                                       "text": "+" + str(ROW_POINTS[row]), "life": 35})
                    if (row * 14 + column) % 11 == 0:
                        kind = ("wide", "slow", "life")[(row * 14 + column) // 11 % 3]
                        app.powerups.append({"x": brick_x + BRICK_W / 2, "y": brick_y, "kind": kind})
                _burst(app, app.ball_x, app.ball_y, ROW_COLORS[row],
                       min(4 + app.combo, 12), 1 + min(app.combo, 12) * 0.08)
                if row < 4:
                    app.fast_row = True
            if distance > 0:
                normal_x /= distance
                normal_y /= distance
                dot = app.ball_dx * normal_x + app.ball_dy * normal_y
                app.ball_dx -= 2 * dot * normal_x
                app.ball_dy -= 2 * dot * normal_y
            else:
                app.ball_dy = -app.ball_dy
            app.ball_x = old_x
            app.ball_y = old_y
            speed = math.sqrt(app.ball_dx ** 2 + app.ball_dy ** 2)
            factor = _speed(app) / speed
            app.ball_dx *= factor
            app.ball_dy *= factor
            _sound(app, "brick" if strength > 0 else "wall")
            return True
    return False


def onStep(app):
    for particle in app.particles:
        particle["x"] += particle["dx"]
        particle["y"] += particle["dy"]
        particle["life"] -= 1
    app.particles = [particle for particle in app.particles if particle["life"] > 0]
    for flash in app.flashes:
        flash["life"] -= 1
    app.flashes = [flash for flash in app.flashes if flash["life"] > 0]
    for popup in app.popups:
        popup["y"] -= 0.7
        popup["life"] -= 1
    app.popups = [popup for popup in app.popups if popup["life"] > 0]
    if app.phase != "playing":
        return
    if not app.trail:
        app.trail.append((app.ball_x, app.ball_y))
    for powerup in app.powerups:
        powerup["y"] += 2
        if (PADDLE_Y <= powerup["y"] <= PADDLE_Y + 12
                and abs(powerup["x"] - app.paddle_x) <= app.paddle_width / 2 + 10):
            if powerup["kind"] == "wide":
                app.paddle_width = min(132, app.paddle_width + 44)
                _move_paddle(app, app.paddle_x)
            elif powerup["kind"] == "slow" and not app.slow_ball:
                app.slow_ball = True
                app.ball_dx *= 0.75
                app.ball_dy *= 0.75
            elif powerup["kind"] == "life" and app.lives < 9:
                app.lives += 1
            powerup["y"] = BOTTOM + 20
            _sound(app, "power")
    app.powerups = [powerup for powerup in app.powerups if powerup["y"] <= BOTTOM]
    if app.phase == "error":
        return
    for substep in range(6):
        old_x, old_y = app.ball_x, app.ball_y
        app.ball_x += app.ball_dx / 6
        app.ball_y += app.ball_dy / 6
        if app.ball_x - BALL_RADIUS < LEFT:
            app.ball_x = LEFT + BALL_RADIUS
            app.ball_dx = abs(app.ball_dx)
            _sound(app, "wall")
        elif app.ball_x + BALL_RADIUS > RIGHT:
            app.ball_x = RIGHT - BALL_RADIUS
            app.ball_dx = -abs(app.ball_dx)
            _sound(app, "wall")
        if app.ball_y - BALL_RADIUS < TOP:
            app.ball_y = TOP + BALL_RADIUS
            app.ball_dy = abs(app.ball_dy)
            if not app.ceiling_hit:
                app.ceiling_hit = True
                app.paddle_width = 44
            _sound(app, "wall")
        if (app.ball_dy > 0 and old_y + BALL_RADIUS <= PADDLE_Y
                and app.ball_y + BALL_RADIUS >= PADDLE_Y
                and abs(app.ball_x - app.paddle_x) <= app.paddle_width / 2 + BALL_RADIUS):
            offset = max(-1, min(1, (app.ball_x - app.paddle_x) / (app.paddle_width / 2)))
            angle = offset * 1.05
            app.ball_dx = _speed(app) * math.sin(angle)
            app.ball_dy = -_speed(app) * math.cos(angle)
            app.ball_y = PADDLE_Y - BALL_RADIUS
            app.combo = 0
            _burst(app, app.ball_x, PADDLE_Y, "#d8fbf6", 5, 1.2)
            _sound(app, "paddle")
        _hit_brick(app, old_x, old_y)
        if app.phase == "error":
            return
        if substep % 2 == 1:
            app.trail.append((app.ball_x, app.ball_y))
            if len(app.trail) > 24:
                app.trail.pop(0)
        if app.remaining == 0:
            _stop_music(app)
            if app.phase == "error":
                return
            _sound(app, "clear")
            if app.phase == "error":
                return
            if app.wall == 3:
                app.phase = "won"
            else:
                app.wall += 1
                _new_wall(app)
                _ready_ball(app)
            return
        if app.ball_y - BALL_RADIUS > BOTTOM:
            _stop_music(app)
            if app.phase == "error":
                return
            app.lives -= 1
            _burst(app, app.ball_x, BOTTOM - 8, "#f4f3e9", 8, 2.2)
            app.combo = 0
            app.slow_ball = False
            app.paddle_width = 44 if app.ceiling_hit else 88
            app.powerups = []
            _sound(app, "lost")
            if app.phase == "error":
                return
            if app.lives == 0:
                app.phase = "gameover"
            else:
                _ready_ball(app)
            return


def redrawAll(app):
    drawRect(0, 0, 1050, 700, fill="#101418")
    drawRect(LEFT - 8, TOP - 8, RIGHT - LEFT + 16, BOTTOM - TOP + 8, fill="#53616a")
    drawRect(LEFT, TOP, RIGHT - LEFT, BOTTOM - TOP, fill="#171d20")
    for grid_x in range(LEFT + 40, RIGHT, 40):
        drawLine(grid_x, TOP, grid_x, BOTTOM, fill="#283035", opacity=35)
    for grid_y in range(TOP + 40, BOTTOM, 40):
        drawLine(LEFT, grid_y, RIGHT, grid_y, fill="#283035", opacity=35)
    if app.phase == "playing":
        drawCircle(app.ball_x, app.ball_y, 25 + min(app.combo, 8) * 2,
                   fill="#9ce8e7", opacity=6 + min(app.combo, 8))
    drawLabel("SIGMA", 70, 54, fill="#f0d166", size=15, bold=True, align="left")
    drawLabel("BREAKOUT", 70, 78, fill="#f4f3e9", size=22, bold=True, align="left")
    drawLabel("SCORE", LEFT, 46, fill="#a9b5b4", size=13, bold=True, align="left")
    drawLabel(str(app.score).zfill(3), LEFT, 73, fill="#f4f3e9", size=27, bold=True, align="left")
    drawLabel("WALL", 525, 46, fill="#a9b5b4", size=13, bold=True)
    drawLabel(str(app.wall) + " / 3", 525, 73, fill="#f4f3e9", size=22, bold=True)
    drawLabel("BALLS", RIGHT, 46, fill="#a9b5b4", size=13, bold=True, align="right")
    drawLabel(str(app.lives), RIGHT, 73, fill="#f4f3e9", size=27, bold=True, align="right")
    for row in range(8):
        for column in range(14):
            strength = app.bricks[row][column]
            if strength:
                x = BRICK_LEFT + column * (BRICK_W + BRICK_GAP)
                y = BRICK_TOP + row * (BRICK_H + BRICK_GAP)
                color = "#78858a" if strength < 0 else ROW_COLORS[row]
                drawRect(x, y, BRICK_W - 1, BRICK_H - 1, fill=color, roundness=BRICK_RADIUS)
                drawRect(x + 5, y + 2, BRICK_W - 11, 2, fill="white", opacity=23, roundness=1)
                if strength < 0:
                    drawLine(x + 8, y + 11, x + BRICK_W - 9, y + 4, fill="#d4dddc", opacity=70)
                elif app.brick_max[row][column] > 1:
                    drawLabel(strength, x + (BRICK_W - 1) / 2, y + (BRICK_H - 1) / 2,
                              fill="#172126", size=11, bold=True)
    for particle in app.particles:
        drawCircle(particle["x"], particle["y"], 2 + min(app.combo, 8) * 0.25,
                   fill=particle["color"], opacity=min(100, particle["life"] * 6))
    for flash in app.flashes:
        drawRect(flash["x"], flash["y"], BRICK_W - 1, BRICK_H - 1,
                 fill="white", opacity=flash["life"] * 14, roundness=BRICK_RADIUS)
    for popup in app.popups:
        drawLabel(popup["text"], popup["x"], popup["y"], fill="#ffffff", size=12,
                  bold=True, opacity=min(100, popup["life"] * 4))
    for powerup in app.powerups:
        color = {"wide": "#6fc993", "slow": "#70c6e8", "life": "#ed5c58"}[powerup["kind"]]
        label = {"wide": "W", "slow": "S", "life": "+"}[powerup["kind"]]
        drawRect(powerup["x"] - 11, powerup["y"] - 8, 22, 16, fill=color, roundness=5)
        drawLabel(label, powerup["x"], powerup["y"], fill="#101418", size=12, bold=True)
    trail_color = "#ffd28c" if app.combo >= 8 else "#f6b8bf" if app.combo >= 4 else "#9ce8e7"
    trail_length = len(app.trail)
    for index in range(1, trail_length):
        start_x, start_y = app.trail[index - 1]
        end_x, end_y = app.trail[index]
        progress = index / trail_length
        drawLine(start_x, start_y, end_x, end_y, fill=trail_color,
                 lineWidth=3 + progress * 10, opacity=3 + progress * 13)
        drawLine(start_x, start_y, end_x, end_y, fill=trail_color,
                 lineWidth=1 + progress * 4, opacity=5 + progress * 48)
    drawRect(app.paddle_x - app.paddle_width / 2, PADDLE_Y, app.paddle_width, 10,
             fill="#f4f3e9", roundness=5)
    drawCircle(app.ball_x, app.ball_y, BALL_RADIUS + 3, fill="#9ce8e7", opacity=35)
    drawCircle(app.ball_x, app.ball_y, BALL_RADIUS, fill="#ffffff")
    if app.phase in ("ready", "paused", "gameover", "won", "error"):
        messages = {"ready": "SPACE OR CLICK TO SERVE", "paused": "PAUSED",
                    "gameover": "GAME OVER", "won": "ALL WALLS CLEARED", "error": "ERROR"}
        drawLabel(messages[app.phase], 525, 413, fill="#f4f3e9", size=19, bold=True)
        if app.phase in ("gameover", "won"):
            drawLabel("SPACE OR CLICK TO PLAY AGAIN", 525, 442, fill="#a9b5b4", size=13)
        if app.phase == "error":
            drawLabel(app.error[:90], 525, 444, fill="#ed5c58", size=12)
    drawLabel("MOVE  MOUSE / ARROWS", 206, 670, fill="#a9b5b4", size=12, align="left")
    drawLabel("PAUSE  P     SOUND  M", 844, 670, fill="#a9b5b4", size=12, align="right")
    if app.combo > 1:
        drawLabel("COMBO " + str(app.combo), 525, 371, fill=ROW_COLORS[min(app.combo // 3, 7)], size=16, bold=True)
    if app.slow_ball:
        drawLabel("SLOW", 106, 550, fill="#70c6e8", size=12, bold=True)
    if app.paddle_width > (44 if app.ceiling_hit else 88):
        drawLabel("WIDE", 106, 575, fill="#6fc993", size=12, bold=True)


def main():
    runApp(1050, 700)


main()