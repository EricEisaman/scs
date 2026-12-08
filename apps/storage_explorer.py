"""Storage Explorer. Table of localStorage keys and values. Add, delete, edit."""

import json
from extensions.canvas_ui import WaInput, WaTextarea, WaButton, WaDialog
from extensions.local_storage import LocalStorageError
from extensions.local_storage import get as ls_get
from extensions.local_storage import set as ls_set
from extensions.local_storage import delete as ls_delete
from extensions.local_storage import clear as ls_clear
from extensions.local_storage import keys as ls_keys
from extensions.local_storage import value_type as ls_value_type

def _debug(msg):
    try:
        from browser import window
        window.console.log(msg)
        return
    except Exception:
        print(msg)

def _truncate(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit] + "..."

def _display_text(value):
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value)
    except Exception:
        return str(value)

def _refresh(app):
    try:
        all_keys = ls_keys()
    except Exception as exc:
        app.labErrors = "Load failed: " + str(exc)
        app.labStatus = ""
        app.items = []
        app.total_keys = 0
        return
    app.total_keys = len(all_keys)
    filt = ""
    if app.filter_input.value:
        filt = app.filter_input.value.strip().lower()
    out = []
    for k in all_keys:
        if filt and filt not in k.lower():
            continue
        try:
            v = ls_get(k)
        except Exception as exc:
            app.labErrors = "Read failed for " + k + ": " + str(exc)
            continue
        out.append((k, v))
    app.items = out
    app.labErrors = ""
    app.labStatus = str(app.total_keys) + " keys, " + str(len(out)) + " shown"
    if len(out) == 0:
        app.page = 0
        return
    max_page = (len(out) - 1) // app.page_size
    if app.page > max_page:
        app.page = max_page

def _parse_value_text(app):
    text = app.value_input.value
    t = app.value_type
    if t == "String":
        return text
    if t == "Number":
        s = text.strip()
        try:
            if "." in s or "e" in s.lower():
                return float(s)
            return int(s)
        except Exception:
            raise ValueError("Number needs digits, got: " + text)
    if t == "Boolean":
        s = text.strip().lower()
        if s in ("true", "1", "yes"):
            return True
        if s in ("false", "0", "no"):
            return False
        raise ValueError("Boolean needs true or false, got: " + text)
    if t == "JSON":
        try:
            return json.loads(text)
        except Exception as exc:
            raise ValueError("JSON parse failed: " + str(exc))
    s = text.strip()
    if s == "":
        return ""
    try:
        return json.loads(s)
    except Exception:
        return text

def _set_type(app, t):
    app.value_type = t
    for name, btn in app.type_buttons.items():
        btn.variant = "brand" if name == t else "neutral"

def _save_current(app):
    key = app.key_input.value.strip()
    if key == "":
        app.labErrors = "Key is required"
        return
    try:
        val = _parse_value_text(app)
    except Exception as exc:
        app.labErrors = str(exc)
        return
    try:
        ls_set(key, val)
    except Exception as exc:
        app.labErrors = "Save failed: " + str(exc)
        return
    app.selected_key = key
    app.editing = True
    app.labErrors = ""
    _refresh(app)
    app.labStatus = "Saved " + key

def _delete_key(app, key):
    try:
        ls_delete(key)
    except Exception as exc:
        app.labErrors = "Delete failed: " + str(exc)
        return
    if app.selected_key == key:
        app.selected_key = ""
        app.editing = False
        app.key_input.value = ""
        app.value_input.value = ""
    _refresh(app)
    app.labStatus = "Deleted " + key

def _clear_all(app):
    try:
        ls_clear()
    except Exception as exc:
        app.labErrors = "Clear failed: " + str(exc)
        return
    app.selected_key = ""
    app.editing = False
    app.key_input.value = ""
    app.value_input.value = ""
    app.page = 0
    _refresh(app)
    app.labStatus = "Cleared all keys"

