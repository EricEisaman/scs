---
name: scs-spritesheet-debugging
description: Debug SCS Brython apps in a codespace with one grep at a time. Use when a SCS app shows no sheet loaded, no image loaded, or an async load never completes. Covers SCS entrypoint flow, the one working image load pattern, and the one grep at a time protocol.
---

# SCS spritesheet debugging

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

## App shape

- 1050 by 700 SCS app.
- `def main(): runApp(1050, 700)` plus a `main()` call at the bottom.
- `onAppStart(app)` sets all state, then calls `aio.run` for the auto load.
- `redrawAll` draws only from `app` state. No DOM panel. Lab controls are drawn in canvas.
- Animations change only on user key or click. No autoswitch.
- No timeouts. Only event driven: load event, key, mouse, step.
- No fakes, no placeholders, no synthetic pixels.
- No fallbacks. One URL, one bind, one schedule path, one slicing path. An error sets a visible error on canvas and stops. It never tries a second URL, a second bind, or a second loader.
- No skibbidy. Lean, focused, no filler, no AI verbiage.
- No emdashes. Use commas, colons, and periods.

## Failure reading

- `No sheet loaded` with an empty error line means the load coroutine never ran or never resolved. Check the schedule driver first, then the `setAttribute` line.
- `No sheet loaded` with a red error line means the load ran and failed. Read that error. It already names the path and the stage.
- Network 200 with no load event means the event never fired. It does not mean the image loaded. Check `setAttribute` versus `.src =`.
- No `_call onAppStart failed` line means `onAppStart` did not raise. The bug is inside the scheduled task, not in `onAppStart` itself.
