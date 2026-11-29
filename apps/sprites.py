"""SCS app: sprites. Strict, no fallbacks, user controlled.

A 4 way scroller that shows what extensions.spritesheet can do.

The example sheet is apps/assets/spritesheet-example.png, a 4 by 4 Piskel
sheet. Row 0 is down, row 1 is up, row 2 is left, row 3 is right.

Control rules, no exceptions:
- Animation never switches on its own. Movement never changes it.
- Pick an animation with keys 1 to 4, or by clicking a chip or a frame
  in the panel below the canvas.
- Move with WASD or arrow keys, or by clicking the ground. Clicking
  sets a move target. The player walks to it. It does not change the
  animation.
- Space plays or pauses the selected animation. X steps one frame
  when paused. H toggles help. P toggles the sheet strip. R resets
  the player and clears the move target.

Metadata rules, no exceptions:
- Every grid value is required. Frame size is Auto from the measured
  sheet and cols and rows, or Explicit from the Frame W and H fields.
  Auto computes frame size and requires exact division. Explicit
  requires an exact fit. Nothing is guessed.
- Every animation needs name, frames, fps, loop, and pingpong.
- Apply requires a picked PNG file. Load Example is the only way to
  load the example. Clear removes the sheet. A failed load clears the
  sheet and shows every error. No old sheet is kept.
"""

from scs import *
from browser import window, document, aio
import extensions.spritesheet as spritesheet_ext

WINDOW = window
DOCUMENT = WINDOW.document

APP_WIDTH = 1050
APP_HEIGHT = 700
EXAMPLE_URL = "apps/assets/spritesheet-example.png"

EXAMPLE_GRID = {
    "cols": 4,
    "rows": 4,
    "margin": 0,
    "spacing": 0,
    "origin_x": 0,
    "origin_y": 0,
    "transparent_mode": "none",
    "transparent_hex": "#ffffff",
    "tolerance": 0,
}

EXAMPLE_ANIMATIONS = [
    {"name": "down", "frames": "0, 1, 2, 3", "fps": 8,
     "loop": True, "pingpong": False},
    {"name": "up", "frames": "4, 5, 6, 7", "fps": 8,
     "loop": True, "pingpong": False},
    {"name": "left", "frames": "8, 9, 10, 11", "fps": 8,
     "loop": True, "pingpong": False},
    {"name": "right", "frames": "12, 13, 14, 15", "fps": 8,
     "loop": True, "pingpong": False},
]

WORLD_WIDTH = 2100
WORLD_HEIGHT = 1400
TILE = 70
PLAYER_SPEED = 4
DEFAULT_SCALE = 4


def _clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def _el(tag, style, text=""):
    element = DOCUMENT.createElement(tag)
    element.style.cssText = style
    if text != "":
        element.textContent = text
    return element


def _section(title):
    box = _el("div", (
        "background: #161b24; border: 1px solid #2a2f3a; "
        "border-radius: 10px; padding: 12px; display: flex; "
        "flex-direction: column; gap: 10px;"
    ))
    head = _el("div", "font: 700 14px system-ui; color: #ffffff;", title)
    box.appendChild(head)
    return box


def _field(label_text, input_el, hint):
    wrap = _el("div", (
        "display: flex; flex-direction: column; gap: 4px; min-width: 0;"
    ))
    label = _el("label", "font: 600 12px system-ui; color: #c6cdd8;", label_text)
    hint_el = _el("div", "font: 11px system-ui; color: #8a93a3;", hint)
    wrap.appendChild(label)
    wrap.appendChild(input_el)
    wrap.appendChild(hint_el)
    return wrap


def _number_input(element_id, value, disabled=False):
    el = DOCUMENT.createElement("input")
    el.id = element_id
    el.type = "number"
    el.value = "" if value is None else str(value)
    if disabled:
        el.disabled = True
    el.style.cssText = (
        "width: 100%; background: #0d1117; color: #ffffff; "
        "border: 1px solid #3a4150; border-radius: 6px; padding: 7px; "
        "box-sizing: border-box;"
    )
    return el


def _text_input(element_id, value):
    el = DOCUMENT.createElement("input")
    el.id = element_id
    el.type = "text"
    el.value = value
    el.style.cssText = (
        "width: 100%; background: #0d1117; color: #ffffff; "
        "border: 1px solid #3a4150; border-radius: 6px; padding: 7px; "
        "box-sizing: border-box;"
    )
    return el


def _select(element_id, options, selected):
    el = DOCUMENT.createElement("select")
    el.id = element_id
    el.style.cssText = (
        "width: 100%; background: #0d1117; color: #ffffff; "
        "border: 1px solid #3a4150; border-radius: 6px; padding: 7px; "
        "box-sizing: border-box;"
    )
    for value, label in options:
        opt = DOCUMENT.createElement("option")
        opt.value = value
        opt.textContent = label
        if value == selected:
            opt.selected = True
        el.appendChild(opt)
    return el


def _checkbox(element_id, checked):
    el = DOCUMENT.createElement("input")
    el.id = element_id
    el.type = "checkbox"
    el.checked = checked
    el.style.cssText = "width: 18px; height: 18px; accent-color: #2b6fff;"
    return el


def _button(element_id, text, primary=False):
    el = DOCUMENT.createElement("button")
    el.id = element_id
    el.textContent = text
    if primary:
        bg = "#2b6fff"
    else:
        bg = "#3a4150"
    el.style.cssText = (
        "background: " + bg + "; color: #ffffff; border: none; "
        "border-radius: 6px; padding: 8px 14px; font: 600 13px system-ui; "
        "cursor: pointer; white-space: nowrap;"
    )
    return el