def _select_key(app, key):
    try:
        v = ls_get(key)
    except Exception as exc:
        app.labErrors = "Read failed: " + str(exc)
        return
    app.selected_key = key
    app.editing = True
    app.key_input.value = key
    if isinstance(v, str):
        app.value_input.value = v
    else:
        try:
            app.value_input.value = json.dumps(v)
        except Exception:
            app.value_input.value = str(v)
    app.labErrors = ""
    app.labStatus = "Editing " + key

def _new_entry(app):
    app.selected_key = ""
    app.editing = False
    app.key_input.value = ""
    app.value_input.value = ""
    app.focus = "key"
    app.key_input.focused = True
    app.value_input.focused = False
    app.filter_input.focused = False
    app.labErrors = ""
    app.labStatus = "New entry"

def _ask_delete(app, key):
    if key == "":
        app.labErrors = "Select a row first, then Delete"
        return
    app.dialog_mode = "delete"
    app.dialog_key = key
    app.dialog.title = "Delete key?"
    app.dialog.message = "Delete " + key + "?"
    app.dialog.show()

def _ask_clear(app):
    app.dialog_mode = "clear"
    app.dialog_key = ""
    app.dialog.title = "Clear all?"
    app.dialog.message = "Delete every key in localStorage?"
    app.dialog.show()

def _close_dialog(app):
    app.dialog.hide()
    app.dialog_mode = ""
    app.dialog_key = ""

def _confirm_dialog(app):
    mode = app.dialog_mode
    key = app.dialog_key
    _close_dialog(app)
    if mode == "delete":
        _delete_key(app, key)
    elif mode == "clear":
        _clear_all(app)

def _prev_page(app):
    if app.page > 0:
        app.page = app.page - 1

def _next_page(app):
    if len(app.items) == 0:
        return
    max_page = (len(app.items) - 1) // app.page_size
    if app.page < max_page:
        app.page = app.page + 1

def _set_focus(app, name):
    app.focus = name
    app.key_input.focused = (name == "key")
    app.value_input.focused = (name == "value")
    app.filter_input.focused = (name == "filter")

def onAppStart(app):
    _debug("[storage_explorer] onAppStart enter")
    app.width = 1050
    app.height = 700
    app.page = 0
    app.page_size = 8
    app.items = []
    app.total_keys = 0
    app.selected_key = ""
    app.editing = False
    app.focus = "key"
    app.value_type = "Auto"
    app.labStatus = ""
    app.labErrors = ""
    app.dialog_mode = ""
    app.dialog_key = ""
    app.key_input = WaInput(40, 100, w=360, h=36, placeholder="Key, for example theme", label="Key", value="")
    app.filter_input = WaInput(700, 260, w=310, h=36, placeholder="Filter keys", label="", value="")
    app.value_input = WaTextarea(40, 160, w=620, h=80, placeholder='Value, for example dark or {"a": 1}', value="", label="Value")
    app.type_buttons = {}
    x = 420
    for name, w in [("Auto", 70), ("String", 80), ("Number", 90), ("Boolean", 90), ("JSON", 70)]:
        btn = WaButton(name, x, 100, w=w, h=36, variant="brand" if name == "Auto" else "neutral", appearance="filled" if name == "Auto" else "outlined", onClick=(lambda n=name: _set_type(app, n)))
        app.type_buttons[name] = btn
        x = x + w + 8
    app.btnSave = WaButton("Save", 40, 260, w=140, h=36, variant="brand", onClick=lambda: _save_current(app))
    app.btnDelete = WaButton("Delete selected", 190, 260, w=150, h=36, variant="danger", appearance="outlined", onClick=lambda: _ask_delete(app, app.selected_key))
    app.btnClear = WaButton("Clear all", 350, 260, w=120, h=36, variant="neutral", appearance="outlined", onClick=lambda: _ask_clear(app))
    app.btnRefresh = WaButton("Refresh", 480, 260, w=120, h=36, variant="neutral", appearance="outlined", onClick=lambda: _refresh(app))
    app.btnNew = WaButton("New", 610, 260, w=70, h=36, variant="neutral", appearance="outlined", onClick=lambda: _new_entry(app))
    app.btnPrev = WaButton("Prev", 40, 640, w=90, h=32, variant="neutral", appearance="outlined", onClick=lambda: _prev_page(app))
    app.btnNext = WaButton("Next", 140, 640, w=90, h=32, variant="neutral", appearance="outlined", onClick=lambda: _next_page(app))
    app.dialog = WaDialog("Confirm", "", w=400, h=200, variant="danger")
    app.dialog.buttons = [WaButton("Cancel", 0, 0, w=110, h=36, variant="neutral", appearance="outlined", onClick=lambda: _close_dialog(app)), WaButton("Confirm", 0, 0, w=110, h=36, variant="danger", onClick=lambda: _confirm_dialog(app))]
    _set_focus(app, "key")
    _refresh(app)
    _debug("[storage_explorer] onAppStart done")

