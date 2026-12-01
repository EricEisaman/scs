---
name: scs-agent-guide
description: Work on SCS Brython apps in a GitHub Codespace with one grep at a time. Use when building or debugging an SCS app, feature, extension, or bug. Covers Codespace gate, step by step protocol, extensions discovery, 1050x700 app shape, proc_audio, entrypoint flow, image load pattern, and spritesheet metadata.
---

# SCS Agent Guide

## Codespace gate, mandatory first step

Ask this before any code, grep, diagnosis, or file delivery, at the start of every SCS task. Do not assume Codespace from terminal output, pasted logs, or prior turns. Ask explicitly.

First message:

> Are you working in a GitHub Codespace? Reply yes or no.

If the user says no, still follow the core SCS laws in this skill: no timeouts, no fakes, no fallbacks, 1050x700, main() entrypoint, and proc_audio suggestion. The strict one instruction at a time Codespace workflow below applies only when the user says yes.

If the user says yes, do not proceed until you have asked the next question and the user has answered it.

Second message, Codespace only:

> Describe the app, feature, extension, or bug you want to work on in one message. Name the app file if you have one, what it should do, and what is broken or missing.

Do not start discovery, do not give a grep, and do not suggest a fix until the user has answered both questions.

## Codespace workflow, strict

When the user is in a Codespace, follow this workflow for the whole task. Do not skip steps.

1. One instruction at a time. Give exactly one instruction per turn. Wait for the user to paste the result before giving the next instruction.
2. Every instruction must be a paste-ready command block. Never describe an edit or a discovery step in prose only. Always give a specific `grep`, `sed`, `python`, `curl`, or other terminal command the user can paste.
3. No second command in prose, in a code block, or as an alternative. No file delivery until the user has pasted results and you state what you learned.
4. Do not ask for a file, a screenshot, or a second log while a grep is outstanding.
5. Do not narrate tool names or search mechanics. State the finding, then the next single command.
6. After an edit command, the next instruction must be a verification command, for example `git --no-pager status --short` or a `grep -n` check for the changed line. Do not deliver until verification passes.
7. Keep responses lean and focused. Address only the stated issue. Do not add filler, AI verbiage, or unrelated refactors.

Command shapes to use:

- Discovery: `grep -rn "pattern" --include="*.py" .`
- Small edit: `sed -i` with an exact pattern
- Larger edit: `python3 << 'PY'` heredoc that reads a file, replaces an exact block, and writes it back
- Fetch check: `curl -s -o /dev/null -w "%{http_code}" <url>`
- Verification: `git --no-pager status --short` and `grep -n "expected text" <file>`

## Discovery, extensions folder first

Never assume the extension list from memory. Discover it fresh in every Codespace task with grep, one command at a time.

1. First discovery command, from repo root:
   `ls -1 extensions/`
2. After the user pastes that list, next discovery command:
   `grep -rn "^def \|^class " extensions/*.py`
3. Only after those results, suggest an existing extension to reuse, or propose a new extension. If you propose a new extension, name the existing extension it extends from and name the file it will live in.
4. Before suggesting any audio work, grep for proc_audio first. See Audio section below.
5. Before suggesting any spritesheet work, grep for the current spritesheet extension and for `setAttribute.*src` versus `.src =`. See Image load law below.

## App shape, always 1050x700 and main()

For any created app, always suggest 1050x700 dimensions. Do not suggest another size unless the user explicitly asks for a different size.

Every app must use this entrypoint shape:

```python
def main():
    runApp(1050, 700)

main()
```

Rules:

- `def main(): runApp(1050, 700)` plus a `main()` call at the bottom.
- `onAppStart(app)` sets all state, then calls `aio.run` for the auto load if a load is needed.
- `redrawAll` draws only from `app` state. No DOM panel. Lab controls are drawn in canvas.
- Animations change only on user key or click. No autoswitch.
- No timeouts. Only event driven: load event, key, mouse, step.
- No fakes, no placeholders, no synthetic pixels.
- No fallbacks. One URL, one bind, one schedule path, one slicing path. An error sets a visible error on canvas and stops. It never tries a second URL, a second bind, or a second loader.
- No skibbidy. Lean, focused, no filler, no AI verbiage.
- No emdashes. Use commas, colons, and periods.

## Audio, proc_audio first

After the user describes the app, decide if sound would provide a meaningful positive user experience. Examples: game feedback, collisions, pickups, UI clicks, win or lose cues, ambient music for a game or lab, audio feedback for a training app.

If yes, always suggest one of these two options before suggesting any other audio path:

1. Augment the app with the existing `proc_audio` extension.
2. Build a new extension that extends from the `proc_audio` extension.

Do not build a second audio system, do not copy proc_audio code into the app, and do not use a raw audio path alongside proc_audio. One audio path only.

