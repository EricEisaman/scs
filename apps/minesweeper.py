"""Minesweeper, top tier graphics, UX, and noise based audio.

Three levels, high score per level in local storage, polyphonic noise audio.
Left click reveals, flag mode flags, click a number to chord.
"""
import random
from extensions.local_storage import get as ls_get
from extensions.local_storage import set as ls_set
import extensions.proc_audio_minesweeper as minesweeper_audio

NUMBER_COLORS = ["", "#60a5fa", "#4ade80", "#f87171", "#c084fc", "#f59e0b", "#2dd4bf", "#e2e8f0", "#94a3b8"]
DIFFS = {
    "beginner": {"cols": 9, "rows": 9, "mines": 10, "label": "BEGINNER"},
    "intermediate": {"cols": 16, "rows": 16, "mines": 40, "label": "INTERMEDIATE"},
    "expert": {"cols": 30, "rows": 16, "mines": 99, "label": "EXPERT"},
}

def _layout(app):
    board_w = 1020
    board_h = 550
    cell = board_w // app.cols
    cell2 = board_h // app.rows
    if cell2 < cell:
        cell = cell2
    board_x = (1050 - app.cols * cell) // 2
    board_y = 135 + (550 - app.rows * cell) // 2
    diffs = []
    diffs.append(("beginner", "BEGINNER", 30, 58, 150, 30))
    diffs.append(("intermediate", "INTERMEDIATE", 195, 58, 170, 30))
    diffs.append(("expert", "EXPERT", 380, 58, 140, 30))
    return {"board_x": board_x, "board_y": board_y, "cell": cell, "diffs": diffs, "new_game": (540, 58, 130, 30), "flag": (690, 58, 150, 30), "sound": (860, 58, 150, 30)}

def _point_in(x, y, rect):
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh

def _load_best(app):
    app.best = {}
    for key in DIFFS:
        raw = ls_get("minesweeper_best_" + key, None)
        if raw is None:
            app.best[key] = None
        else:
            try:
                app.best[key] = int(raw)
            except Exception:
                app.best[key] = None

def _new_board(app):
    app.board_mine = []
    app.revealed = []
    app.flagged = []
    app.neighbor = []
    for r in range(app.rows):
        app.board_mine.append([False] * app.cols)
        app.revealed.append([False] * app.cols)
        app.flagged.append([False] * app.cols)
        app.neighbor.append([0] * app.cols)
    app.game_state = "ready"
    app.first_click = True
    app.mines_left = app.mine_count
    app.flags_used = 0
    app.elapsed = 0
    app.step_counter = 0
    app.hover_col = -1
    app.hover_row = -1
    app.message = "Click a tile to start. F toggles flag mode."

def _set_difficulty(app, key):
    info = DIFFS[key]
    app.difficulty = key
    app.cols = info["cols"]
    app.rows = info["rows"]
    app.mine_count = info["mines"]
    _new_board(app)

def _place_mines(app, safe_col, safe_row):
    candidates = []
    for r in range(app.rows):
        for c in range(app.cols):
            if abs(c - safe_col) <= 1 and abs(r - safe_row) <= 1:
                continue
            candidates.append((c, r))
    picks = random.sample(candidates, app.mine_count)
    for c, r in picks:
        app.board_mine[r][c] = True

def _calc_neighbors(app):
    for r in range(app.rows):
        for c in range(app.cols):
            count = 0
            for dr in [-1, 0, 1]:
                for dc in [-1, 0, 1]:
                    if dr == 0 and dc == 0:
                        continue
                    nr = r + dr
                    nc = c + dc
                    if 0 <= nr < app.rows and 0 <= nc < app.cols and app.board_mine[nr][nc]:
                        count += 1
            app.neighbor[r][c] = count

def _revealed_count(app):
    count = 0
    for r in range(app.rows):
        for c in range(app.cols):
            if app.revealed[r][c]:
                count += 1
    return count

def _save_best(app):
    key = "minesweeper_best_" + app.difficulty
    best = app.best.get(app.difficulty)
    if best is None or app.elapsed < best:
        ls_set(key, app.elapsed)
        app.best[app.difficulty] = app.elapsed
        return True
    return False