def _set_status(app, message, kind):
    app.status = message
    panel = getattr(app, "panel", None)
    if panel is None:
        return
    pill = panel["statusPill"]
    pill.textContent = message
    if kind == "error":
        pill.style.background = "#7a1f1f"
    elif kind == "loading":
        pill.style.background = "#8a6a00"
    elif kind == "ok":
        pill.style.background = "#1f6a3a"
    else:
        pill.style.background = "#3a4150"


def _show_errors(app, errors):
    panel = getattr(app, "panel", None)
    if panel is None:
        return
    box = panel["errorBox"]
    while box.firstChild is not None:
        box.removeChild(box.firstChild)
    if len(errors) == 0:
        box.style.display = "none"
        return
    box.style.display = "block"
    title = _el("div", "font: 700 13px system-ui; color: #ffffff;",
                "Fix these before Apply runs:")
    box.appendChild(title)
    for error in errors:
        line = _el("div", "font: 13px system-ui; color: #ffd7d7;", "- " + error)
        box.appendChild(line)


def _clear_sheet(app, message, kind):
    app.sheet = None
    app.sprite = None
    app.selectedAnimation = ""
    app.moveTarget = None
    app.loading = False
    _set_status(app, message, kind)
    _refresh_chips(app)
    _refresh_preview(app)


def _parse_int_field(raw, name, errors, minimum):
    text = (raw or "").strip()
    if text == "":
        errors.append(name + " is required.")
        return None
    try:
        value = int(text)
    except ValueError:
        errors.append(name + " must be an integer.")
        return None
    if value < minimum:
        errors.append(name + " must be at least %d." % (minimum,))
        return None
    return value


def _parse_frame_list(raw, name, errors):
    parts = (raw or "").replace(";", ",").split(",")
    frames = []
    for part in parts:
        part = part.strip()
        if part == "":
            continue
        try:
            frames.append(int(part))
        except ValueError:
            errors.append("Animation %s frames must be integers like 0, 1, 2, 3." % (name,))
            return []
    if len(frames) == 0:
        errors.append("Animation %s needs at least one frame." % (name,))
    return frames


def _read_panel(app):
    panel = app.panel
    errors = []
    cols = _parse_int_field(panel["cols"].value, "Cols", errors, 1)
    rows = _parse_int_field(panel["rows"].value, "Rows", errors, 1)
    margin = _parse_int_field(panel["margin"].value, "Margin", errors, 0)
    spacing = _parse_int_field(panel["spacing"].value, "Spacing", errors, 0)
    origin_x = _parse_int_field(panel["originX"].value, "Origin X", errors, 0)
    origin_y = _parse_int_field(panel["originY"].value, "Origin Y", errors, 0)
    tolerance = _parse_int_field(panel["tolerance"].value, "Tolerance", errors, 0)
    scale = _parse_int_field(panel["scale"].value, "Scale", errors, 1)
    if scale is not None and scale > 12:
        errors.append("Scale must be 1 to 12.")
    frame_mode = panel["frameMode"].value
    frame_w = None
    frame_h = None
    if frame_mode == "explicit":
        frame_w = _parse_int_field(panel["frameW"].value, "Frame W", errors, 1)
        frame_h = _parse_int_field(panel["frameH"].value, "Frame H", errors, 1)
    elif frame_mode != "auto":
        errors.append("Frame size mode must be Auto or Explicit.")
    transparent_mode = panel["transparentMode"].value
    transparent_color = None
    if transparent_mode == "none":
        transparent_color = None
    elif transparent_mode == "white":
        transparent_color = (255, 255, 255)
    elif transparent_mode == "black":
        transparent_color = (0, 0, 0)
    elif transparent_mode == "custom":
        hex_text = (panel["transparentHex"].value or "").strip()
        if len(hex_text) != 7 or not hex_text.startswith("#"):
            errors.append("Custom transparent color must be #rrggbb.")
        else:
            try:
                transparent_color = (
                    int(hex_text[1:3], 16),
                    int(hex_text[3:5], 16),
                    int(hex_text[5:7], 16),
                )
            except ValueError:
                errors.append("Custom transparent color must be #rrggbb.")
    else:
        errors.append("Transparent mode is not recognised.")
    animations = {}
    seen = set()
    for row in app.animRows:
        name = (row["name"].value or "").strip()
        if name == "":
            errors.append("Every animation needs a name.")
            continue
        if name in seen:
            errors.append("Animation name %r is used twice." % (name,))
            continue
        seen.add(name)
        frames = _parse_frame_list(row["frames"].value, name, errors)
        fps = _parse_int_field(row["fps"].value, "FPS for " + name, errors, 1)
        if fps is None:
            continue
        animations[name] = {
            "frames": frames,
            "fps": fps,
            "loop": bool(row["loop"].checked),
            "pingpong": bool(row["pingpong"].checked),
        }
    if len(animations) == 0:
        errors.append("Add at least one animation.")
    return {
        "cols": cols,
        "rows": rows,
        "margin": margin,
        "spacing": spacing,
        "origin_x": origin_x,
        "origin_y": origin_y,
        "tolerance": tolerance,
        "scale": scale,
        "frame_mode": frame_mode,
        "frame_w": frame_w,
        "frame_h": frame_h,
        "transparent_color": transparent_color,
        "animations": animations,
    }, errors