Suggested wording in Codespace mode:

> Sound would help here for [specific reason]. I suggest we augment this app with the proc_audio extension, or build a new extension that extends from proc_audio. Want to do that?

Then give one grep to confirm proc_audio exists and what it provides, for example `grep -n "^def \|^class " extensions/proc_audio.py`, and wait for the pasted result.

If sound would not help, say so in one sentence and move on. Do not force audio.

## No timeouts, event driven only

Never add timeouts to code. Code must always be event driven.

Forbidden:

- `window.setTimeout`, `window.setInterval` used as a timeout
- `time.sleep`, `aio.sleep` used as a timeout or a wait and retry
- Polling loops, retry loops with sleep, debounce with sleep
- Any wait then try a second path

Allowed drivers only:

- `aio.run(coro)` as the single driver for a load
- Load event, key event, mouse event, `onStep`, `onAppStart`
- A visible error on canvas on failure, then stop

## No fakes, no fallbacks

Prohibited from ever coding fakes or fallbacks:

- Placeholder pixels, synthetic pixels, synthetic data, dummy sound, dummy frames
- Second URL, second loader, second bind, second slicing path
- Silent `except: pass`, silent default that hides a real error
- Guessed grid, guessed frame size, guessed asset size to fit a wrong file

On error, set a visible error on canvas naming the source and the stage, then stop. Do not try another path.

## Debugging protocol, strict

When the user says one grep or curl at a time, obey literally.
Give exactly one grep or curl command per turn.
No second command in prose, in a code block, or as an alternative.
No file delivery until the user has pasted results and you state what you learned.
Wait for the pasted result before the next command.
Do not ask for a file, a screenshot, or a second log while a grep is outstanding.
Do not narrate tool names or search mechanics. State the finding, then the next single command.

## SCS entrypoint flow, from codespace grep

Source: `scs_entrypoint.py`.

1. `exec_code` logs `SCS exec code`, then runs `exec(code, _user_ns)`.
2. `_user_ns` is prefilled with the SCS API: `runApp`, `run`, `loop`, `cmu_graphics_run`, `App`, draw functions, and more.
3. During exec, user code that calls `main()` calls `runApp`, which activates the renderer at the requested size.
4. After exec, `exec_code` calls `_refresh_user_funcs()`, logs `SCS exec ok` with the found callbacks, and if callbacks exist and no loop is running, calls `run_app(width, height)`.
5. `run_app` calls `_refresh_user_funcs()`, `stop()`, creates or reuses `App`, clears shapes, then calls `_call('onAppStart', app)`.
6. `_call` catches an exception and logs `SCS _call <name> failed: <error>`. If the console shows no `_call onAppStart failed` line, `onAppStart` did not raise.
7. A minimal app with no `main()` and no `runApp()` still auto starts. That proves the starter after exec is the real start, not the `runApp` call inside exec.
8. `run_app` can run twice: once from user `runApp` during exec, once from auto start after exec. `onAppStart` must therefore be safe to run again. It must reset state at the top, not append.

## Async law for SCS

Proven by `apps/fetch_demo.py` and `apps/mlp.py`.

- `aio.run(coro)` is the driver. It pumps the Brython loop while waiting for JS events.
- `aio.ensure_future(coro)` alone does not pump the loop. A task scheduled with it from a sync callback can sit unscheduled and never run. Do not use it as the driver in SCS callbacks.
- `fetch_demo.py` uses bare `aio.run(load_poem(app))` in `onAppStart`, `onKeyPress`, and `onMousePress`. That is the correct shape.
- `onAppStart` is sync. Inside it, call `aio.run` once for the load. Do not wrap it in a second scheduling path.

## Image load law, the one working pattern

Proven by `apps/mlp.py` `process_upload_to_28x28`, which works. Broken by `extensions/file_loader.py` `load_image` and the old `extensions/spritesheet.py` `_load_image`, which both fail.

Working pattern, exactly:

```python
fut = aio.Future()
img = window.Image.new()
def loaded(event):
    fut.set_result(result)
def on_error(event):
    fut.set_result(None)
img.bind("load", loaded)
img.bind("error", on_error)
img.setAttribute("src", object_url)
result = await fut
```

Rules:

- Bind first, set source last.
- Use `img.bind("load", ...)` and `img.bind("error", ...)`.
- Use `img.setAttribute("src", src)`. Never use `img.src = src`.
- `img.src = src` never fires load here. That is why `spritesheet.py` and `file_loader.py` both showed no sheet loaded while Network showed 200. The bytes arrived. The load event never fired.
- `file_loader.py` uses `image.onload = ...`, `image.src = ...`, and `await window.Promise.new(executor)`. That is a different path and it is currently broken. Do not copy it. Do not keep it as a second path.
- `image_processing.py` uses `file_loader.load_image` and currently does not load. `mlp.py` uses bind plus setAttribute and does load. Treat `mlp.py` as the control and `file_loader.py` as the broken comparison.
- For a blob, data, or relative same origin source, set no crossOrigin. For a proven different origin http source, if crossOrigin is needed, set it with `setAttribute`, not with property assignment, and keep one rule. Never guess anonymous when the origin is unknown.
- Slicing must use the loaded image only. Draw it to a canvas, call `getImageData` or `toDataURL` after load. A tainted canvas then fails loudly at load with a frame index, not later on first draw.