def _play(app, name, number=None):
    if not app.sound_on:
        return
    if app.sfx is None:
        return
    try:
        if name == "reveal":
            app.sfx.reveal()
        elif name == "reveal_number":
            app.sfx.reveal_number(number)
        elif name == "reveal_empty":
            app.sfx.reveal_empty()
        elif name == "flag":
            app.sfx.flag()
        elif name == "unflag":
            app.sfx.unflag()
        elif name == "chord":
            app.sfx.chord()
        elif name == "chord_fail":
            app.sfx.chord_fail()
        elif name == "mine":
            app.sfx.mine_explode()
        elif name == "win":
            app.sfx.win()
        elif name == "lose":
            app.sfx.lose()
        elif name == "click":
            app.sfx.click()
        elif name == "level":
            app.sfx.level_select()
        elif name == "new":
            app.sfx.new_game()
        elif name == "tick":
            app.sfx.timer_tick()
    except Exception as exc:
        app.audio_error = str(exc)

def _reveal_cell(app, col, row):
    if app.flagged[row][col] or app.revealed[row][col]:
        return False
    if app.first_click:
        _place_mines(app, col, row)
        _calc_neighbors(app)
        app.first_click = False
        app.game_state = "playing"
    if app.board_mine[row][col]:
        app.game_state = "lost"
        for r in range(app.rows):
            for c in range(app.cols):
                if app.board_mine[r][c]:
                    app.revealed[r][c] = True
        _play(app, "mine")
        app.message = "BOOM. Press R for a new game."
        return True
    first_number = app.neighbor[row][col]
    stack = [(col, row)]
    while len(stack) > 0:
        c, r = stack.pop()
        if app.revealed[r][c] or app.flagged[r][c]:
            continue
        app.revealed[r][c] = True
        if app.neighbor[r][c] == 0:
            for dr in [-1, 0, 1]:
                for dc in [-1, 0, 1]:
                    if dr == 0 and dc == 0:
                        continue
                    nr = r + dr
                    nc = c + dc
                    if 0 <= nr < app.rows and 0 <= nc < app.cols:
                        if not app.revealed[nr][nc] and not app.flagged[nr][nc]:
                            stack.append((nc, nr))
    if first_number == 0:
        _play(app, "reveal_empty")
    else:
        _play(app, "reveal_number", first_number)
    total = app.cols * app.rows
    if _revealed_count(app) == total - app.mine_count:
        app.game_state = "won"
        is_best = _save_best(app)
        _play(app, "win")
        if is_best:
            app.message = "You win in " + str(app.elapsed) + "s. New best."
        else:
            app.message = "You win in " + str(app.elapsed) + "s. Press R for a new game."
    else:
        app.message = "Mines left " + str(app.mines_left) + ". F toggles flag mode."
    return True

def _toggle_flag(app, col, row):
    if app.revealed[row][col]:
        return False
    if app.game_state == "ready":
        app.game_state = "playing"
    if app.flagged[row][col]:
        app.flagged[row][col] = False
        app.flags_used -= 1
        _play(app, "unflag")
    else:
        app.flagged[row][col] = True
        app.flags_used += 1
        _play(app, "flag")
    app.mines_left = app.mine_count - app.flags_used
    app.message = "Mines left " + str(app.mines_left) + ". F toggles flag mode."
    return True

def _chord(app, col, row):
    if not app.revealed[row][col]:
        return False
    target = app.neighbor[row][col]
    if target == 0:
        return False
    flags = 0
    for dr in [-1, 0, 1]:
        for dc in [-1, 0, 1]:
            if dr == 0 and dc == 0:
                continue
            nr = row + dr
            nc = col + dc
            if 0 <= nr < app.rows and 0 <= nc < app.cols and app.flagged[nr][nc]:
                flags += 1
    if flags != target:
        _play(app, "chord_fail")
        app.message = "Flags do not match. Flag all mines around this number."
        return False
    _play(app, "chord")
    for dr in [-1, 0, 1]:
        for dc in [-1, 0, 1]:
            if dr == 0 and dc == 0:
                continue
            nr = row + dr
            nc = col + dc
            if 0 <= nr < app.rows and 0 <= nc < app.cols:
                if not app.revealed[nr][nc] and not app.flagged[nr][nc]:
                    _reveal_cell(app, nc, nr)
                    if app.game_state == "lost":
                        return True
    return True

