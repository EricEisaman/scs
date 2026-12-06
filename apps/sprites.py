"""SCS app: sprites. Auto load, in canvas lab, no DOM panel.

The example sheet loads automatically on start. No button press is
needed. The sheet is apps/assets/spritesheet-example.png, a 4 by 4
Piskel sheet. Row 0 down, row 1 up, row 2 left, row 3 right.

Lab, like Fourier Ear Lab: one button in the top bar opens an overlay
inside the app bounds. The overlay is drawn with the 2D CMU Graphics
API only: drawRect, drawLabel, drawImage. No DOM panel is used. The
only DOM node is a hidden file input that opens the browser file
picker. Every visible control lives inside 1050 by 700.

Control rules:
- Animation never switches on its own. Movement never changes it.
- Pick an animation with keys 1 to 9 when the lab is closed, or by
  clicking a chip or a preview frame in the lab Playback tab.
- Move with WASD or arrow keys, or by clicking the ground. Clicking
  sets a move target. It does not change the animation.
- Space plays or pauses. X steps one frame. H help. P sheet strip.
  R resets the player. O or 0 shadow on/off. Esc closes the lab. 1, 2, 3 switch lab tabs
  when the lab is open.

Lab editing:
- Click a value box to edit it. Type, Backspace to delete, Enter or
  Esc to finish. Click a toggle box to cycle it. Click a tab to
  switch pages. Click Apply to re slice the current source with the
  lab values. Pick PNG picks a file and loads it with the lab values.
  Reload Example resets the lab to the example and loads it.
"""

from scs import *
from browser import window, document, aio
import extensions.spritesheet as spritesheet_ext

WINDOW = window
DOCUMENT = WINDOW.document

APP_WIDTH = 1050
APP_HEIGHT = 700
EXAMPLE_URL = "apps/assets/character-anims.png"
# Single canonical URL. Relative, same-origin, no crossOrigin.
# The app is exec'd text, it has no file base, so this resolves
# against the page URL. Sandbox and ?app= are the same page
# origin, so there is no second URL to try.

EXAMPLE_GRID = {
    "cols": "4", "rows": "4", "frameMode": "auto",
    "frameW": "", "frameH": "", "margin": "0", "spacing": "0",
    "originX": "0", "originY": "0", "transparentMode": "none",
    "transparentHex": "#ffffff", "tolerance": "0", "scale": "0.5",
    "idleAnimation": "",
}

EXAMPLE_ANIMS = [
    {"name": "walk_down", "frames": "0-3", "fps": "8",
     "loop": True, "pingpong": False},
    {"name": "walk_up", "frames": "4-7", "fps": "8",
     "loop": True, "pingpong": False},
    {"name": "walk_left", "frames": "8-11", "fps": "8",
     "loop": True, "pingpong": False},
    {"name": "walk_right", "frames": "12-15", "fps": "8",
     "loop": True, "pingpong": False},
]

WORLD_WIDTH = 2100
WORLD_HEIGHT = 1400
TILE = 70
PLAYER_SPEED = 4
DEFAULT_SCALE = 4

LAB_X = 40
LAB_Y = 56
LAB_W = 970
LAB_H = 600
LAB_TITLE_H = 40
LAB_TABS_H = 36
LAB_CONTENT_Y = LAB_Y + LAB_TITLE_H + LAB_TABS_H
LAB_BOTTOM_Y = LAB_Y + LAB_H - 80
LAB_BUTTON_X = 850
LAB_BUTTON_Y = 8
LAB_BUTTON_W = 190
LAB_BUTTON_H = 40

GRID_ORDER = [
    ("cols", "Cols", "Columns in the sheet."),
    ("rows", "Rows", "Rows in the sheet."),
    ("frameMode", "Frame size mode", "Click to cycle Auto or Explicit."),
    ("scale", "Scale", "Display only. 0.1 to 12."),
    ("frameW", "Frame W", "Explicit only."),
    ("frameH", "Frame H", "Explicit only."),
    ("margin", "Margin", "Outer margin, all sides."),
    ("spacing", "Spacing", "Gap between frames."),
    ("originX", "Origin X", "Grid start, left. Usually 0."),
    ("originY", "Origin Y", "Grid start, top. Usually 0."),
    ("transparentMode", "Transparent", "Click to cycle."),
    ("transparentHex", "Custom hex", "Custom only, like #ffffff."),
    ("tolerance", "Tolerance", "0 is exact match."),
    ("idleAnimation", "Idle anim", "Empty = first frame of current. Or name like idle, idle_down."),
]

TRANSPARENT_MODES = ["none", "white", "black", "custom"]


def _clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def _point_in(x, y, rect):
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh


def _split_lines(text, width):
    words = text.split(" ")
    lines = []
    current = ""
    for word in words:
        if current == "":
            current = word
        elif len(current) + 1 + len(word) <= width:
            current = current + " " + word
        else:
            lines.append(current)
            current = word
    if current != "":
        lines.append(current)
    return lines


def _draw_box(x, y, w, h, fill, border=None, border_width=1):
    drawRect(x, y, w, h, fill=fill, border=border,
             borderWidth=border_width, align="topLeft")


def _draw_label_left(text, x, y, size=13, color="white", bold=False):
    drawLabel(text, x, y, fill=color, size=size, bold=bold, align="left")


def _draw_label_center(text, x, y, size=13, color="white", bold=False):
    drawLabel(text, x, y, fill=color, size=size, bold=bold)