def _add_animation_row(app, name, frames_text, fps, loop, pingpong):
    row = _el("div", (
        "display: grid; grid-template-columns: 1.2fr 1.6fr 0.6fr 0.5fr 0.7fr 0.6fr; "
        "gap: 8px; align-items: center;"
    ))
    name_in = _text_input("", name)
    frames_in = _text_input("", frames_text)
    fps_in = _number_input("", fps)
    loop_in = _checkbox("", loop)
    ping_in = _checkbox("", pingpong)
    remove_btn = _button("", "Remove")
    remove_btn.style.background = "#5a2323"
    row.appendChild(name_in)
    row.appendChild(frames_in)
    row.appendChild(fps_in)
    row.appendChild(loop_in)
    row.appendChild(ping_in)
    row.appendChild(remove_btn)
    entry = {
        "row": row, "name": name_in, "frames": frames_in,
        "fps": fps_in, "loop": loop_in, "pingpong": ping_in,
    }
    app.animRows.append(entry)
    app.panel["animRows"].appendChild(row)

    def _on_remove(event):
        current_name = (entry["name"].value or "").strip()
        if entry in app.animRows:
            app.animRows.remove(entry)
        row.remove()
        if app.selectedAnimation == current_name:
            app.selectedAnimation = ""
            if app.sprite is not None:
                app.sprite = None
            _clear_sheet_keep_panel(app)

    remove_btn.bind("click", _on_remove)
    return entry


def _clear_sheet_keep_panel(app):
    # Used only when the user removes the selected animation row.
    # The sheet is cleared because the animation set no longer matches.
    app.sheet = None
    app.sprite = None
    app.selectedAnimation = ""
    app.moveTarget = None
    _set_status(app, "Animation removed. Press Apply to load again.", "error")
    _refresh_chips(app)
    _refresh_preview(app)


def _set_example_panel(app):
    panel = app.panel
    panel["cols"].value = str(EXAMPLE_GRID["cols"])
    panel["rows"].value = str(EXAMPLE_GRID["rows"])
    panel["margin"].value = str(EXAMPLE_GRID["margin"])
    panel["spacing"].value = str(EXAMPLE_GRID["spacing"])
    panel["originX"].value = str(EXAMPLE_GRID["origin_x"])
    panel["originY"].value = str(EXAMPLE_GRID["origin_y"])
    panel["transparentMode"].value = EXAMPLE_GRID["transparent_mode"]
    panel["transparentHex"].value = EXAMPLE_GRID["transparent_hex"]
    panel["tolerance"].value = str(EXAMPLE_GRID["tolerance"])
    panel["scale"].value = str(DEFAULT_SCALE)
    panel["frameMode"].value = "auto"
    panel["frameW"].value = ""
    panel["frameH"].value = ""
    panel["frameW"].disabled = True
    panel["frameH"].disabled = True
    while len(app.animRows) > 0:
        entry = app.animRows.pop()
        entry["row"].remove()
    for spec in EXAMPLE_ANIMATIONS:
        _add_animation_row(
            app, spec["name"], spec["frames"], spec["fps"],
            spec["loop"], spec["pingpong"],
        )


def _refresh_chips(app):
    panel = getattr(app, "panel", None)
    if panel is None:
        return
    box = panel["chips"]
    while box.firstChild is not None:
        box.removeChild(box.firstChild)
    if app.sheet is None:
        note = _el("div", "font: 13px system-ui; color: #8a93a3;",
                   "No sheet loaded. Pick a file, set the grid, press Apply.")
        box.appendChild(note)
        return
    for name in sorted(app.sheet.animation_names):
        btn = _button("", name, primary=(name == app.selectedAnimation))
        if name != app.selectedAnimation:
            btn.style.background = "#2a2f3a"
        box.appendChild(btn)

        def _on_chip(event, picked=name):
            _select_animation(app, picked, 0)

        btn.bind("click", _on_chip)


def _refresh_preview(app):
    panel = getattr(app, "panel", None)
    if panel is None:
        return
    box = panel["preview"]
    while box.firstChild is not None:
        box.removeChild(box.firstChild)
    if app.sheet is None or app.sprite is None:
        note = _el("div", "font: 13px system-ui; color: #8a93a3;",
                   "Frame preview appears after a sheet loads.")
        box.appendChild(note)
        return
    for name in sorted(app.sheet.animation_names):
        animation = app.sheet.get_animation(name)
        row = _el("div", (
            "display: flex; gap: 8px; align-items: center; flex-wrap: wrap;"
        ))
        label = _el("div", (
            "font: 600 12px system-ui; color: #ffffff; min-width: 90px;"
        ), name + ":")
        row.appendChild(label)
        for position, frame_index in enumerate(animation.frames):
            try:
                url = app.sheet.frame_data_url(frame_index)
            except Exception as exc:
                _show_errors(app, ["Could not slice frame %d: %s" % (frame_index, exc)])
                return
            img = DOCUMENT.createElement("img")
            img.src = url
            is_current = (
                name == app.selectedAnimation
                and position == app.sprite.current_position
            )
            if is_current:
                img.style.cssText = (
                    "width: 44px; height: 44px; image-rendering: pixelated; "
                    "border: 3px solid #ffd75e; border-radius: 4px; cursor: pointer; "
                    "background: #ffffff;"
                )
            else:
                img.style.cssText = (
                    "width: 44px; height: 44px; image-rendering: pixelated; "
                    "border: 1px solid #3a4150; border-radius: 4px; cursor: pointer; "
                    "background: #ffffff;"
                )
            img.title = "%s frame %d" % (name, frame_index)
            row.appendChild(img)

            def _on_thumb(event, picked=name, pos=position):
                _select_animation(app, picked, pos)

            img.bind("click", _on_thumb)
        box.appendChild(row)


def _select_animation(app, name, position):
    if app.sheet is None or app.sprite is None:
        _set_status(app, "No sheet loaded.", "error")
        return
    if name not in app.sheet.animation_names:
        _set_status(app, "Unknown animation: " + name, "error")
        return
    was_playing = app.sprite.playing
    app.sprite.play(name)
    app.selectedAnimation = name
    try:
        app.sprite.jump_to_position(position)
    except Exception as exc:
        _show_errors(app, [str(exc)])
        return
    if was_playing:
        app.sprite.resume()
    else:
        app.sprite.pause()
    _set_status(app, "Selected animation: " + name, "ready")
    _refresh_chips(app)
    _refresh_preview(app)