def _draw_button(app, rect, label, active):
    x, y, w, h = rect
    fill = "#f59e0b" if active else "#334155"
    drawRect(x, y, w, h, fill=fill, border="#0f172a", borderWidth=1, align="left-top")
    drawLabel(label, x + w // 2, y + h // 2 + 1, size=13, fill="white", bold=True)

def _draw_cell(app, layout, col, row):
    cell = layout["cell"]
    x = layout["board_x"] + col * cell
    y = layout["board_y"] + row * cell
    cx = x + cell // 2
    cy = y + cell // 2
    is_hover = col == app.hover_col and row == app.hover_row
    if not app.revealed[row][col]:
        fill = "#f59e0b" if is_hover else "#475569"
        drawRect(x, y, cell - 1, cell - 1, fill=fill, border="#0f172a", borderWidth=1, align="left-top")
        drawRect(x + 2, y + 2, cell - 5, 3, fill="#e2e8f0", align="left-top")
        if app.flagged[row][col]:
            drawLine(x + cell * 0.35, y + cell * 0.2, x + cell * 0.35, y + cell * 0.8, fill="white", lineWidth=2)
            drawPolygon(x + cell * 0.35, y + cell * 0.2, x + cell * 0.75, y + cell * 0.35, x + cell * 0.35, y + cell * 0.5, fill="#ef4444")
        return
    if app.board_mine[row][col]:
        drawRect(x, y, cell - 1, cell - 1, fill="#991b1b", border="#0f172a", borderWidth=1, align="left-top")
        drawCircle(cx, cy, cell * 0.28, fill="black", border="white")
        drawLine(x + 3, cy, x + cell - 3, cy, fill="black", lineWidth=2)
        drawLine(cx, y + 3, cx, y + cell - 3, fill="black", lineWidth=2)
        drawCircle(cx - cell * 0.08, cy - cell * 0.08, cell * 0.07, fill="white")
        return
    n = app.neighbor[row][col]
    drawRect(x, y, cell - 1, cell - 1, fill="#1e293b", border="#0f172a", borderWidth=1, align="left-top")
    if n > 0:
        drawLabel(str(n), cx, cy + 1, size=cell // 2, fill=NUMBER_COLORS[n], bold=True)

def onAppStart(app):
    app.difficulty = "beginner"
    app.cols = 9
    app.rows = 9
    app.mine_count = 10
    app.sfx = minesweeper_audio.sfx
    app.audio_error = ""
    app.sound_on = True
    app.flag_mode = False
    app.hover_col = -1
    app.hover_row = -1
    app.message = "Click a tile to start. F toggles flag mode."
    _load_best(app)
    _new_board(app)
    try:
        app.sfx.init(quality="high", seed=90210, master_db=-4)
    except Exception as exc:
        app.audio_error = str(exc)

def onMousePress(app, x, y):
    if app.sound_on and app.sfx is not None:
        try:
            app.sfx.resume()
        except Exception as exc:
            app.audio_error = str(exc)
    layout = _layout(app)
    for key, label, rx, ry, rw, rh in layout["diffs"]:
        if _point_in(x, y, (rx, ry, rw, rh)):
            _set_difficulty(app, key)
            _play(app, "level")
            return
    if _point_in(x, y, layout["new_game"]):
        _new_board(app)
        _play(app, "new")
        return
    if _point_in(x, y, layout["flag"]):
        app.flag_mode = not app.flag_mode
        _play(app, "click")
        return
    if _point_in(x, y, layout["sound"]):
        app.sound_on = not app.sound_on
        if app.sfx is not None:
            app.sfx.set_muted(not app.sound_on)
        _play(app, "click")
        return
    if app.game_state == "won" or app.game_state == "lost":
        return
    cell = layout["cell"]
    col = int((x - layout["board_x"]) // cell)
    row = int((y - layout["board_y"]) // cell)
    if col < 0 or col >= app.cols or row < 0 or row >= app.rows:
        return
    if app.flag_mode:
        _toggle_flag(app, col, row)
        return
    if app.revealed[row][col]:
        _chord(app, col, row)
        return
    _reveal_cell(app, col, row)

def onMouseMove(app, x, y):
    layout = _layout(app)
    cell = layout["cell"]
    col = int((x - layout["board_x"]) // cell)
    row = int((y - layout["board_y"]) // cell)
    if 0 <= col < app.cols and 0 <= row < app.rows:
        app.hover_col = col
        app.hover_row = row
    else:
        app.hover_col = -1
        app.hover_row = -1

def onKeyPress(app, key):
    k = key.lower()
    if k == "1":
        _set_difficulty(app, "beginner")
        _play(app, "level")
    elif k == "2":
        _set_difficulty(app, "intermediate")
        _play(app, "level")
    elif k == "3":
        _set_difficulty(app, "expert")
        _play(app, "level")
    elif k == "r" or k == "n":
        _new_board(app)
        _play(app, "new")
    elif k == "f":
        app.flag_mode = not app.flag_mode
        _play(app, "click")
    elif k == "m":
        app.sound_on = not app.sound_on
        if app.sfx is not None:
            app.sfx.set_muted(not app.sound_on)

def onStep(app):
    if app.game_state == "playing":
        app.step_counter += 1
        if app.step_counter % 30 == 0:
            app.elapsed += 1
            if app.elapsed % 10 == 0 and app.elapsed > 0:
                _play(app, "tick")

def redrawAll(app):
    drawRect(0, 0, 1050, 700, fill="#0f172a", align="left-top")
    drawRect(0, 0, 1050, 130, fill="#1e293b", border="#334155", align="left-top")
    drawLabel("MINESWEEPER", 525, 28, size=28, fill="white", bold=True)
    drawLabel("Flag all mines. Numbers count nearby mines.", 525, 50, size=12, fill="#94a3b8")
    layout = _layout(app)
    for key, label, rx, ry, rw, rh in layout["diffs"]:
        _draw_button(app, (rx, ry, rw, rh), label, app.difficulty == key)
    _draw_button(app, layout["new_game"], "NEW GAME", False)
    flag_label = "FLAG: ON" if app.flag_mode else "FLAG: OFF"
    _draw_button(app, layout["flag"], flag_label, app.flag_mode)
    sound_label = "SOUND: ON" if app.sound_on else "SOUND: OFF"
    _draw_button(app, layout["sound"], sound_label, app.sound_on)
    drawLabel("MINES " + str(app.mines_left), 30, 112, size=14, fill="#fbbf24", bold=True, align="left")
    drawLabel("TIME " + str(app.elapsed) + "s", 180, 112, size=14, fill="white", bold=True, align="left")
    best = app.best.get(app.difficulty)
    best_text = str(best) + "s" if best is not None else "--"
    drawLabel("BEST " + best_text, 330, 112, size=14, fill="#4ade80", bold=True, align="left")
    drawLabel(app.message, 500, 112, size=12, fill="#e2e8f0", align="left")
    for r in range(app.rows):
        for c in range(app.cols):
            _draw_cell(app, layout, c, r)
    if app.game_state == "won" or app.game_state == "lost":
        drawRect(layout["board_x"], layout["board_y"], app.cols * layout["cell"], app.rows * layout["cell"], fill="black", opacity=60, align="left-top")
        title = "YOU WIN" if app.game_state == "won" else "BOOM"
        drawLabel(title, 525, 360, size=48, fill="white", bold=True)
        drawLabel("Press R for a new game", 525, 400, size=16, fill="white")
    if app.audio_error != "":
        drawLabel("Audio: " + app.audio_error, 525, 690, size=12, fill="#f87171")
    else:
        drawLabel("1 Beginner  2 Intermediate  3 Expert  R New game  F Flag mode  M Sound", 525, 690, size=11, fill="#94a3b8")

def main():
    runApp(1050, 700)

main()