def redrawAll(app):
    drawRect(0, 0, 1050, 700, fill=rgb(18, 19, 23))
    drawRect(0, 0, 1050, 56, fill=rgb(24, 25, 32))
    drawLabel("Storage Explorer", 20, 14, size=20, fill="white", bold=True, align="left-top")
    drawLabel("Local Storage", 20, 36, size=12, fill=rgb(160, 170, 190), align="left-top")
    drawLabel(str(app.total_keys) + " keys", 950, 18, size=12, fill=rgb(160, 170, 190), align="left-top")
    drawRect(20, 70, 1010, 230, fill=rgb(30, 32, 48), border=rgb(60, 65, 90), borderWidth=1)
    drawLabel("Value type", 420, 82, size=11, fill=rgb(160, 170, 190), bold=True, align="left-top")
    app.key_input.draw()
    app.value_input.draw()
    for btn in app.type_buttons.values():
        btn.draw()
    app.btnSave.draw()
    app.btnDelete.draw()
    app.btnClear.draw()
    app.btnRefresh.draw()
    app.btnNew.draw()
    app.filter_input.draw()
    drawLabel("Filter", 700, 242, size=11, fill=rgb(160, 170, 190), bold=True, align="left-top")
    if app.editing:
        drawLabel("Editing " + app.selected_key, 680, 160, size=12, fill=rgb(255, 200, 100), bold=True, align="left-top")
    else:
        drawLabel("New entry", 680, 160, size=12, fill=rgb(160, 170, 190), bold=True, align="left-top")
    drawLabel("Click a row to edit. Click Delete in a row to remove it.", 680, 180, size=11, fill=rgb(160, 170, 190), align="left-top")
    drawRect(20, 310, 1010, 30, fill=rgb(40, 42, 60))
    drawLabel("Key", 30, 318, size=12, fill="white", bold=True, align="left-top")
    drawLabel("Value", 330, 318, size=12, fill="white", bold=True, align="left-top")
    drawLabel("Type", 800, 318, size=12, fill="white", bold=True, align="left-top")
    drawLabel("Delete", 940, 318, size=12, fill="white", bold=True, align="left-top")
    start_y = 348
    row_h = 36
    for i in range(app.page_size):
        idx = app.page * app.page_size + i
        if idx >= len(app.items):
            break
        k, v = app.items[idx]
        y = start_y + i * row_h
        if k == app.selected_key:
            fill = rgb(50, 70, 110)
        elif i % 2 == 0:
            fill = rgb(28, 30, 44)
        else:
            fill = rgb(24, 26, 38)
        drawRect(20, y, 1010, 34, fill=fill)
        drawLabel(_truncate(k, 32), 30, y + 10, size=12, fill="white", align="left-top")
        drawLabel(_truncate(_display_text(v), 52), 330, y + 10, size=12, fill=rgb(200, 210, 230), align="left-top")
        drawLabel(ls_value_type(v), 800, y + 10, size=12, fill=rgb(160, 170, 190), align="left-top")
        drawLabel("Delete", 940, y + 10, size=12, fill=rgb(255, 120, 120), align="left-top")
    app.btnPrev.draw()
    app.btnNext.draw()
    if len(app.items) == 0:
        max_page = 1
    else:
        max_page = ((len(app.items) - 1) // app.page_size) + 1
    drawLabel("Page " + str(app.page + 1) + " of " + str(max_page), 240, 648, size=12, fill=rgb(160, 170, 190), align="left-top")
    drawLabel(app.labStatus, 20, 676, size=12, fill=rgb(160, 200, 160), align="left-top")
    drawLabel(app.labErrors, 20, 692, size=11, fill=rgb(255, 120, 120), align="left-top")
    if app.dialog.open:
        app.dialog.draw(1050, 700)

def onMousePress(app, mx, my):
    if app.dialog.open:
        for b in app.dialog.buttons:
            if b.contains(mx, my) and b.handlePress(mx, my):
                return True
        return True
    if app.key_input.contains(mx, my):
        _set_focus(app, "key")
        return True
    if app.value_input.contains(mx, my):
        _set_focus(app, "value")
        return True
    if app.filter_input.contains(mx, my):
        _set_focus(app, "filter")
        return True
    for btn in app.type_buttons.values():
        if btn.contains(mx, my) and btn.handlePress(mx, my):
            return True
    for btn in [app.btnSave, app.btnDelete, app.btnClear, app.btnRefresh, app.btnNew, app.btnPrev, app.btnNext]:
        if btn.contains(mx, my) and btn.handlePress(mx, my):
            return True
    start_y = 348
    row_h = 36
    for i in range(app.page_size):
        idx = app.page * app.page_size + i
        if idx >= len(app.items):
            break
        y = start_y + i * row_h
        if 20 <= mx <= 1030 and y <= my <= y + 34:
            k, v = app.items[idx]
            if mx >= 930:
                _ask_delete(app, k)
                return True
            _select_key(app, k)
            _set_focus(app, "value")
            return True
    return False

def _is_delete_key(key):
    if key is None: return False
    if key in (chr(8), chr(127)): return True
    k=str(key).lower()
    if k in ("backspace", "delete", "del", "back_space", "back"): return True
    if len(str(key)) == 1 and ord(str(key)) in (8, 127): return True
    return False

def onKeyPress(app, key):
    if key is None: return
    if app.dialog.open:
        low=str(key).lower()
        if low in ("escape", "esc"): _close_dialog(app); return
        if low in ("enter", "return") or key in (chr(13), chr(10)): _confirm_dialog(app); return
        return
    if app.focus == "key": target = app.key_input
    elif app.focus == "value": target = app.value_input
    elif app.focus == "filter": target = app.filter_input
    else: return
    low=str(key).lower()
    if low in ("shift", "control", "ctrl", "alt", "meta", "capslock", "caps_lock", "caps"): return
    if _is_delete_key(key):
        target.value = target.value[:-1]
        return
    if key == " " or low in ("space", "spacebar"):
        target.value = target.value + " "
        return
    if low in ("enter", "return") or key in (chr(13), chr(10)):
        if app.focus == "key":
            _set_focus(app, "value")
            return
        if app.focus == "value":
            target.value = target.value + "\n"
            return
        if app.focus == "filter":
            app.page = 0
            _refresh(app)
            return
        return
    if low in ("escape", "esc"):
        _set_focus(app, "")
        return
    if low == "tab":
        if app.focus == "value":
            target.value = target.value + "  "
            return
        if app.focus == "key": _set_focus(app, "value")
        elif app.focus == "filter": _set_focus(app, "key")
        else: _set_focus(app, "filter")
        return
    if len(str(key)) == 1:
        target.value = target.value + str(key)
        return

def main():
    runApp(1050, 700)

main()