def _build_panel(app):
    old = DOCUMENT.getElementById("sprites-panel")
    if old is not None:
        old.remove()
    panel = _el("div", (
        "width: 1050px; margin: 12px auto 24px auto; background: #0f131a; "
        "border: 1px solid #2a2f3a; border-radius: 12px; padding: 16px; "
        "display: flex; flex-direction: column; gap: 14px; "
        "font-family: system-ui; box-sizing: border-box; color: #e8ecf1;"
    ))
    panel.id = "sprites-panel"
    header = _el("div", (
        "display: flex; justify-content: space-between; align-items: center; gap: 12px;"
    ))
    title = _el("div", "font: 700 17px system-ui; color: #ffffff;",
                "Spritesheet Studio")
    status_pill = _el("div", (
        "background: #3a4150; color: #ffffff; border-radius: 999px; "
        "padding: 6px 12px; font: 600 12px system-ui; white-space: nowrap;"
    ), "No sheet loaded.")
    header.appendChild(title)
    header.appendChild(status_pill)
    panel.appendChild(header)

    error_box = _el("div", (
        "display: none; background: #4a1a1a; border: 1px solid #a33; "
        "border-radius: 8px; padding: 10px; flex-direction: column; gap: 4px;"
    ))
    panel.appendChild(error_box)

    source = _section("1. Source: pick a PNG first")
    source_row = _el("div", "display: flex; gap: 10px; align-items: center; flex-wrap: wrap;")
    file_input = DOCUMENT.createElement("input")
    file_input.id = "sprites-file"
    file_input.type = "file"
    file_input.accept = ".png,image/png"
    file_input.style.cssText = "color: #d7dce3; font: 13px system-ui;"
    file_info = _el("div", "font: 13px system-ui; color: #aeb8c6;", "No file picked.")
    apply_btn = _button("sprites-apply", "Apply", primary=True)
    example_btn = _button("sprites-example", "Load Example")
    clear_btn = _button("sprites-clear", "Clear")
    clear_btn.style.background = "#5a2323"
    source_row.appendChild(file_input)
    source_row.appendChild(file_info)
    source_row.appendChild(apply_btn)
    source_row.appendChild(example_btn)
    source_row.appendChild(clear_btn)
    source.appendChild(source_row)
    source.appendChild(file_info)
    source.appendChild(_el("div", "font: 12px system-ui; color: #8a93a3;",
        "Apply loads only the picked file. Load Example loads only the example. "
        "Clear removes the sheet. Nothing loads on its own."))
    panel.appendChild(source)

    grid = _section("2. Grid and frames: every field is required")
    grid_fields = _el("div", (
        "display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px;"
    ))
    cols_in = _number_input("sprites-cols", EXAMPLE_GRID["cols"])
    rows_in = _number_input("sprites-rows", EXAMPLE_GRID["rows"])
    frame_mode = _select("sprites-frame-mode",
        [("auto", "Auto from sheet size"), ("explicit", "Explicit Frame W and H")],
        "auto")
    frame_w_in = _number_input("sprites-frame-w", None, disabled=True)
    frame_h_in = _number_input("sprites-frame-h", None, disabled=True)
    margin_in = _number_input("sprites-margin", 0)
    spacing_in = _number_input("sprites-spacing", 0)
    origin_x_in = _number_input("sprites-origin-x", 0)
    origin_y_in = _number_input("sprites-origin-y", 0)
    transparent_mode = _select("sprites-transparent",
        [("none", "None"), ("white", "White"), ("black", "Black"), ("custom", "Custom #rrggbb")],
        "none")
    transparent_hex = _text_input("sprites-transparent-hex", "#ffffff")
    tolerance_in = _number_input("sprites-tolerance", 0)
    scale_in = _number_input("sprites-scale", DEFAULT_SCALE)
    grid_fields.appendChild(_field("Cols", cols_in, "Columns in the sheet."))
    grid_fields.appendChild(_field("Rows", rows_in, "Rows in the sheet."))
    grid_fields.appendChild(_field("Frame size mode", frame_mode,
        "Auto divides the measured sheet. Explicit uses Frame W and H."))
    grid_fields.appendChild(_field("Scale (display only)", scale_in,
        "Display scale. 1 to 12. Does not change the sheet."))
    grid_fields.appendChild(_field("Frame W", frame_w_in,
        "Required only in Explicit mode."))
    grid_fields.appendChild(_field("Frame H", frame_h_in,
        "Required only in Explicit mode."))
    grid_fields.appendChild(_field("Margin", margin_in,
        "Outer margin on all sides."))
    grid_fields.appendChild(_field("Spacing", spacing_in,
        "Gap between frames."))
    grid_fields.appendChild(_field("Origin X", origin_x_in,
        "Grid start, left edge. Usually 0."))
    grid_fields.appendChild(_field("Origin Y", origin_y_in,
        "Grid start, top edge. Usually 0."))
    grid_fields.appendChild(_field("Transparent color", transparent_mode,
        "Pixels that match become clear."))
    grid_fields.appendChild(_field("Custom hex", transparent_hex,
        "Only for Custom mode, like #ffffff."))
    grid_fields.appendChild(_field("Tolerance", tolerance_in,
        "0 is exact match. Higher allows near matches."))
    grid.appendChild(grid_fields)
    panel.appendChild(grid)

    anim = _section("3. Animations: every row needs name, frames, fps, loop, pingpong")
    anim_header = _el("div", (
        "display: grid; grid-template-columns: 1.2fr 1.6fr 0.6fr 0.5fr 0.7fr 0.6fr; "
        "gap: 8px; font: 600 12px system-ui; color: #c6cdd8;"
    ))
    for head_text in ["Name", "Frames (global indices)", "FPS", "Loop", "Pingpong", ""]:
        anim_header.appendChild(_el("div", "", head_text))
    anim.appendChild(anim_header)
    anim_rows = _el("div", "display: flex; flex-direction: column; gap: 8px;")
    anim.appendChild(anim_rows)
    add_btn = _button("sprites-add-anim", "Add animation")
    anim.appendChild(add_btn)
    anim.appendChild(_el("div", "font: 12px system-ui; color: #8a93a3;",
        "Frames are global indices. Row 0 of a 4 column sheet is 0, 1, 2, 3. "
        "Row 1 is 4, 5, 6, 7. Press 1 to 4 to pick the first four rows in this list."))
    panel.appendChild(anim)

    playback = _section("4. Playback: you pick, you play, you step")
    playback_row = _el("div", "display: flex; gap: 10px; align-items: center; flex-wrap: wrap;")
    chips = _el("div", "display: flex; gap: 8px; flex-wrap: wrap;")
    play_btn = _button("sprites-play", "Play / Pause")
    step_btn = _button("sprites-step", "Step 1 frame")
    reset_frame_btn = _button("sprites-reset-frame", "Back to frame 0")
    playback_row.appendChild(chips)
    playback_row.appendChild(play_btn)
    playback_row.appendChild(step_btn)
    playback_row.appendChild(reset_frame_btn)
    playback.appendChild(playback_row)
    preview = _el("div", (
        "display: flex; flex-direction: column; gap: 10px; "
        "max-height: 220px; overflow-y: auto; padding: 8px; "
        "background: #0d1117; border: 1px solid #2a2f3a; border-radius: 8px;"
    ))
    preview.appendChild(_el("div", "font: 13px system-ui; color: #8a93a3;",
        "Frame preview appears after a sheet loads. Click a frame to pick "
        "that animation and jump to that frame."))
    playback.appendChild(preview)
    panel.appendChild(playback)

    help_text = _el("div", "font: 12px system-ui; color: #8a93a3;",
        "Keys: 1 to 4 pick animation. WASD or arrows move. Click the ground to "
        "walk to a point. Space plays or pauses. X steps one frame. H help. "
        "P sheet strip. R reset player. Typing in this panel never moves the player.")
    panel.appendChild(help_text)

    DOCUMENT.body.appendChild(panel)
    app.panel = {
        "statusPill": status_pill,
        "errorBox": error_box,
        "file": file_input,
        "fileInfo": file_info,
        "cols": cols_in,
        "rows": rows_in,
        "frameMode": frame_mode,
        "frameW": frame_w_in,
        "frameH": frame_h_in,
        "margin": margin_in,
        "spacing": spacing_in,
        "originX": origin_x_in,
        "originY": origin_y_in,
        "transparentMode": transparent_mode,
        "transparentHex": transparent_hex,
        "tolerance": tolerance_in,
        "scale": scale_in,
        "animRows": anim_rows,
        "chips": chips,
        "preview": preview,
        "apply": apply_btn,
        "example": example_btn,
        "clear": clear_btn,
        "play": play_btn,
        "step": step_btn,
        "resetFrame": reset_frame_btn,
    }
    app.animRows = []
    for spec in EXAMPLE_ANIMATIONS:
        _add_animation_row(
            app, spec["name"], spec["frames"], spec["fps"],
            spec["loop"], spec["pingpong"],
        )

    def _on_file_change(event):
        files = file_input.files
        if files is not None and files.length > 0:
            picked = files[0]
            app.uploadedFile = picked
            file_info.textContent = "Picked: %s (%d bytes). Set the grid, then press Apply." % (
                picked.name, picked.size,
            )
            _set_status(app, "File picked. Press Apply.", "ready")
        else:
            app.uploadedFile = None
            file_info.textContent = "No file picked."
            _set_status(app, "No file picked.", "ready")

    def _on_frame_mode_change(event):
        if frame_mode.value == "explicit":
            frame_w_in.disabled = False
            frame_h_in.disabled = False
        else:
            frame_w_in.disabled = True
            frame_h_in.disabled = True
            frame_w_in.value = ""
            frame_h_in.value = ""

    def _on_apply_click(event):
        aio.run(_apply_panel(app))

    def _on_example_click(event):
        _set_example_panel(app)
        app.uploadedFile = None
        file_input.value = ""
        file_info.textContent = "Example selected. Press Apply is not needed. Loading now."
        aio.run(_load_example(app))

    def _on_clear_click(event):
        file_input.value = ""
        app.uploadedFile = None
        file_info.textContent = "No file picked."
        _show_errors(app, [])
        _clear_sheet(app, "Cleared. Pick a file or Load Example.", "ready")

    def _on_add_click(event):
        number = len(app.animRows) + 1
        _add_animation_row(app, "anim%d" % (number,), "0", 8, True, False)

    def _on_play_click(event):
        if app.sprite is None:
            _set_status(app, "No sheet loaded.", "error")
            return
        if app.sprite.playing:
            app.sprite.pause()
            _set_status(app, "Paused: " + app.selectedAnimation, "ready")
        else:
            app.sprite.resume()
            _set_status(app, "Playing: " + app.selectedAnimation, "ready")
        _refresh_preview(app)

    def _on_step_click(event):
        if app.sprite is None:
            _set_status(app, "No sheet loaded.", "error")
            return
        app.sprite.pause()
        animation = app.sprite.current_animation
        next_pos = (app.sprite.current_position + 1) % animation.frame_count
        app.sprite.jump_to_position(next_pos)
        _refresh_preview(app)

    def _on_reset_frame_click(event):
        if app.sprite is None:
            _set_status(app, "No sheet loaded.", "error")
            return
        app.sprite.jump_to_position(0)
        app.sprite.pause()
        _refresh_preview(app)

    file_input.bind("change", _on_file_change)
    frame_mode.bind("change", _on_frame_mode_change)
    apply_btn.bind("click", _on_apply_click)
    example_btn.bind("click", _on_example_click)
    clear_btn.bind("click", _on_clear_click)
    add_btn.bind("click", _on_add_click)
    play_btn.bind("click", _on_play_click)
    step_btn.bind("click", _on_step_click)
    reset_frame_btn.bind("click", _on_reset_frame_click)