## Verification greps

Run these from the repo root, one at a time when the one grep protocol is in force:

- `grep -rn "SCS exec code" --include="*.py" --include="*.html" --include="*.js" .`
- `grep -n -A 60 "def _call" scs_entrypoint.py`
- `grep -n "aio\." apps/fetch_demo.py`
- `grep -n -A 60 "img=window.Image.new" apps/mlp.py`
- `grep -rn "setAttribute.*src\|\.src =" --include="*.py" .`

The last grep is the check. The only `setAttribute("src", ...)` for an image load should be the working one. Any remaining `img.src =` or `image.src =` is a bug, not a style choice.

## Failure reading

- `No sheet loaded` with an empty error line means the load coroutine never ran or never resolved. Check the schedule driver first, then the `setAttribute` line.
- `No sheet loaded` with a red error line means the load ran and failed. Read that error. It already names the path and the stage.
- Network 200 with no load event means the event never fired. It does not mean the image loaded. Check `setAttribute` versus `.src =`.
- No `_call onAppStart failed` line means `onAppStart` did not raise. The bug is inside the scheduled task, not in `onAppStart` itself.

## Version management, _N versions, last 3 only

- Never use random suffixes: no `_lab`, `_strict`, `_old`, `_new`, `_fixed`, `_lab_18`, `_copy`, or date strings. Those are how the wrong file was delivered.
- Version every app copy with a sequential integer suffix: `sprites_1.py`, `sprites_2.py`, `sprites_3.py`. Same for the extension: `spritesheet_1.py`, `spritesheet_2.py`, `spritesheet_3.py`. Higher N is newer. N never reuses a deleted number and never jumps.
- Only ever keep the last 3 versions. When you create `_4`, delete `_1` first, so only `_2`, `_3`, `_4` remain. When you create `_5`, delete `_2`, so only `_3`, `_4`, `_5` remain. Never keep `_1` through `_10`.
- No base file without a suffix for app copies. Do not keep both `sprites.py` and `sprites_3.py`. The deliverable is the highest N file, for example `sprites_3.py`. If a base `sprites.py` exists from an old turn, delete it as part of the prune.
- Before delivery, list the versioned files. The list must be exactly the last 3, for example `sprites_1.py`, `sprites_2.py`, `sprites_3.py`, nothing else. If the list shows `_lab`, `_strict`, or a base file, prune before delivery.
- Never deliver from memory. Read the highest N file from disk and grep the critical lines in that file: extension highest N must contain `setAttribute("src"`, app highest N must contain `_debug` helper and `aio.run(_load_example`. If any check fails, do not deliver. Fix the highest N file, then re-check.
- When the user says wrong file, stop. Do not deliver another copy on top. Prune to last 3 first, fix the highest N, then deliver only that highest N file.
- The user must copy the highest N file to the codespace. After copy, the codespace grep must show the fix in that file, for example `grep -n "setAttribute.*src" extensions/spritesheet.py` must show `setAttribute`, not `img.src =`.

## Logger system, SCS style

- SCS platform logger is `_debug_log` in `scs_entrypoint.py` line 400. It logs ONCE. Brython `print()` already goes to DevTools, so `console.log` plus `print` duplicates every line and looks like double run.
- App debug log must follow the same rule: try `window.console.log(msg)` and return, except `print(msg)` only as fallback. Never both. Never canvas `drawLabel` for debug logs.
- `metrics_log` in `robot_training.py` is NOT the debug log. It is a metrics overlay for per step metrics. Do not use it for debug.
- `onAppStart` debug: define local `_debug` helper at top of `onAppStart`, call `_debug("[sprites] onAppStart enter ...")` first, then `_debug("[sprites] onAppStart done ...")` after `aio.run`. One call equals one line in console.
- Canvas `labStatus` and `labErrors` are user facing status, not debug log. Keep them, but do not draw debug log lines with `drawLabel`.

## Delivery rule, only latest, only changed

- Only ever give the latest files.
- Only give the one or ones that changed since the last delivery. If only the app changed, give only the app. If only the extension changed, give only the extension. If only the asset changed, give only the asset. Never give both code files when only one changed.
- Never give a file that did not change as a refresher.
- The version number is the proof of latest. The highest N is the latest. Do not give _1 or _2 when _3 is latest, unless _1 or _2 is the one that changed.
- When the file in the codespace has the wrong size, the fix can be the asset itself, not the code. Do not change the grid to fit a wrong file. Check the asset size first: 534x799 cannot be 4x4, 128x128 can. Restore the correct asset.