def _draw_button(x, y, w, h, text, active=False, fill=None):
    if fill is None:
        fill = rgb(43, 111, 255) if active else rgb(58, 65, 80)
    _draw_box(x, y, w, h, fill, border=rgb(255, 255, 255), border_width=1)
    _draw_label_center(text, x + w // 2, y + h // 2, size=13, bold=True)


def _copy_example_lab(app):
    app.labFields = dict(EXAMPLE_GRID)
    app.labAnims = []
    for spec in EXAMPLE_ANIMS:
        app.labAnims.append({
            "name": spec["name"], "frames": spec["frames"],
            "fps": spec["fps"], "loop": spec["loop"],
            "pingpong": spec["pingpong"],
        })


def _lab_close_rect():
    return (LAB_X + LAB_W - 48, LAB_Y + 6, 36, 28)


def _lab_tab_rects():
    return {
        "grid": (LAB_X + 20, LAB_Y + LAB_TITLE_H + 4, 130, 28),
        "anims": (LAB_X + 160, LAB_Y + LAB_TITLE_H + 4, 130, 28),
        "playback": (LAB_X + 300, LAB_Y + LAB_TITLE_H + 4, 130, 28),
    }


def _lab_grid_rects():
    rects = {}
    for idx, item in enumerate(GRID_ORDER):
        name = item[0]
        col = idx % 2
        row = idx // 2
        x = LAB_X + 20 + col * 480
        y = LAB_CONTENT_Y + row * 60
        rects[name] = (x, y + 20, 440, 30)
    return rects


def _lab_anim_rects(app):
    rects = {}
    for i in range(len(app.labAnims)):
        y = LAB_CONTENT_Y + 40 + i * 58
        rects[(i, "name")] = (LAB_X + 20, y, 130, 30)
        rects[(i, "frames")] = (LAB_X + 160, y, 240, 30)
        rects[(i, "fps")] = (LAB_X + 410, y, 80, 30)
        rects[(i, "loop")] = (LAB_X + 500, y, 80, 30)
        rects[(i, "pingpong")] = (LAB_X + 590, y, 110, 30)
        rects[(i, "remove")] = (LAB_X + 710, y, 90, 30)
    rects["add"] = (LAB_X + 20, LAB_CONTENT_Y + 40 + len(app.labAnims) * 58, 150, 32)
    return rects


def _lab_playback_rects(app):
    rects = {}
    chips = []
    if app.sheet is not None:
        names = list(app.sheet.animation_names)
        for idx, name in enumerate(names):
            x = LAB_X + 20 + idx * 135
            y = LAB_CONTENT_Y + 10
            chips.append((name, (x, y, 125, 32)))
    rects["chips"] = chips
    rects["play"] = (LAB_X + 20, LAB_CONTENT_Y + 54, 130, 32)
    rects["step"] = (LAB_X + 160, LAB_CONTENT_Y + 54, 130, 32)
    rects["reset"] = (LAB_X + 300, LAB_CONTENT_Y + 54, 140, 32)
    thumbs = []
    if app.sheet is not None and app.sprite is not None:
        animation = app.sheet.get_animation(app.selectedAnimation)
        for pos, frame_index in enumerate(animation.frames):
            x = LAB_X + 20 + pos * 56
            y = LAB_CONTENT_Y + 140
            thumbs.append((pos, frame_index, (x, y, 46, 46)))
    rects["thumbs"] = thumbs
    return rects


def _lab_bottom_rects():
    y = LAB_BOTTOM_Y + 8
    return {
        "apply": (LAB_X + 20, y, 120, 34),
        "example": (LAB_X + 150, y, 150, 34),
        "pick": (LAB_X + 310, y, 120, 34),
        "clear": (LAB_X + 440, y, 100, 34),
    }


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
        if '-' in part:
            try:
                a, b = part.split('-', 1)
                lo, hi = int(a.strip()), int(b.strip())
            except ValueError:
                errors.append('Animation %s frames must be integers like 0, 1, 2, 3 or ranges like 6-11.' % (name,))
                return []
            step = 1 if hi >= lo else -1
            for v in range(lo, hi + step, step):
                frames.append(v)
            continue
        try:
            frames.append(int(part))
        except ValueError:
            errors.append("Animation %s frames must be integers like 0, 1, 2, 3." % (name,))
            return []
    if len(frames) == 0:
        errors.append("Animation %s needs at least one frame." % (name,))
    return frames


def _read_lab(app):
    fields = app.labFields
    errors = []
    cols = _parse_int_field(fields["cols"], "Cols", errors, 1)
    rows = _parse_int_field(fields["rows"], "Rows", errors, 1)
    margin = _parse_int_field(fields["margin"], "Margin", errors, 0)
    spacing = _parse_int_field(fields["spacing"], "Spacing", errors, 0)
    origin_x = _parse_int_field(fields["originX"], "Origin X", errors, -10000)
    origin_y = _parse_int_field(fields["originY"], "Origin Y", errors, -10000)
    tolerance = _parse_int_field(fields["tolerance"], "Tolerance", errors, 0)
    scale_text = (fields["scale"] or "").strip()
    scale = None
    if scale_text == "":
        errors.append("Scale is required.")
    else:
        try:
            scale = float(scale_text)
        except ValueError:
            errors.append("Scale must be a number.")
            scale = None
        if scale is not None and (scale < 0.1 or scale > 12):
            errors.append("Scale must be 0.1 to 12.")
    frame_mode = fields["frameMode"]
    frame_w = None
    frame_h = None
    if frame_mode == "explicit":
        frame_w = _parse_int_field(fields["frameW"], "Frame W", errors, 1)
        frame_h = _parse_int_field(fields["frameH"], "Frame H", errors, 1)
    elif frame_mode != "auto":
        errors.append("Frame size mode must be Auto or Explicit.")
    transparent_mode = fields["transparentMode"]
    transparent_color = None
    if transparent_mode == "none":
        transparent_color = None
    elif transparent_mode == "white":
        transparent_color = (255, 255, 255)
    elif transparent_mode == "black":
        transparent_color = (0, 0, 0)
    elif transparent_mode == "custom":
        hex_text = (fields["transparentHex"] or "").strip()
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
    for row in app.labAnims:
        name = (row["name"] or "").strip()
        if name == "":
            errors.append("Every animation needs a name.")
            continue
        if name in seen:
            errors.append("Animation name %r is used twice." % (name,))
            continue
        seen.add(name)
        frames = _parse_frame_list(row["frames"], name, errors)
        if cols is not None and rows is not None:
            max_index = cols * rows - 1
            for f in frames:
                if f < 0 or f > max_index:
                    errors.append('Animation %s frame %d is outside 0 to %d.' % (name, f, max_index))
                    break
        fps = _parse_int_field(row["fps"], "FPS for " + name, errors, 1)
        if fps is None:
            continue
        animations[name] = {
            "frames": frames, "fps": fps,
            "loop": bool(row["loop"]), "pingpong": bool(row["pingpong"]),
        }
    if len(animations) == 0:
        errors.append("Add at least one animation.")
    return {
        "cols": cols, "rows": rows, "margin": margin, "spacing": spacing,
        "origin_x": origin_x, "origin_y": origin_y, "tolerance": tolerance,
        "scale": scale, "frame_mode": frame_mode, "frame_w": frame_w,
        "frame_h": frame_h, "transparent_color": transparent_color,
        "transparent_mode": "none" if transparent_mode == "none" else "color",
        "animations": animations,
    }, errors


def _resolve_frame_size(app, values, sheet_w, sheet_h, errors):
    if values["frame_mode"] == "explicit":
        if values["frame_w"] is None or values["frame_h"] is None:
            return None, None
        return values["frame_w"], values["frame_h"]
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
    # Auto allows non-exact division. Use floor so the grid fits
    # inside the sheet, trailing padding is allowed by the extension.
    frame_w = usable_w // cols
    frame_h = usable_h // rows
    app.labFields["frameW"] = str(frame_w)
    app.labFields["frameH"] = str(frame_h)
    return frame_w, frame_h


async def _measure_src(src):
    # Single loader: delegate to the extension so measure and load
    # can never diverge again. The old app copy used Promise.new
    # and crossOrigin anonymous and failed before from_url ran.
    return await spritesheet_ext.measure_url(src)


async def _measure_file(file):
    return await spritesheet_ext.measure_blob(file)


def _clear_sheet(app, message):
    app.sheet = None
    app.sprite = None
    app.selectedAnimation = ""
    app.moveTarget = None
    app.loading = False
    app.labStatus = message
    app.lastPreviewFrame = -1


def _install_sheet(app, sheet, scale, label):
    app.sheet = sheet
    app.scale = scale
    names = list(sheet.animation_names)
    first = names[0]
    app.selectedAnimation = first
    app.sprite = spritesheet_ext.Sprite(sheet, first, app.stepsPerSecond)
    try:
        app.sprite.pause()
        app.sprite.jump_to_position(0)
    except Exception:
        pass
    app.loading = False
    app.labStatus = label
    app.labErrors = []
    app.lastPreviewFrame = app.sprite.current_frame_index


async def _load_example(app, reset_lab=True):
    app.labErrors = []
    example_url = EXAMPLE_URL
    app.labStatus = "Loading example sheet from " + example_url
    app.loading = True
    if reset_lab:
        _copy_example_lab(app)
    values, errors = _read_lab(app)
    if len(errors) > 0:
        app.labErrors = errors
        _clear_sheet(app, "Example lab has errors.")
        return
    try:
        sheet_w, sheet_h = await _measure_src(example_url)
    except Exception as exc:
        app.labErrors = [str(exc) + " Tried: " + example_url]
        _clear_sheet(app, "Example failed to measure.")
        return
    frame_w, frame_h = _resolve_frame_size(app, values, sheet_w, sheet_h, errors)
    if len(errors) > 0:
        app.labErrors = errors
        _clear_sheet(app, "Example grid does not fit.")
        return
    try:
        sheet = await spritesheet_ext.Spritesheet.from_url(
            example_url,
            cols=values["cols"], rows=values["rows"],
            frame_width=frame_w, frame_height=frame_h,
            margin=values["margin"], spacing=values["spacing"],
            origin_x=values["origin_x"], origin_y=values["origin_y"],
            animations=values["animations"],
            transparent_color=values["transparent_color"],
            transparent_tolerance=values["tolerance"],
            transparent_mode=values["transparent_mode"],
            frame_mode=values["frame_mode"],
            name="spritesheet-example",
            source_url=example_url,
            source_kind="example",
            source_file_name="spritesheet-example.png",
        )
    except Exception as exc:
        app.labErrors = [str(exc) + " Tried: " + example_url]
        _clear_sheet(app, "Example failed to load.")
        return
    try:
        _install_sheet(app, sheet, values["scale"],
                        "Example loaded. %sx%s from %s" % (sheet_w, sheet_h, example_url))
    except Exception as exc:
        app.labErrors = [str(exc)]
        _clear_sheet(app, "Example failed to install.")
        return


async def _apply_lab(app):
    app.labErrors = []
    values, errors = _read_lab(app)
    if len(errors) > 0:
        app.labErrors = errors
        app.labStatus = "Fix the lab errors."
        return
    app.labStatus = "Measuring sheet."
    app.loading = True
    try:
        if app.sourceKind == "file" and app.sourceFile is not None:
            sheet_w, sheet_h = await _measure_file(app.sourceFile)
        else:
            sheet_w, sheet_h = await _measure_src(EXAMPLE_URL)
    except Exception as exc:
        app.labErrors = [str(exc)]
        _clear_sheet(app, "Could not measure the current source.")
        return
    frame_w, frame_h = _resolve_frame_size(app, values, sheet_w, sheet_h, errors)
    if len(errors) > 0:
        app.labErrors = errors
        _clear_sheet(app, "Grid does not fit the current source.")
        return
    app.labStatus = "Loading sheet."
    try:
        if app.sourceKind == "file" and app.sourceFile is not None:
            sheet = await spritesheet_ext.Spritesheet.from_file(
                app.sourceFile,
                cols=values["cols"], rows=values["rows"],
                frame_width=frame_w, frame_height=frame_h,
                margin=values["margin"], spacing=values["spacing"],
                origin_x=values["origin_x"], origin_y=values["origin_y"],
                animations=values["animations"],
                transparent_color=values["transparent_color"],
                transparent_tolerance=values["tolerance"],
                transparent_mode=values["transparent_mode"],
                frame_mode=values["frame_mode"],
                name="lab-sheet",
                source_kind="file",
            )
        else:
            sheet = await spritesheet_ext.Spritesheet.from_url(
                EXAMPLE_URL,
                cols=values["cols"], rows=values["rows"],
                frame_width=frame_w, frame_height=frame_h,
                margin=values["margin"], spacing=values["spacing"],
                origin_x=values["origin_x"], origin_y=values["origin_y"],
                animations=values["animations"],
                transparent_color=values["transparent_color"],
                transparent_tolerance=values["tolerance"],
                transparent_mode=values["transparent_mode"],
                frame_mode=values["frame_mode"],
                name="lab-sheet",
                source_url=EXAMPLE_URL,
                source_kind="lab",
                source_file_name="spritesheet-example.png",
            )
    except Exception as exc:
        app.labErrors = [str(exc)]
        _clear_sheet(app, "Sheet failed to load.")
        return
    try:
        _install_sheet(app, sheet, values["scale"], "Sheet loaded.")
    except Exception as exc:
        app.labErrors = [str(exc)]
        _clear_sheet(app, "Sheet failed to install.")
        return


def _select_animation(app, name, position):
    if app.sheet is None or app.sprite is None:
        app.labStatus = "No sheet loaded."
        return
    if name not in app.sheet.animation_names:
        app.labStatus = "Unknown animation: " + name
        return
    was_playing = app.sprite.playing
    app.sprite.play(name)
    app.selectedAnimation = name
    try:
        app.sprite.jump_to_position(position)
    except Exception as exc:
        app.labErrors = [str(exc)]
        return
    if was_playing:
        app.sprite.resume()
    else:
        app.sprite.pause()
    app.labStatus = "Selected animation: " + name
    app.lastPreviewFrame = app.sprite.current_frame_index


def _draw_lab_grid(app):
    rects = _lab_grid_rects()
    for name, label, hint in GRID_ORDER:
        rect = rects[name]
        x, y, w, h = rect
        _draw_label_left(label, x, y - 6, size=12, color=rgb(198, 205, 216), bold=True)
        focused = app.focusedField == ("grid", name)
        if name in ("frameMode", "transparentMode"):
            fill = rgb(43, 111, 255) if focused else rgb(13, 17, 23)
            border = rgb(255, 215, 94) if focused else rgb(58, 65, 80)
            _draw_box(x, y, w, h, fill, border=border, border_width=2 if focused else 1)
            value = app.labFields[name]
            _draw_label_left(value, x + 8, y + h // 2, size=13)
            _draw_label_left("click to cycle", x + w - 110, y + h // 2, size=11, color=rgb(138, 147, 163))
        else:
            if name in ("frameW", "frameH") and app.labFields["frameMode"] == "auto":
                fill = rgb(30, 34, 42)
            else:
                fill = rgb(13, 17, 23)
            border = rgb(255, 215, 94) if focused else rgb(58, 65, 80)
            _draw_box(x, y, w, h, fill, border=border, border_width=2 if focused else 1)
            value = app.labFields[name]
            shown = value
            if focused:
                shown = value + "|"
            if shown == "":
                shown = "click to edit"
            _draw_label_left(shown, x + 8, y + h // 2, size=13,
                             color=rgb(138, 147, 163) if shown == "click to edit" else "white")
        _draw_label_left(hint, x, y + h + 10, size=10, color=rgb(138, 147, 163))


def _draw_lab_anims(app):
    rects = _lab_anim_rects(app)
    headers = [
        (LAB_X + 20, "Name"), (LAB_X + 160, "Frames"),
        (LAB_X + 410, "FPS"), (LAB_X + 500, "Loop"),
        (LAB_X + 590, "Pingpong"), (LAB_X + 710, "Remove"),
    ]
    for x, text in headers:
        _draw_label_left(text, x, LAB_CONTENT_Y + 22, size=12, color=rgb(198, 205, 216), bold=True)
    for i, row in enumerate(app.labAnims):
        for key in ("name", "frames", "fps"):
            x, y, w, h = rects[(i, key)]
            focused = app.focusedField == ("anim", i, key)
            border = rgb(255, 215, 94) if focused else rgb(58, 65, 80)
            _draw_box(x, y, w, h, rgb(13, 17, 23), border=border,
                       border_width=2 if focused else 1)
            value = row[key]
            shown = value + "|" if focused else value
            if shown == "":
                shown = "edit"
            _draw_label_left(shown, x + 8, y + h // 2, size=13)
        for key in ("loop", "pingpong"):
            x, y, w, h = rects[(i, key)]
            active = bool(row[key])
            fill = rgb(31, 106, 58) if active else rgb(58, 65, 80)
            _draw_box(x, y, w, h, fill, border=rgb(255, 255, 255), border_width=1)
            _draw_label_center("ON" if active else "OFF", x + w // 2, y + h // 2, size=12, bold=True)
        x, y, w, h = rects[(i, "remove")]
        _draw_button(x, y, w, h, "Remove", fill=rgb(90, 35, 35))
    x, y, w, h = rects["add"]
    _draw_button(x, y, w, h, "Add animation")
    _draw_label_left(
        "Frames are global indices. Row 0 of a 4 column sheet is 0, 1, 2, 3. Row 1 is 4, 5, 6, 7.",
        LAB_X + 20, y + h + 18, size=11, color=rgb(138, 147, 163))


def _draw_lab_playback(app):
    rects = _lab_playback_rects(app)
    _draw_label_left("Pick an animation:", LAB_X + 20, LAB_CONTENT_Y + 4, size=12,
                     color=rgb(198, 205, 216), bold=True)
    for name, rect in rects["chips"]:
        x, y, w, h = rect
        active = name == app.selectedAnimation
        _draw_button(x, y, w, h, name, active=active)
    _draw_label_left("1-4 when lab closed", LAB_X + 20, LAB_CONTENT_Y + 44, size=10,
                     color=rgb(138, 147, 163))
    play_text = "Pause" if app.sprite is not None and app.sprite.playing else "Play"
    x, y, w, h = rects["play"]
    _draw_button(x, y, w, h, play_text)
    x, y, w, h = rects["step"]
    _draw_button(x, y, w, h, "Step 1 frame")
    x, y, w, h = rects["reset"]
    _draw_button(x, y, w, h, "Back to frame 0")
    _draw_label_left("Preview, selected animation only. Click a frame to jump to it.",
                     LAB_X + 20, LAB_CONTENT_Y + 108, size=12,
                     color=rgb(198, 205, 216), bold=True)
    if app.sheet is None or app.sprite is None:
        _draw_label_left("No sheet loaded.", LAB_X + 20, LAB_CONTENT_Y + 160, size=13)
        return
    for pos, frame_index, rect in rects["thumbs"]:
        x, y, w, h = rect
        _draw_box(x, y, w, h, rgb(255, 255, 255), border=rgb(58, 65, 80), border_width=1)
        aspect = app.sheet.frame_width / app.sheet.frame_height
        tw = 44 if aspect >= 1 else int(44 * aspect)
        th = 44 if aspect <= 1 else int(44 / aspect)
        spritesheet_ext.draw_frame(app.sheet, frame_index, x + w // 2, y + h // 2, tw, th)
        if pos == app.sprite.current_position:
            _draw_box(x - 2, y - 2, w + 4, h + 4, fill=None,
                      border=rgb(255, 215, 94), border_width=3)
        _draw_label_center(str(frame_index), x + w // 2, y + h + 12, size=11)


def _draw_lab_overlay(app):
    _draw_box(LAB_X, LAB_Y, LAB_W, LAB_H, rgb(15, 19, 26),
              border=rgb(255, 255, 255), border_width=2)
    _draw_box(LAB_X, LAB_Y, LAB_W, LAB_TITLE_H, rgb(22, 27, 36),
              border=None, border_width=1)
    _draw_label_left("SPRITESHEETS LAB", LAB_X + 16, LAB_Y + LAB_TITLE_H // 2,
                     size=16, bold=True)
    _draw_label_left("Example loads automatically. Edit, then Apply.",
                     LAB_X + 240, LAB_Y + LAB_TITLE_H // 2, size=12,
                     color=rgb(174, 184, 198))
    cx, cy, cw, ch = _lab_close_rect()
    _draw_button(cx, cy, cw, ch, "X", fill=rgb(90, 35, 35))
    tabs = _lab_tab_rects()
    for key, label in [("grid", "Grid"), ("anims", "Animations"), ("playback", "Playback")]:
        x, y, w, h = tabs[key]
        active = app.labPage == key
        _draw_button(x, y, w, h, label, active=active)
    if app.labPage == "grid":
        _draw_lab_grid(app)
    elif app.labPage == "anims":
        _draw_lab_anims(app)
    else:
        _draw_lab_playback(app)
    bottom = _lab_bottom_rects()
    for key, label in [("apply", "Apply"), ("example", "Reload Example"),
                       ("pick", "Pick PNG"), ("clear", "Clear")]:
        x, y, w, h = bottom[key]
        _draw_button(x, y, w, h, label, active=(key == "apply"))
    _draw_label_left(app.labStatus, LAB_X + 20, LAB_BOTTOM_Y + 54, size=12,
                     color=rgb(174, 184, 198))
    if len(app.labErrors) > 0:
        for line in _split_lines(app.labErrors[0], 100)[:1]:
            _draw_label_left(line, LAB_X + 20, LAB_BOTTOM_Y + 70, size=11,
                             color=rgb(255, 180, 180))


def _draw_ground(app):
    start_tx = int(app.cameraX // TILE)
    start_ty = int(app.cameraY // TILE)
    end_tx = int((app.cameraX + APP_WIDTH) // TILE) + 1
    end_ty = int((app.cameraY + APP_HEIGHT) // TILE) + 1
    for ty in range(start_ty, end_ty + 1):
        for tx in range(start_tx, end_tx + 1):
            world_x = tx * TILE
            world_y = ty * TILE
            screen_x = world_x - app.cameraX
            screen_y = world_y - app.cameraY
            if (tx + ty) % 2 == 0:
                fill = rgb(74, 124, 62)
            else:
                fill = rgb(66, 112, 56)
            drawRect(screen_x, screen_y, TILE, TILE, fill=fill, align="topLeft")
            h = (tx * 73856093 ^ ty * 19349663) % 100
            if h < 8:
                drawCircle(screen_x + TILE // 2, screen_y + TILE // 2, 5, fill=rgb(255, 220, 90))
            elif h < 14:
                drawRect(screen_x + TILE // 2 - 6, screen_y + TILE // 2 - 4, 12, 8, fill=rgb(120, 120, 130), align="topLeft")
    drawRect(0 - app.cameraX, 0 - app.cameraY, WORLD_WIDTH, WORLD_HEIGHT,
             fill=None, border=rgb(255, 255, 255), borderWidth=3, align="topLeft")
    if app.moveTarget is not None:
        target_x, target_y = app.moveTarget
        screen_tx = target_x - app.cameraX
        screen_ty = target_y - app.cameraY
        drawCircle(screen_tx, screen_ty, 10, fill=None,
                   border=rgb(255, 215, 94), borderWidth=3)
        drawCircle(screen_tx, screen_ty, 3, fill=rgb(255, 215, 94))


def _draw_hud(app):
    _draw_box(0, 0, APP_WIDTH, 56, rgb(10, 12, 16))
    _draw_label_left("SPRITES", 16, 28, size=20, bold=True)
    if app.loading:
        _draw_label_left("Loading sheet.", 180, 28, size=14)
    elif app.sheet is None:
        _draw_label_left("No sheet. Opening lab.", 180, 28, size=14, color=rgb(255, 180, 180))
    elif app.sprite is not None:
        state = "playing" if app.sprite.playing else "paused"
        info = "%s  frame %d  %s  at %d, %d" % (
            app.selectedAnimation, app.sprite.current_frame_index, state,
            int(app.playerX), int(app.playerY),
        )
        _draw_label_left(info, 180, 28, size=14)
    _draw_button(LAB_BUTTON_X, LAB_BUTTON_Y, LAB_BUTTON_W, LAB_BUTTON_H,
                 "CLOSE LAB" if app.showLab else "SPRITESHEETS LAB",
                 active=app.showLab)
    _draw_box(0, 644, APP_WIDTH, 56, rgb(10, 12, 16))
    _draw_label_left(
        "1-9 pick animation. WASD or arrows move. Click ground to walk there. "
        "Space play or pause. X step. O or 0 shadow on/off.",
        16, 672, size=13)


def _draw_help(app):
    _draw_box(525, 350, 640, 320, rgb(20, 24, 32),
              border=rgb(255, 255, 255), border_width=2)
    drawLabel("How this works", 525, 225, fill="white", size=20, bold=True)
    lines = [
        "Animation never switches on its own.",
        "Pick it with 1 to 9, or in the Lab Playback tab.",
        "Move with WASD, arrows, or by clicking the ground.",
        "Movement never changes the animation.",
        "Space plays or pauses. X steps one frame.",
        "O or 0 turns the shadow on or off.",
        "Press SPRITESHEETS LAB to edit the sheet.",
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
    _draw_box(525 - 430, 505, 860, 110, rgb(20, 24, 32),
              border=rgb(255, 255, 255), border_width=1)
    drawLabel("Sheet frames", 525, 518, fill="white", size=13, bold=True)
    x = 525 - (shown - 1) * 26
    for index in range(shown):
        _draw_box(x - 23, 542, 46, 46, rgb(255, 255, 255))
        aspect = app.sheet.frame_width / app.sheet.frame_height
        pw = 44 if aspect >= 1 else int(44 * aspect)
        ph = 44 if aspect <= 1 else int(44 / aspect)
        spritesheet_ext.draw_frame(app.sheet, index, x, 565, pw, ph)
        if app.sprite is not None and index == app.sprite.current_frame_index:
            _draw_box(x - 25, 540, 50, 50, fill=None,
                      border=rgb(255, 220, 90), border_width=3)
        x += 52


def _handle_lab_click(app, x, y):
    if _point_in(x, y, _lab_close_rect()):
        app.showLab = False
        app.focusedField = None
        return
    tabs = _lab_tab_rects()
    for key, rect in tabs.items():
        if _point_in(x, y, rect):
            app.labPage = key
            app.focusedField = None
            return
    bottom = _lab_bottom_rects()
    if _point_in(x, y, bottom["apply"]):
        app.focusedField = None
        aio.run(_apply_lab(app))
        return
    if _point_in(x, y, bottom["example"]):
        app.focusedField = None
        app.sourceKind = "example"
        app.sourceFile = None
        aio.run(_load_example(app, reset_lab=True))
        return
    if _point_in(x, y, bottom["pick"]):
        app.focusedField = None
        if app.hiddenFileInput is not None:
            app.hiddenFileInput.click()
        return
    if _point_in(x, y, bottom["clear"]):
        app.focusedField = None
        _clear_sheet(app, "Cleared. Press Reload Example or Pick PNG.")
        return
    if app.labPage == "grid":
        rects = _lab_grid_rects()
        for name, rect in rects.items():
            if _point_in(x, y, rect):
                if name == "frameMode":
                    current = app.labFields["frameMode"]
                    app.labFields["frameMode"] = "explicit" if current == "auto" else "auto"
                    app.focusedField = None
                elif name == "transparentMode":
                    current = app.labFields["transparentMode"]
                    idx = TRANSPARENT_MODES.index(current)
                    app.labFields["transparentMode"] = TRANSPARENT_MODES[(idx + 1) % len(TRANSPARENT_MODES)]
                    app.focusedField = None
                else:
                    if name in ("frameW", "frameH") and app.labFields["frameMode"] == "auto":
                        app.labStatus = "Frame W and H are computed in Auto mode. Switch to Explicit to edit."
                        app.focusedField = None
                    else:
                        app.focusedField = ("grid", name)
                return
    elif app.labPage == "anims":
        rects = _lab_anim_rects(app)
        for i, row in enumerate(app.labAnims):
            for key in ("name", "frames", "fps"):
                if _point_in(x, y, rects[(i, key)]):
                    app.focusedField = ("anim", i, key)
                    return
            for key in ("loop", "pingpong"):
                if _point_in(x, y, rects[(i, key)]):
                    row[key] = not bool(row[key])
                    app.focusedField = None
                    return
            if _point_in(x, y, rects[(i, "remove")]):
                app.labAnims.pop(i)
                app.focusedField = None
                return
        if _point_in(x, y, rects["add"]):
            number = len(app.labAnims) + 1
            app.labAnims.append({
                "name": "anim%d" % (number,), "frames": "0",
                "fps": "8", "loop": True, "pingpong": False,
            })
            app.focusedField = None
            return
    else:
        rects = _lab_playback_rects(app)
        for name, rect in rects["chips"]:
            if _point_in(x, y, rect):
                _select_animation(app, name, 0)
                return
        if _point_in(x, y, rects["play"]):
            if app.sprite is not None:
                if app.sprite.playing:
                    app.sprite.pause()
                else:
                    app.sprite.resume()
            return
        if _point_in(x, y, rects["step"]):
            if app.sprite is not None:
                app._wasMoving = False
                app.sprite.pause()
                animation = app.sprite.current_animation
                next_pos = (app.sprite.current_position + 1) % animation.frame_count
                app.sprite.jump_to_position(next_pos)
                app.lastPreviewFrame = app.sprite.current_frame_index
            return
        if _point_in(x, y, rects["reset"]):
            if app.sprite is not None:
                app._wasMoving = False
                app.sprite.jump_to_position(0)
                app.sprite.pause()
                app.lastPreviewFrame = app.sprite.current_frame_index
            return
        for pos, frame_index, rect in rects["thumbs"]:
            if _point_in(x, y, rect):
                _select_animation(app, app.selectedAnimation, pos)
                if app.sprite is not None:
                    app.sprite.pause()
                    # _select_animation preserved playing, force pause on clicked frame
                    try:
                        app.sprite.jump_to_position(pos)
                    except Exception:
                        pass
                    app.lastPreviewFrame = app.sprite.current_frame_index
                return
    app.focusedField = None


def _handle_lab_key(app, key):
    if app.focusedField is not None:
        if key == "escape" or key == "enter":
            app.focusedField = None
            return
        if key == "backspace":
            if app.focusedField[0] == "grid":
                name = app.focusedField[1]
                app.labFields[name] = app.labFields[name][:-1]
            else:
                _, i, field = app.focusedField
                app.labAnims[i][field] = app.labAnims[i][field][:-1]
            return
        if key == "space":
            char = " "
        elif len(key) == 1:
            char = key
        else:
            return
        if char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789, #-._":
            return
        if app.focusedField[0] == "grid":
            name = app.focusedField[1]
            app.labFields[name] = app.labFields[name] + char
        else:
            _, i, field = app.focusedField
            app.labAnims[i][field] = app.labAnims[i][field] + char
        return
    if key == "escape":
        app.showLab = False
        return
    if key == "1":
        app.labPage = "grid"
    elif key == "2":
        app.labPage = "anims"
    elif key == "3":
        app.labPage = "playback"
    elif key == "space":
        if app.sprite is not None:
            if app.sprite.playing:
                app.sprite.pause()
            else:
                app.sprite.resume()
    elif key == "x":
        if app.sprite is not None:
            app.sprite.pause()
            animation = app.sprite.current_animation
            next_pos = (app.sprite.current_position + 1) % animation.frame_count
            app.sprite.jump_to_position(next_pos)
            app.lastPreviewFrame = app.sprite.current_frame_index


def set_shadow(app, show):
    app.showShadow = bool(show)


def _draw_shadow(app, feet_x, feet_y, sprite_w):
    if not getattr(app, "showShadow", True):
        return
    drawOval(feet_x, feet_y + 4, sprite_w * 0.7, sprite_w * 0.25, fill="black", opacity=25)


def onAppStart(app):
    def _debug(msg):
        try:
            window.console.log(msg)
            return
        except Exception:
            pass
        try:
            print(msg)
        except Exception:
            pass
    _debug("[sprites] onAppStart enter " + EXAMPLE_URL)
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
    app.labStatus = "Loading example sheet."
    app.labErrors = []
    app.sourceKind = "example"
    app.sourceFile = None
    app.showLab = False
    app.labPage = "grid"
    app.focusedField = None
    app.showHelp = False
    app.showSheet = False
    app.showShadow = True
    app.lastPreviewFrame = -1
    _copy_example_lab(app)
    file_input = DOCUMENT.createElement("input")
    file_input.type = "file"
    file_input.accept = ".png,image/png"
    file_input.style.display = "none"
    DOCUMENT.body.appendChild(file_input)
    app.hiddenFileInput = file_input

    def _on_file_change(event):
        files = file_input.files
        if files is not None and files.length > 0:
            picked = files[0]
            app.sourceKind = "file"
            app.sourceFile = picked
            app.labStatus = "Picked: " + picked.name + ". Loading."
            aio.run(_apply_lab(app))
        else:
            app.labStatus = "No file picked."

    file_input.bind("change", _on_file_change)
    try:
        aio.run(_load_example(app, reset_lab=False))
    except Exception as exc:
        app.labErrors = ["onAppStart aio.run failed: " + str(exc)]
        app.labStatus = "onAppStart aio.run failed"
        _debug("[sprites] onAppStart aio.run failed: " + str(exc))
    _debug("[sprites] onAppStart done sheet=" + str(app.sheet is not None) + " loading=" + str(app.loading) + " errors=" + str(app.labErrors))


def onKeyHold(app, keys):
    if app.showLab:
        app.heldKeys = set()
        return
    app.heldKeys = set(keys)


def onKeyRelease(app, key):
    if app.showLab:
        return
    try:
        # SCS may pass "W" or "w", arrows are "up"/"down"/"left"/"right"
        k = str(key).lower() if isinstance(key, str) else key
        app.heldKeys.discard(key)
        app.heldKeys.discard(k)
        # Also discard the long form if SCS uses it for arrows
        if k in ("w", "a", "s", "d"):
            pass
    except Exception:
        pass

def onKeyPress(app, key):
    if app.showLab:
        _handle_lab_key(app, key)
        return
    if key == "h":
        app.showHelp = not app.showHelp
    elif key == "p":
        app.showSheet = not app.showSheet
    elif key in ("o", "O", "0"):
        set_shadow(app, not getattr(app, "showShadow", True))
        app.labStatus = "Shadow on." if app.showShadow else "Shadow off. Use set_shadow(app, True) to show it."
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
    elif key == "x":
        if app.sprite is not None:
            app.sprite.pause()
            animation = app.sprite.current_animation
            next_pos = (app.sprite.current_position + 1) % animation.frame_count
            app.sprite.jump_to_position(next_pos)
            app.lastPreviewFrame = app.sprite.current_frame_index
    elif key in ("1", "2", "3", "4", "5", "6", "7", "8", "9"):
        if app.sheet is None:
            return
        names = list(app.sheet.animation_names)
        index = int(key) - 1
        if index < len(names):
            _select_animation(app, names[index], 0)



def _set_walk(app, name):
    if app.sheet is None or app.sprite is None:
        return
    if name not in app.sheet.animation_names:
        return
    if app.sprite.animation_name != name:
        app.sprite.play(name)
        app.selectedAnimation = name
        try:
            app.sprite.jump_to_position(0)
        except Exception:
            pass
        app.labStatus = "Selected animation: " + name
    if not app.sprite.playing:
        app.sprite.resume()

def _walk_name_for(dx, dy):
    if dy < 0:
        return "walk_up"
    if dy > 0:
        return "walk_down"
    if dx < 0:
        return "walk_left"
    if dx > 0:
        return "walk_right"
    return None

def _stand(app):
    if app.sprite is None:
        return
    if app.sprite.playing:
        app.sprite.pause()
    try:
        app.sprite.jump_to_position(0)
    except Exception:
        pass
    app.lastPreviewFrame = app.sprite.current_frame_index

def _go_idle(app):
    if app.sprite is None or app.sheet is None:
        return
    idle = ""
    try:
        idle = str(app.labFields.get("idleAnimation", "")).strip()
    except Exception:
        idle = ""
    if idle != "" and idle in app.sheet.animation_names:
        if app.sprite.animation_name != idle:
            app.sprite.play(idle)
            app.selectedAnimation = idle
            try:
                app.sprite.jump_to_position(0)
            except Exception:
                pass
            app.labStatus = "Idle: " + idle
        if not app.sprite.playing:
            app.sprite.resume()
        return
    _stand(app)

def onStep(app):
    if app.showLab:
        return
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
    was_moving = getattr(app, "_wasMoving", False)
    if dx != 0 or dy != 0:
        app.moveTarget = None
        step = PLAYER_SPEED
        if dx != 0 and dy != 0:
            step = 3
        app.playerX = _clamp(app.playerX + dx * step, 0, WORLD_WIDTH)
        app.playerY = _clamp(app.playerY + dy * step, 0, WORLD_HEIGHT)
        name = _walk_name_for(dx, dy)
        if name is not None:
            _set_walk(app, name)
        app._wasMoving = True
    elif app.moveTarget is not None:
        target_x, target_y = app.moveTarget
        diff_x = target_x - app.playerX
        diff_y = target_y - app.playerY
        dist = (diff_x * diff_x + diff_y * diff_y) ** 0.5
        if dist <= PLAYER_SPEED:
            app.playerX = target_x
            app.playerY = target_y
            app.moveTarget = None
            if was_moving:
                _go_idle(app)
                app._wasMoving = False
        else:
            app.playerX += diff_x / dist * PLAYER_SPEED
            app.playerY += diff_y / dist * PLAYER_SPEED
            if abs(diff_y) > abs(diff_x):
                name = _walk_name_for(0, diff_y)
            else:
                name = _walk_name_for(diff_x, 0)
            if name is not None:
                _set_walk(app, name)
            app._wasMoving = True
    else:
        _go_idle(app)
        app._wasMoving = False
    app.cameraX = _clamp(app.playerX - APP_WIDTH // 2, 0, WORLD_WIDTH - APP_WIDTH)
    app.cameraY = _clamp(app.playerY - APP_HEIGHT // 2, -56, WORLD_HEIGHT - 644)
    if app.sprite is not None and app.sprite.playing:
        app.sprite.advance(1)
        if app.sprite.current_frame_index != app.lastPreviewFrame:
            app.lastPreviewFrame = app.sprite.current_frame_index


def onMousePress(app, x, y):
    if LAB_BUTTON_X <= x <= LAB_BUTTON_X + LAB_BUTTON_W and LAB_BUTTON_Y <= y <= LAB_BUTTON_Y + LAB_BUTTON_H:
        app.showLab = not app.showLab
        app.focusedField = None
        return
    if app.showLab:
        if LAB_X <= x <= LAB_X + LAB_W and LAB_Y <= y <= LAB_Y + LAB_H:
            _handle_lab_click(app, x, y)
        return
    if y < 56 or y > 644:
        return
    if app.showSheet and y >= 505 and y <= 620:
        return
    world_x = x + app.cameraX
    world_y = y + app.cameraY
    app.moveTarget = (world_x, world_y)


def redrawAll(app):
    _draw_ground(app)
    if app.loading:
        drawLabel("Loading sheet.", 525, 350, fill="white", size=22, bold=True)
        _draw_hud(app)
        if app.showLab:
            _draw_lab_overlay(app)
        return
    if app.sheet is None or app.sprite is None:
        drawLabel("No sheet loaded.", 525, 300, fill="white", size=20, bold=True)
        drawLabel("Press SPRITESHEETS LAB, then Reload Example or Pick PNG.",
                  525, 335, fill="white", size=14)
        drawLabel(app.labStatus, 525, 365, fill=rgb(174, 184, 198), size=13)
        if len(app.labErrors) > 0:
            y = 390
            for line in _split_lines(app.labErrors[0], 70)[:3]:
                drawLabel(line, 525, y, fill=rgb(255, 180, 180), size=12)
                y += 18
        _draw_hud(app)
        if app.showLab:
            _draw_lab_overlay(app)
        return
    screen_x = app.playerX - app.cameraX
    screen_y = app.playerY - app.cameraY
    display_w = app.sheet.frame_width * app.scale
    display_h = app.sheet.frame_height * app.scale
    _draw_shadow(app, screen_x, screen_y + display_h // 2 - 18, display_w)
    spritesheet_ext.draw_sprite(app.sprite, screen_x, screen_y, display_w, display_h)
    if app.showSheet and not app.showLab:
        _draw_sheet_preview(app)
    if app.showHelp and not app.showLab:
        _draw_help(app)
    _draw_hud(app)
    if app.showLab:
        _draw_lab_overlay(app)


def main():
    runApp(APP_WIDTH, APP_HEIGHT)


main()