async def _measure_src(src):
    def _executor(resolve, reject):
        img = WINDOW.Image.new()
        img.crossOrigin = "anonymous"

        def _on_load(event):
            resolve(img)

        def _on_error(event):
            reject(WINDOW.Error.new("Failed to load image: " + str(src)))

        img.onload = _on_load
        img.onerror = _on_error
        img.src = src

    image = await WINDOW.Promise.new(_executor)
    width = image.naturalWidth
    height = image.naturalHeight
    if width < 1 or height < 1:
        raise spritesheet_ext.SpritesheetError(
            "Measured image has no size.", code="load_failed"
        )
    return int(width), int(height)


async def _measure_file(file):
    object_url = WINDOW.URL.createObjectURL(file)
    try:
        return await _measure_src(object_url)
    finally:
        WINDOW.URL.revokeObjectURL(object_url)


def _resolve_frame_size(values, sheet_w, sheet_h, errors):
    if values["frame_mode"] == "explicit":
        if values["frame_w"] is None or values["frame_h"] is None:
            return None, None
        return values["frame_w"], values["frame_h"]
    # Auto mode: compute from measured sheet and grid, require exact fit.
    cols = values["cols"]
    rows = values["rows"]
    margin = values["margin"]
    spacing = values["spacing"]
    origin_x = values["origin_x"]
    origin_y = values["origin_y"]
    if cols is None or rows is None or margin is None or spacing is None:
        return None, None
    usable_w = sheet_w - origin_x - 2 * margin - (cols - 1) * spacing
    usable_h = sheet_h - origin_y - 2 * margin - (rows - 1) * spacing
    if usable_w < cols or usable_h < rows:
        errors.append(
            "Grid does not fit the measured sheet %dx%d. "
            "Check cols, rows, margin, spacing, origin." % (sheet_w, sheet_h)
        )
        return None, None
    if usable_w % cols != 0:
        errors.append(
            "Auto frame width is %d / %d, not exact. "
            "Fix cols, margin, spacing, or origin, or use Explicit mode."
            % (usable_w, cols)
        )
        return None, None
    if usable_h % rows != 0:
        errors.append(
            "Auto frame height is %d / %d, not exact. "
            "Fix rows, margin, spacing, or origin, or use Explicit mode."
            % (usable_h, rows)
        )
        return None, None
    frame_w = usable_w // cols
    frame_h = usable_h // rows
    panel = app_panel_frame_inputs()
    if panel is not None:
        panel[0].value = str(frame_w)
        panel[1].value = str(frame_h)
    return frame_w, frame_h