## SCS 2D image draw, from scs_2d.py and scs_entrypoint.py

Source: `scs_2d.py` is the 2D renderer. `scs_entrypoint.py:2289` is the Python API.

Renderer, no align:

```python
def draw_image(self, path, left, top, w, h, opacity=100, rotateAngle=0):
    ctx.drawImage(img, left, top, w, h)
```

Python API, has align:

```python
def drawImage(path, x, y, width=None, height=None, opacity=100, rotateAngle=0,
              align='center', visible=True, hud=False, centerZ=None):
    left, top = _resolve_bbox(float(x), float(y), w, h, align)
    r.draw_image(path, left, top, w, h, opacity=opacity, rotateAngle=rotateAngle)
```

Rules:

- `drawImage` takes `align`, default `'center'`. With default, `x, y` is the center. With `align='left-top'`, `x, y` is left, top.
- `draw_image` takes `left, top` only. It has no `align` param. Do not pass `align` to it.
- `align` appears in `scs_2d.py` only on the label path. That does not mean images have no align. The align conversion lives in `scs_entrypoint.py` via `_resolve_bbox`.
- Extension draw helpers must pass `align` explicitly. `draw_sprite` and `draw_frame` use `align="center"`. `draw_sprite_left_top` uses `align="left-top"`. Never rely on the default silently.
- The app passes center coords to `draw_sprite`. Shadow math in the app uses `screen_y + display_h // 2`, which is the bottom edge only if `screen_x, screen_y` is the center. That confirms the center contract.

## Spritesheet extension, pro metadata

The extension must handle all relevant metadata, not just cols, rows, and frame size.

Grid and sheet:

- `name`, `source_url`, `source_kind`, `source_file_name`, `sheetWidth`, `sheetHeight`, `cols`, `rows`, `frameWidth`, `frameHeight`, `margin`, `spacing`, `originX`, `originY`, `frameMode` (`auto` or `explicit`), `scale`, `app`, `version`, `image_format`, `description`, `tags`.

Transparency:

- `transparentMode`: `none`, `color`, or `alpha`. `none` clears color and tolerance. `color` requires `transparentColor` plus `transparentTolerance`. `alpha` uses the image alpha channel and does no color keying.
- `transparentColor` accepts `None`, `(r, g, b)`, `#rrggbb`, `#rrggbbaa`, or `"transparent"`.
- `transparentTolerance` is a non negative int.

Frames:

- `frame_names`, `frame_tags`, `frame_durations` are lists with one entry per frame, in index order. `frame_metadata(index)` returns `index, row, col, x, y, width, height, name, tag, duration_ms`.
- `frame_rect(index)` is exact. No guessing when the grid does not fit the sheet.

Animations:

- Each animation is `frames, fps, loop, pingpong` plus optional `durations` (one ms per frame), `duration_ms`, `tag`, `direction` (`forward`, `reverse`, `pingpong`), `repeat`.
- `direction='pingpong'` forces `pingpong=True`.
- `animation_metadata(name)` returns `name, frames, frame_count, fps, loop, pingpong, direction, tag, repeat, durations_ms, total_duration_ms, total_duration_seconds`.
- Unknown keys in an animation or in sheet metadata raise `bad_metadata`. Nothing is silently ignored.

Round trip and interchange:

- `to_dict()` returns every field above, including `transparentMode`, `frameMode`, `source_*`, `frame_names`, `frame_tags`, `frame_durations` when present.
- `metadata` is the same dict as `to_dict()`.
- `from_dict(data, image=...)` rebuilds from that dict. `from_json(text)` detects SCS, Aseprite, TexturePacker, or Piskel JSON and returns the parsed metadata dict.
- Aseprite: `meta` plus `frames` with `frame {x,y,w,h}`, `duration`, `filename`, and `meta.frameTags` become animations. TexturePacker: `frames` as a dict of `name to {frame}`. Piskel: `piskel` object with `name, description, fps, version`.
- `from_url`, `from_blob`, `from_data_url`, `from_file` all accept the same metadata kwargs and carry them through `_from_image` to `__init__`. No metadata is dropped on load.

Image load and CORS:

- `crossOrigin` must use `img.setAttribute("crossorigin", value)`, not `img.crossOrigin = value`. Property assignment is the same class of bug as `img.src = src`.
- Error handlers must not format the event object into the message. The message names the source only.
- Same origin, relative, `data:`, `blob:` never set `crossOrigin`. Absolute `http(s)` sets `anonymous` only when its origin differs from page origin.