def app_panel_frame_inputs():
    # Filled in by onAppStart via app reference. Kept as a tiny hook so
    # _resolve_frame_size can show the computed size without globals.
    return _FRAME_INPUTS_HOLDER[0]


_FRAME_INPUTS_HOLDER = [None]


async def _load_example(app):
    _show_errors(app, [])
    _set_status(app, "Loading example sheet.", "loading")
    app.loading = True
    _set_example_panel(app)
    values, errors = _read_panel(app)
    if len(errors) > 0:
        _show_errors(app, errors)
        _clear_sheet(app, "Example panel has errors.", "error")
        return
    try:
        sheet_w, sheet_h = await _measure_src(EXAMPLE_URL)
    except Exception as exc:
        _show_errors(app, [str(exc)])
        _clear_sheet(app, "Example failed to measure.", "error")
        return
    frame_w, frame_h = _resolve_frame_size(values, sheet_w, sheet_h, errors)
    if len(errors) > 0:
        _show_errors(app, errors)
        _clear_sheet(app, "Example grid does not fit.", "error")
        return
    try:
        sheet = await spritesheet_ext.Spritesheet.from_url(
            EXAMPLE_URL,
            cols=values["cols"], rows=values["rows"],
            frame_width=frame_w, frame_height=frame_h,
            margin=values["margin"], spacing=values["spacing"],
            origin_x=values["origin_x"], origin_y=values["origin_y"],
            animations=values["animations"],
            transparent_color=values["transparent_color"],
            transparent_tolerance=values["tolerance"],
        )
    except Exception as exc:
        _show_errors(app, [str(exc)])
        _clear_sheet(app, "Example failed to load.", "error")
        return
    _install_sheet(app, sheet, values["scale"], "Example loaded.")


async def _apply_panel(app):
    _show_errors(app, [])
    if app.uploadedFile is None:
        _show_errors(app, ["Pick a PNG file first. Apply loads only the picked file."])
        _set_status(app, "No file picked.", "error")
        return
    values, errors = _read_panel(app)
    if len(errors) > 0:
        _show_errors(app, errors)
        _set_status(app, "Fix the panel errors.", "error")
        return
    _set_status(app, "Measuring sheet.", "loading")
    app.loading = True
    try:
        sheet_w, sheet_h = await _measure_file(app.uploadedFile)
    except Exception as exc:
        _show_errors(app, [str(exc)])
        _clear_sheet(app, "Could not measure the picked file.", "error")
        return
    frame_w, frame_h = _resolve_frame_size(values, sheet_w, sheet_h, errors)
    if len(errors) > 0:
        _show_errors(app, errors)
        _clear_sheet(app, "Grid does not fit the picked file.", "error")
        return
    _set_status(app, "Loading picked sheet.", "loading")
    try:
        sheet = await spritesheet_ext.Spritesheet.from_file(
            app.uploadedFile,
            cols=values["cols"], rows=values["rows"],
            frame_width=frame_w, frame_height=frame_h,
            margin=values["margin"], spacing=values["spacing"],
            origin_x=values["origin_x"], origin_y=values["origin_y"],
            animations=values["animations"],
            transparent_color=values["transparent_color"],
            transparent_tolerance=values["tolerance"],
        )
    except Exception as exc:
        _show_errors(app, [str(exc)])
        _clear_sheet(app, "Picked file failed to load.", "error")
        return
    _install_sheet(app, sheet, values["scale"], "Your sheet loaded.")


def _install_sheet(app, sheet, scale, label):
    app.sheet = sheet
    app.scale = scale
    names = sorted(sheet.animation_names)
    first = names[0]
    app.selectedAnimation = first
    app.sprite = spritesheet_ext.Sprite(sheet, first, app.stepsPerSecond)
    app.loading = False
    app.error = ""
    _set_status(app, label, "ok")
    _show_errors(app, [])
    _refresh_chips(app)
    _refresh_preview(app)


def _panel_has_focus():
    active = DOCUMENT.activeElement
    if active is None:
        return False
    tag = (active.tagName or "").lower()
    return tag in ("input", "select", "textarea", "button")


def onAppStart(app):
    app.width = APP_WIDTH
    app.height = APP_HEIGHT
    app.background = rgb(18, 22, 28)
    app.stepsPerSecond = 50
    app.playerX = WORLD_WIDTH // 2
    app.playerY = WORLD_HEIGHT // 2
    app.cameraX = app.playerX - APP_WIDTH // 2
    app.cameraY = app.playerY - APP_HEIGHT // 2
    app.heldKeys = set()
    app.moveTarget = None
    app.selectedAnimation = ""
    app.scale = DEFAULT_SCALE
    app.sheet = None
    app.sprite = None
    app.loading = False
    app.error = ""
    app.status = "No sheet loaded."
    app.uploadedFile = None
    app.showSheet = False
    app.showHelp = False
    app.lastPreviewFrame = -1
    app.panel = None
    app.animRows = []
    _build_panel(app)
    _FRAME_INPUTS_HOLDER[0] = (app.panel["frameW"], app.panel["frameH"])
    _set_status(app, "Pick a file or press Load Example.", "ready")
    _refresh_chips(app)
    _refresh_preview(app)


def onKeyHold(app, keys):
    app.heldKeys = set(keys)


def onKeyPress(app, key):
    if _panel_has_focus():
        return
    if key == "h":
        app.showHelp = not app.showHelp
    elif key == "p":
        app.showSheet = not app.showSheet
    elif key == "r":
        app.playerX = WORLD_WIDTH // 2
        app.playerY = WORLD_HEIGHT // 2
        app.moveTarget = None
        app.heldKeys = set()
    elif key == "space":
        if app.sprite is not None:
            if app.sprite.playing:
                app.sprite.pause()
            else:
                app.sprite.resume()
            _refresh_preview(app)
    elif key == "x":
        if app.sprite is not None:
            app.sprite.pause()
            animation = app.sprite.current_animation
            next_pos = (app.sprite.current_position + 1) % animation.frame_count
            app.sprite.jump_to_position(next_pos)
            _refresh_preview(app)
    elif key in ("1", "2", "3", "4"):
        if app.sheet is None:
            return
        names = sorted(app.sheet.animation_names)
        index = int(key) - 1
        if index < len(names):
            _select_animation(app, names[index], 0)


def onStep(app):
    dx = 0
    dy = 0
    held = app.heldKeys
    if "left" in held or "a" in held:
        dx -= 1
    if "right" in held or "d" in held:
        dx += 1
    if "up" in held or "w" in held:
        dy -= 1
    if "down" in held or "s" in held:
        dy += 1
    if dx != 0 or dy != 0:
        app.moveTarget = None
        step = PLAYER_SPEED
        if dx != 0 and dy != 0:
            step = 3
        app.playerX = _clamp(app.playerX + dx * step, 0, WORLD_WIDTH)
        app.playerY = _clamp(app.playerY + dy * step, 0, WORLD_HEIGHT)
    elif app.moveTarget is not None:
        target_x, target_y = app.moveTarget
        diff_x = target_x - app.playerX
        diff_y = target_y - app.playerY
        dist = (diff_x * diff_x + diff_y * diff_y) ** 0.5
        if dist <= PLAYER_SPEED:
            app.playerX = target_x
            app.playerY = target_y
            app.moveTarget = None
        else:
            app.playerX += diff_x / dist * PLAYER_SPEED
            app.playerY += diff_y / dist * PLAYER_SPEED
    app.cameraX = _clamp(app.playerX - APP_WIDTH // 2, 0, WORLD_WIDTH - APP_WIDTH)
    app.cameraY = _clamp(app.playerY - APP_HEIGHT // 2, 0, WORLD_HEIGHT - APP_HEIGHT)
    if app.sprite is not None and app.sprite.playing:
        app.sprite.advance(1)
        if app.sprite.current_frame_index != app.lastPreviewFrame:
            app.lastPreviewFrame = app.sprite.current_frame_index
            _refresh_preview(app)


def onMousePress(app, x, y):
    if y < 56 or y > 644:
        return
    if app.showSheet and y >= 505 and y <= 620:
        return
    world_x = x + app.cameraX
    world_y = y + app.cameraY
    app.moveTarget = (world_x, world_y)


def _draw_ground(app):
    start_tx = int(app.cameraX // TILE)
    start_ty = int(app.cameraY // TILE)
    end_tx = int((app.cameraX + APP_WIDTH) // TILE) + 1
    end_ty = int((app.cameraY + APP_HEIGHT) // TILE) + 1
    for ty in range(start_ty, end_ty + 1):
        for tx in range(start_tx, end_tx + 1):
            world_cx = tx * TILE + TILE // 2
            world_cy = ty * TILE + TILE // 2
            screen_x = world_cx - app.cameraX
            screen_y = world_cy - app.cameraY
            if (tx + ty) % 2 == 0:
                fill = rgb(74, 124, 62)
            else:
                fill = rgb(66, 112, 56)
            drawRect(screen_x, screen_y, TILE, TILE, fill=fill)
            h = (tx * 73856093 ^ ty * 19349663) % 100
            if h < 8:
                drawCircle(screen_x, screen_y, 5, fill=rgb(255, 220, 90))
            elif h < 14:
                drawRect(screen_x, screen_y, 12, 8, fill=rgb(120, 120, 130))
    world_cx = WORLD_WIDTH // 2 - app.cameraX
    world_cy = WORLD_HEIGHT // 2 - app.cameraY
    drawRect(world_cx, world_cy, WORLD_WIDTH, WORLD_HEIGHT,
             fill=None, border=rgb(255, 255, 255), borderWidth=3)
    if app.moveTarget is not None:
        target_x, target_y = app.moveTarget
        screen_tx = target_x - app.cameraX
        screen_ty = target_y - app.cameraY
        drawCircle(screen_tx, screen_ty, 10, fill=None,
                   border=rgb(255, 215, 94), borderWidth=3)
        drawCircle(screen_tx, screen_ty, 3, fill=rgb(255, 215, 94))


def _draw_hud(app):
    drawRect(0, 0, APP_WIDTH, 56, fill=rgb(10, 12, 16), align="topLeft")
    drawLabel("SPRITES", 16, 28, fill="white", size=20, bold=True, align="left")
    if app.loading:
        drawLabel("Loading sheet.", 180, 28, fill="white", size=14, align="left")
    elif app.sheet is None:
        drawLabel("No sheet. Use the panel below.", 180, 28,
                  fill=rgb(255, 180, 180), size=14, align="left")
    elif app.sprite is not None:
        state = "playing" if app.sprite.playing else "paused"
        info = "%s  frame %d  %s  at %d, %d" % (
            app.selectedAnimation, app.sprite.current_frame_index, state,
            int(app.playerX), int(app.playerY),
        )
        drawLabel(info, 180, 28, fill="white", size=14, align="left")
    drawRect(0, 644, APP_WIDTH, 56, fill=rgb(10, 12, 16), align="topLeft")
    drawLabel(
        "1-4 pick animation. WASD or arrows move. Click ground to walk there. "
        "Space play or pause. S step.",
        16, 672, fill="white", size=13, align="left",
    )


def _draw_help(app):
    drawRect(525, 350, 640, 320, fill=rgb(20, 24, 32),
             border=rgb(255, 255, 255), borderWidth=2)
    drawLabel("How this works", 525, 225, fill="white", size=20, bold=True)
    lines = [
        "Animation never switches on its own.",
        "Pick it with 1 to 4, or by clicking a chip or frame below.",
        "Move with WASD, arrows, or by clicking the ground.",
        "Movement never changes the animation.",
        "Space plays or pauses. S steps one frame.",
        "Apply needs a picked file. Load Example is separate.",
    ]
    y = 262
    for line in lines:
        drawLabel(line, 525, y, fill="white", size=14)
        y += 30


def _draw_sheet_preview(app):
    if app.sheet is None:
        return
    count = app.sheet.frame_count
    shown = count if count < 16 else 16
    drawRect(525, 560, 860, 110, fill=rgb(20, 24, 32),
             border=rgb(255, 255, 255), borderWidth=1)
    drawLabel("Sheet frames", 525, 518, fill="white", size=13, bold=True)
    x = 525 - (shown - 1) * 26
    for index in range(shown):
        url = app.sheet.frame_data_url(index)
        drawRect(x, 565, 46, 46, fill=rgb(255, 255, 255))
        drawImage(url, x, 565, 44, 44)
        if app.sprite is not None and index == app.sprite.current_frame_index:
            drawRect(x, 565, 50, 50, fill=None,
                     border=rgb(255, 220, 90), borderWidth=3)
        x += 52


def redrawAll(app):
    _draw_ground(app)
    if app.loading:
        drawLabel("Loading sheet.", 525, 350, fill="white", size=22, bold=True)
        _draw_hud(app)
        return
    if app.sheet is None or app.sprite is None:
        drawLabel("No sheet loaded.", 525, 320, fill="white", size=20, bold=True)
        drawLabel("Pick a PNG below, set the grid, press Apply.",
                  525, 360, fill="white", size=14)
        drawLabel("Or press Load Example.", 525, 388, fill="white", size=14)
        _draw_hud(app)
        return
    screen_x = app.playerX - app.cameraX
    screen_y = app.playerY - app.cameraY
    display_w = app.sheet.frame_width * app.scale
    display_h = app.sheet.frame_height * app.scale
    drawCircle(screen_x, screen_y + display_h // 2 - 6, 30,
               fill="black", opacity=25)
    drawImage(app.sprite.current_frame_data_url,
              screen_x, screen_y, display_w, display_h)
    if app.error != "":
        drawRect(525, 120, 700, 44, fill=rgb(60, 20, 20),
                 border=rgb(255, 120, 120), borderWidth=1)
        drawLabel(app.error, 525, 120, fill="white", size=12)
    if app.showSheet:
        _draw_sheet_preview(app)
    if app.showHelp:
        _draw_help(app)
    _draw_hud(app)


def main():
    runApp(APP_WIDTH, APP_HEIGHT)


main()
