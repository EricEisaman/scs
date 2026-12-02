"""SCS extension: spritesheet. Strict, no fallbacks.

Load a PNG spritesheet exported from Piskel and slice it into frames.
Frames are row by row, left to right, top to bottom. Every piece of
metadata is required. If a value is missing, wrong, or does not fit
the sheet, the call raises SpritesheetError and loads nothing.

Model plus View. The Model never draws. The View helpers at the bottom
use the 2D CMU Graphics API only: drawImage, drawRect, drawLabel.
The app draws every visible component with those helpers inside the
1050 by 700 app bounds. No DOM panel is used for the lab.

Use it with browser.aio from the app:

    import extensions.spritesheet as spritesheet_ext
    from browser import aio

    async def load_sheet(app):
        app.sheet = await spritesheet_ext.Spritesheet.from_url(
            "apps/assets/spritesheet-example.png",
            cols=4, rows=4, frame_width=32, frame_height=32,
            margin=0, spacing=0, origin_x=0, origin_y=0,
            animations={
                "down": {"frames": [0, 1, 2, 3], "fps": 8,
                         "loop": True, "pingpong": False},
            },
            transparent_color=None, transparent_tolerance=0,
        )
        app.sprite = spritesheet_ext.Sprite(app.sheet, "down", 50)

    def redrawAll(app):
        spritesheet_ext.draw_sprite(app.sprite, 200, 200, 96, 96)

There are no timeouts and no polling. Image loading is driven by
browser load and error events. Animation timing is driven by the app
calling Sprite.advance from onStep. The app owns animation selection.
This module never switches animations on its own.
"""

from browser import aio, window
from scs import drawImage, drawRect, drawLabel, rgb

WINDOW = window
DOCUMENT = WINDOW.document


class SpritesheetError(Exception):
    """Raised when a sheet cannot be loaded, sliced, or played."""

    def __init__(self, message, code="spritesheet_error"):
        super().__init__(message)
        self.code = code


def _require_int(value, name):
    if type(value) is not int:
        raise SpritesheetError(
            "Expected an integer for %s, got %r." % (name, value),
            code="bad_metadata",
        )
    return value


def _require_positive_int(value, name):
    result = _require_int(value, name)
    if result < 1:
        raise SpritesheetError(
            "%s must be at least 1, got %d." % (name, result),
            code="bad_metadata",
        )
    return result


def _require_nonnegative_int(value, name):
    result = _require_int(value, name)
    if result < 0:
        raise SpritesheetError(
            "%s must be at least 0, got %d." % (name, result),
            code="bad_metadata",
        )
    return result


def _require_bool(value, name):
    if type(value) is not bool:
        raise SpritesheetError(
            "Expected True or False for %s, got %r." % (name, value),
            code="bad_metadata",
        )
    return value


def _require_str(value, name):
    if type(value) is not str or value == "":
        raise SpritesheetError(
            "Expected a non empty string for %s, got %r." % (name, value),
            code="bad_metadata",
        )
    return value


def _require_dict(value, name):
    if type(value) is not dict:
        raise SpritesheetError(
            "Expected a dict for %s, got %r." % (name, value),
            code="bad_metadata",
        )
    return value


def _validate_no_unknown(value, allowed, name):
    _require_dict(value, name)
    for key in value:
        if key not in allowed:
            raise SpritesheetError(
                "%s has unknown key %r. Allowed keys: %s."
                % (name, key, ", ".join(sorted(allowed))),
                code="bad_metadata",
            )


def _parse_transparent_mode(value, name):
    if value is None:
        return "none"
    if type(value) is not str:
        raise SpritesheetError(
            "transparentMode for %s must be none, color, or alpha, got %r."
            % (name, value),
            code="bad_metadata",
        )
    text = value.strip().lower()
    if text not in ("none", "color", "alpha"):
        raise SpritesheetError(
            "transparentMode for %s must be none, color, or alpha, got %r."
            % (name, value),
            code="bad_metadata",
        )
    return text


def _parse_frame_mode(value, name):
    if value is None:
        return "explicit"
    if type(value) is not str:
        raise SpritesheetError(
            "frameMode for %s must be auto or explicit, got %r."
            % (name, value),
            code="bad_metadata",
        )
    text = value.strip().lower()
    if text not in ("auto", "explicit"):
        raise SpritesheetError(
            "frameMode for %s must be auto or explicit, got %r."
            % (name, value),
            code="bad_metadata",
        )
    return text


def _parse_color(value, name):
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        if text.lower() == "transparent":
            return (0, 0, 0, 0)
        if text.startswith("#") and len(text) in (7, 9):
            try:
                if len(text) == 9:
                    return (
                        int(text[1:3], 16),
                        int(text[3:5], 16),
                        int(text[5:7], 16),
                        int(text[7:9], 16),
                    )
                return (
                    int(text[1:3], 16),
                    int(text[3:5], 16),
                    int(text[5:7], 16),
                )
            except ValueError:
                raise SpritesheetError(
                    "Bad hex color for %s: %r. Use #rrggbb or #rrggbbaa."
                    % (name, value),
                    code="bad_metadata",
                )
        raise SpritesheetError(
            "Color for %s must be None, (r, g, b), or #rrggbb, got %r."
            % (name, value),
            code="bad_metadata",
        )
    if isinstance(value, (list, tuple)) and len(value) == 3:
        parsed = tuple(_require_int(v, name) for v in value)
        for channel in parsed:
            if channel < 0 or channel > 255:
                raise SpritesheetError(
                    "Color channel for %s must be 0 to 255, got %r."
                    % (name, value),
                    code="bad_metadata",
                )
        return parsed
    raise SpritesheetError(
        "Color for %s must be None, (r, g, b), or #rrggbb, got %r."
        % (name, value),
        code="bad_metadata",
    )


def _normalize_animations(animations):
    if type(animations) is not dict:
        raise SpritesheetError(
            "Animations must be a dict of name to spec, got %r." % (animations,),
            code="bad_metadata",
        )
    if len(animations) == 0:
        raise SpritesheetError(
            "Animations must contain at least one animation.",
            code="bad_metadata",
        )
    result = {}
    for name in animations:
        if type(name) is not str or name == "":
            raise SpritesheetError(
                "Animation names must be non empty strings, got %r." % (name,),
                code="bad_metadata",
            )
        spec = animations[name]
        _require_dict(spec, "animation %r" % (name,))
        _validate_no_unknown(
            spec,
            ("frames", "fps", "loop", "pingpong", "durations", "duration_ms",
             "tag", "direction", "repeat", "frame_tags"),
            "animation %r" % (name,),
        )
        for key in ("frames", "fps", "loop", "pingpong"):
            if key not in spec:
                raise SpritesheetError(
                    "Animation %r is missing %r. Give frames, fps, loop, and pingpong."
                    % (name, key),
                    code="bad_metadata",
                )
        frames = spec["frames"]
        if type(frames) not in (list, tuple) or len(frames) == 0:
            raise SpritesheetError(
                "Animation %r needs a non empty frames list." % (name,),
                code="bad_metadata",
            )
        clean = []
        for frame in frames:
            clean.append(_require_int(frame, "frame index for %s" % (name,)))
        fps = _require_positive_int(spec["fps"], "fps for %s" % (name,))
        loop = _require_bool(spec["loop"], "loop for %s" % (name,))
        pingpong = _require_bool(spec["pingpong"], "pingpong for %s" % (name,))
        durations = None
        if "durations" in spec and spec["durations"] is not None:
            raw = spec["durations"]
            if type(raw) not in (list, tuple) or len(raw) != len(clean):
                raise SpritesheetError(
                    "Animation %r durations must be a list with one ms value per frame, got %r."
                    % (name, raw),
                    code="bad_metadata",
                )
            durations = []
            for d in raw:
                durations.append(_require_positive_int(d, "duration_ms for %s" % (name,)))
        duration_ms = None
        if "duration_ms" in spec and spec["duration_ms"] is not None:
            duration_ms = _require_positive_int(spec["duration_ms"], "duration_ms for %s" % (name,))
        tag = None
        if "tag" in spec and spec["tag"] is not None:
            tag = _require_str(spec["tag"], "tag for %s" % (name,))
        direction = "forward"
        if "direction" in spec and spec["direction"] is not None:
            if type(spec["direction"]) is not str:
                raise SpritesheetError(
                    "Animation %r direction must be forward, reverse, or pingpong, got %r."
                    % (name, spec["direction"]),
                    code="bad_metadata",
                )
            direction = spec["direction"].strip().lower()
            if direction not in ("forward", "reverse", "pingpong"):
                raise SpritesheetError(
                    "Animation %r direction must be forward, reverse, or pingpong, got %r."
                    % (name, spec["direction"]),
                    code="bad_metadata",
                )
            if direction == "pingpong":
                pingpong = True
        repeat = None
        if "repeat" in spec and spec["repeat"] is not None:
            repeat = _require_positive_int(spec["repeat"], "repeat for %s" % (name,))
        result[name] = {
            "name": name,
            "frames": clean,
            "fps": fps,
            "loop": loop,
            "pingpong": pingpong,
            "durations": durations,
            "duration_ms": duration_ms,
            "tag": tag,
            "direction": direction,
            "repeat": repeat,
        }
    return result





async def _load_image(src, cross_origin):
    if type(src) is not str or src == "":
        raise SpritesheetError(
            "Image source must be a non empty string, got %r." % (src,),
            code="bad_metadata",
        )
    # Same-origin, relative, data:, and blob: URLs must NOT set
    # crossOrigin. Setting anonymous on a same-origin file without CORS
    # headers makes the load fail or taints the canvas, and then
    # toDataURL raises. Only absolute http(s) URLs use anonymous.
    if cross_origin is not None and type(cross_origin) is not str:
        raise SpritesheetError(
            "cross_origin must be a string or None.",
            code="bad_metadata",
        )
    fut = aio.Future()
    img = WINDOW.Image.new()
    if cross_origin is not None:
        img.setAttribute("crossorigin", cross_origin)
    settled = [False]

    def _on_load(event):
        if settled[0]:
            return
        settled[0] = True
        fut.set_result(img)

    def _on_error(event):
        if settled[0]:
            return
        settled[0] = True
        fut.set_exception(SpritesheetError(
            "Failed to load image from %r. Check that the file exists "
            "at that path and the server returned 200, not 404."
            % (src,),
            code="load_failed",
        ))

    # mlp.py works with bind + setAttribute. img.src = never fires load
    # here, same as file_loader.py. One path: bind + setAttribute.
    img.bind("load", _on_load)
    img.bind("error", _on_error)
    img.setAttribute("src", src)
    image = await fut
    if image is None:
        raise SpritesheetError(
            "Could not load image from %r." % (src,),
            code="load_failed",
        )
    return image


def _cross_origin_for_url(url):
    # Single rule: same-origin never sets crossOrigin.
    # A 200 in Network means the bytes arrived. Setting
    # crossOrigin="anonymous" on a same-origin file forces a CORS
    # fetch, and without Access-Control-Allow-Origin the browser
    # rejects the image for canvas use even though the HTTP
    # request returned 200. That is exactly the NO SHEET LOADED
    # failure: load at network level, reject at canvas level.
    # Relative, data:, blob: are same-origin. Absolute http(s)
    # is same-origin when its origin equals page origin.
    if url.startswith("data:") or url.startswith("blob:"):
        return None
    if url.startswith("http://") or url.startswith("https://"):
        try:
            page_origin = str(WINDOW.location.origin)
        except Exception:
            page_origin = ""
        # Only set anonymous when different origin is proven.
        # If origin is unknown, do not guess anonymous. No
        # crossOrigin is the single rule. A cross-origin image
        # without it still loads, slicing then raises a clear
        # tainted error instead of a silent CORS reject.
        if page_origin == "":
            return None
        rest = url.split("://", 1)[1]
        url_origin = url.split("://", 1)[0] + "://" + rest.split("/", 1)[0]
        if url_origin == page_origin:
            return None
        return "anonymous"
    return None


def _image_size(image):
    width = image.naturalWidth
    height = image.naturalHeight
    if type(width) is not int and type(width) is not float:
        raise SpritesheetError(
            "Loaded image has no naturalWidth.",
            code="load_failed",
        )
    if type(height) is not int and type(height) is not float:
        raise SpritesheetError(
            "Loaded image has no naturalHeight.",
            code="load_failed",
        )
    width = int(width)
    height = int(height)
    if width < 1 or height < 1:
        raise SpritesheetError(
            "Loaded image has no size. The file may be empty or corrupt.",
            code="load_failed",
        )
    return width, height


async def measure_url(url):
    """Return (width, height) for a URL, using the same loader as from_url."""
    image = await _load_image(url, _cross_origin_for_url(url))
    return _image_size(image)


async def measure_blob(blob):
    """Return (width, height) for a Blob or File."""
    if blob is None:
        raise SpritesheetError("measure_blob needs a Blob or File.", code="bad_metadata")
    object_url = WINDOW.URL.createObjectURL(blob)
    try:
        image = await _load_image(object_url, None)
        return _image_size(image)
    finally:
        WINDOW.URL.revokeObjectURL(object_url)


class Animation:
    """One named animation: an ordered list of frame indices plus timing."""

    def __init__(self, name, frames, fps, loop, pingpong,
                 durations=None, duration_ms=None, tag=None,
                 direction="forward", repeat=None):
        spec = _normalize_animations({name: {
            "frames": frames, "fps": fps, "loop": loop, "pingpong": pingpong,
            "durations": durations, "duration_ms": duration_ms, "tag": tag,
            "direction": direction, "repeat": repeat,
        }})[name]
        self.name = spec["name"]
        self.frames = spec["frames"]
        self.fps = spec["fps"]
        self.loop = spec["loop"]
        self.pingpong = spec["pingpong"]
        self.durations = spec["durations"]
        self.duration_ms = spec["duration_ms"]
        self.tag = spec["tag"]
        self.direction = spec["direction"]
        self.repeat = spec["repeat"]

    @property
    def frame_durations_ms(self):
        if self.durations is not None:
            return list(self.durations)
        if self.duration_ms is not None:
            return [self.duration_ms] * len(self.frames)
        base = 1000 // self.fps if self.fps > 0 else 0
        if base < 1:
            base = 1
        return [base] * len(self.frames)

    @property
    def total_duration_ms(self):
        return sum(self.frame_durations_ms)

    @property
    def total_duration_seconds(self):
        return self.total_duration_ms / 1000.0

    def to_dict(self):
        out = {
            "frames": list(self.frames),
            "fps": self.fps,
            "loop": self.loop,
            "pingpong": self.pingpong,
        }
        if self.durations is not None:
            out["durations"] = list(self.durations)
        if self.duration_ms is not None:
            out["duration_ms"] = self.duration_ms
        if self.tag is not None:
            out["tag"] = self.tag
        if self.direction != "forward":
            out["direction"] = self.direction
        if self.repeat is not None:
            out["repeat"] = self.repeat
        return out

    def metadata(self):
        return {
            "name": self.name,
            "frames": list(self.frames),
            "frame_count": len(self.frames),
            "fps": self.fps,
            "loop": self.loop,
            "pingpong": self.pingpong,
            "direction": self.direction,
            "tag": self.tag,
            "repeat": self.repeat,
            "durations_ms": self.frame_durations_ms,
            "total_duration_ms": self.total_duration_ms,
            "total_duration_seconds": self.total_duration_seconds,
        }

    @property
    def frame_count(self):
        return len(self.frames)

    def _cycle_length(self):
        if self.pingpong and len(self.frames) > 2:
            return 2 * len(self.frames) - 2
        return len(self.frames)

    def position_at_tick(self, tick, steps_per_second):
        _require_int(tick, "tick")
        _require_positive_int(steps_per_second, "steps_per_second")
        return (tick * self.fps) // steps_per_second

    def position_index_at_tick(self, tick, steps_per_second):
        position = self.position_at_tick(tick, steps_per_second)
        if self.loop:
            cycle = self._cycle_length()
            position = position % cycle
            if self.pingpong and position >= len(self.frames):
                position = cycle - position
            return position
        if position >= len(self.frames):
            return len(self.frames) - 1
        return position

    def frame_index_at_tick(self, tick, steps_per_second):
        position = self.position_index_at_tick(tick, steps_per_second)
        return self.frames[position]

    def is_finished_at_tick(self, tick, steps_per_second):
        if self.loop:
            return False
        position = self.position_at_tick(tick, steps_per_second)
        return position >= len(self.frames)


class Spritesheet:
    """A loaded Piskel PNG plus its grid layout and named animations."""

    def __init__(self, image, sheet_width, sheet_height, cols, rows,
                 frame_width, frame_height, margin, spacing,
                 origin_x, origin_y, animations,
                 transparent_color, transparent_tolerance,
                 name=None, source_url=None, source_kind=None,
                 source_file_name=None, frame_mode=None,
                 transparent_mode=None, scale=None,
                 frame_names=None, frame_tags=None, frame_durations=None,
                 app=None, version=None, image_format=None,
                 description=None, tags=None):
        if image is None:
            raise SpritesheetError(
                "Spritesheet needs a loaded image.", code="bad_metadata"
            )
        sheet_width = _require_positive_int(sheet_width, "sheetWidth")
        sheet_height = _require_positive_int(sheet_height, "sheetHeight")
        cols = _require_positive_int(cols, "cols")
        rows = _require_positive_int(rows, "rows")
        frame_width = _require_positive_int(frame_width, "frameWidth")
        frame_height = _require_positive_int(frame_height, "frameHeight")
        margin = _require_nonnegative_int(margin, "margin")
        spacing = _require_nonnegative_int(spacing, "spacing")
        origin_x = _require_int(origin_x, "originX")
        origin_y = _require_int(origin_y, "originY")
        needed_width = (
            origin_x + margin + cols * frame_width
            + (cols - 1) * spacing + margin
        )
        needed_height = (
            origin_y + margin + rows * frame_height
            + (rows - 1) * spacing + margin
        )
        if needed_width > sheet_width or needed_height > sheet_height:
            raise SpritesheetError(
                "Grid needs %dx%d but the sheet is only %dx%d. "
                "Check cols, rows, frameWidth, frameHeight, margin, spacing, "
                "originX, and originY. Nothing is guessed. "
                "Extra padding on the right and bottom is allowed."
                % (needed_width, needed_height, sheet_width, sheet_height),
                code="bad_metadata",
            )
        self._image = image
        self.sheet_width = sheet_width
        self.sheet_height = sheet_height
        self.cols = cols
        self.rows = rows
        self.frame_width = frame_width
        self.frame_height = frame_height
        self.margin = margin
        self.spacing = spacing
        self.origin_x = origin_x
        self.origin_y = origin_y
        self.transparent_color = _parse_color(
            transparent_color, "transparentColor"
        )
        self.transparent_tolerance = _require_nonnegative_int(
            transparent_tolerance, "transparentTolerance"
        )
        if transparent_mode is None and self.transparent_color is not None:
            self.transparent_mode = "color"
        else:
            self.transparent_mode = _parse_transparent_mode(
                transparent_mode, "transparentMode"
            )
        if self.transparent_mode == "none":
            self.transparent_color = None
            self.transparent_tolerance = 0
        if self.transparent_mode == "color" and self.transparent_color is None:
            raise SpritesheetError(
                "transparentMode is color but transparentColor is None. Give a color or use mode none or alpha.",
                code="bad_metadata",
            )
        self.frame_mode = _parse_frame_mode(frame_mode, "frameMode")
        self.name = name if type(name) is str else ""
        if self.name == "":
            self.name = source_file_name if type(source_file_name) is str else ""
        self.source_url = source_url if type(source_url) is str else ""
        self.source_kind = source_kind if type(source_kind) is str else ""
        self.source_file_name = source_file_name if type(source_file_name) is str else ""
        self.scale = scale if type(scale) is int and scale >= 1 else 1
        self.app = app if type(app) is str else ""
        self.version = version if type(version) is str else ""
        self.image_format = image_format if type(image_format) is str else "png"
        self.description = description if type(description) is str else ""
        self.tags = list(tags) if type(tags) in (list, tuple) else []
        for tag in self.tags:
            if type(tag) is not str:
                raise SpritesheetError(
                    "Tags must be strings, got %r." % (tag,),
                    code="bad_metadata",
                )
        self.frame_names = None
        if frame_names is not None:
            if type(frame_names) not in (list, tuple):
                raise SpritesheetError(
                    "frame_names must be a list, got %r." % (frame_names,),
                    code="bad_metadata",
                )
            if len(frame_names) != cols * rows:
                raise SpritesheetError(
                    "frame_names must have one name per frame, got %d for %d frames."
                    % (len(frame_names), cols * rows),
                    code="bad_metadata",
                )
            self.frame_names = [str(n) for n in frame_names]
        self.frame_tags = None
        if frame_tags is not None:
            if type(frame_tags) not in (list, tuple):
                raise SpritesheetError(
                    "frame_tags must be a list, got %r." % (frame_tags,),
                    code="bad_metadata",
                )
            if len(frame_tags) != cols * rows:
                raise SpritesheetError(
                    "frame_tags must have one tag per frame, got %d for %d frames."
                    % (len(frame_tags), cols * rows),
                    code="bad_metadata",
                )
            self.frame_tags = [str(n) if n is not None else "" for n in frame_tags]
        self.frame_durations = None
        if frame_durations is not None:
            if type(frame_durations) not in (list, tuple):
                raise SpritesheetError(
                    "frame_durations must be a list, got %r." % (frame_durations,),
                    code="bad_metadata",
                )
            if len(frame_durations) != cols * rows:
                raise SpritesheetError(
                    "frame_durations must have one ms value per frame, got %d for %d frames."
                    % (len(frame_durations), cols * rows),
                    code="bad_metadata",
                )
            self.frame_durations = [
                _require_positive_int(d, "frame_duration_ms") for d in frame_durations
            ]
        self._animations = {}
        self._frame_cache = {}
        for name, spec in _normalize_animations(animations).items():
            self.define_animation(
                name, spec["frames"], spec["fps"],
                spec["loop"], spec["pingpong"],
                durations=spec["durations"],
                duration_ms=spec["duration_ms"],
                tag=spec["tag"],
                direction=spec["direction"],
                repeat=spec["repeat"],
            )

    @property
    def frame_count(self):
        return self.cols * self.rows

    @property
    def animation_names(self):
        return list(self._animations.keys())

    def frame_rect(self, index):
        index = _require_int(index, "frame index")
        if index < 0 or index >= self.frame_count:
            raise SpritesheetError(
                "Frame index %d is out of range for %d frames."
                % (index, self.frame_count),
                code="bad_frame",
            )
        row = index // self.cols
        col = index % self.cols
        x = self.origin_x + self.margin + col * (self.frame_width + self.spacing)
        y = self.origin_y + self.margin + row * (self.frame_height + self.spacing)
        return (x, y, self.frame_width, self.frame_height)

    def frame_index(self, row, col):
        row = _require_int(row, "row")
        col = _require_int(col, "col")
        if row < 0 or row >= self.rows or col < 0 or col >= self.cols:
            raise SpritesheetError(
                "Row %d col %d is outside the %dx%d grid."
                % (row, col, self.cols, self.rows),
                code="bad_frame",
            )
        return row * self.cols + col

    def row_frames(self, row):
        row = _require_int(row, "row")
        if row < 0 or row >= self.rows:
            raise SpritesheetError(
                "Row %d is outside 0 to %d." % (row, self.rows - 1),
                code="bad_frame",
            )
        return [row * self.cols + col for col in range(self.cols)]

    def define_animation(self, name, frames, fps, loop, pingpong,
                         durations=None, duration_ms=None, tag=None,
                         direction="forward", repeat=None):
        spec = _normalize_animations({name: {
            "frames": frames, "fps": fps, "loop": loop, "pingpong": pingpong,
            "durations": durations, "duration_ms": duration_ms, "tag": tag,
            "direction": direction, "repeat": repeat,
        }})[name]
        for frame in spec["frames"]:
            if frame < 0 or frame >= self.frame_count:
                raise SpritesheetError(
                    "Animation %r uses frame %d, but the sheet has %d frames."
                    % (name, frame, self.frame_count),
                    code="bad_frame",
                )
        animation = Animation(
            spec["name"], spec["frames"], spec["fps"],
            spec["loop"], spec["pingpong"],
            durations=spec["durations"],
            duration_ms=spec["duration_ms"],
            tag=spec["tag"],
            direction=spec["direction"],
            repeat=spec["repeat"],
        )
        self._animations[name] = animation
        return animation

    def has_animation(self, name):
        return name in self._animations

    def get_animation(self, name):
        if name not in self._animations:
            known = ", ".join(self.animation_names) or "none"
            raise SpritesheetError(
                "Unknown animation %r. Known animations: %s." % (name, known),
                code="unknown_animation",
            )
        return self._animations[name]

    def frame_data_url(self, index):
        index = _require_int(index, "frame index")
        if index in self._frame_cache:
            return self._frame_cache[index]
        x, y, width, height = self.frame_rect(index)
        canvas = DOCUMENT.createElement("canvas")
        canvas.setAttribute("width", str(width))
        canvas.setAttribute("height", str(height))
        ctx = canvas.getContext("2d")
        raw = getattr(self._image, 'elt', self._image)
        ctx.drawImage(raw, x, y, width, height, 0, 0, width, height)
        if self.transparent_color is not None:
            image_data = ctx.getImageData(0, 0, width, height)
            data = image_data.data
            tr, tg, tb = self.transparent_color[:3]
            tol = self.transparent_tolerance
            total = data.length
            i = 0
            while i < total:
                if (abs(data[i] - tr) <= tol
                        and abs(data[i + 1] - tg) <= tol
                        and abs(data[i + 2] - tb) <= tol):
                    data[i + 3] = 0
                i += 4
            ctx.putImageData(image_data, 0, 0)
        try:
            url = canvas.toDataURL("image/png")
        except Exception as exc:
            raise SpritesheetError(
                "Could not export frame %d. The image is tainted by CORS. "
                "Serve it from the same origin or add CORS headers. %s"
                % (index, exc),
                code="tainted",
            )
        self._frame_cache[index] = url
        return url

    def to_dict(self):
        animations = {}
        for name in self.animation_names:
            animations[name] = self._animations[name].to_dict()
        out = {
            "name": self.name,
            "source_url": self.source_url,
            "source_kind": self.source_kind,
            "source_file_name": self.source_file_name,
            "sheetWidth": self.sheet_width,
            "sheetHeight": self.sheet_height,
            "cols": self.cols,
            "rows": self.rows,
            "frameWidth": self.frame_width,
            "frameHeight": self.frame_height,
            "margin": self.margin,
            "spacing": self.spacing,
            "originX": self.origin_x,
            "originY": self.origin_y,
            "frameMode": self.frame_mode,
            "transparentMode": self.transparent_mode,
            "transparentColor": self.transparent_color,
            "transparentTolerance": self.transparent_tolerance,
            "scale": self.scale,
            "app": self.app,
            "version": self.version,
            "image_format": self.image_format,
            "description": self.description,
            "tags": list(self.tags),
            "animations": animations,
        }
        if self.frame_names is not None:
            out["frame_names"] = list(self.frame_names)
        if self.frame_tags is not None:
            out["frame_tags"] = list(self.frame_tags)
        if self.frame_durations is not None:
            out["frame_durations"] = list(self.frame_durations)
        return out

    @property
    def metadata(self):
        return self.to_dict()

    def frame_metadata(self, index):
        x, y, w, h = self.frame_rect(index)
        row = index // self.cols
        col = index % self.cols
        return {
            "index": index,
            "row": row,
            "col": col,
            "x": x,
            "y": y,
            "width": w,
            "height": h,
            "name": self.frame_names[index] if self.frame_names is not None else str(index),
            "tag": self.frame_tags[index] if self.frame_tags is not None else "",
            "duration_ms": self.frame_durations[index] if self.frame_durations is not None else None,
        }

    def animation_metadata(self, name):
        return self.get_animation(name).metadata()

    @classmethod
    def from_dict(cls, data, image=None, url=None, data_url=None, blob=None):
        _require_dict(data, "spritesheet metadata")
        _validate_no_unknown(
            data,
            ("name", "source_url", "source_kind", "source_file_name",
             "sheetWidth", "sheetHeight", "cols", "rows", "frameWidth",
             "frameHeight", "margin", "spacing", "originX", "originY",
             "frameMode", "transparentMode", "transparentColor",
             "transparentTolerance", "scale", "app", "version",
             "image_format", "description", "tags", "animations",
             "frame_names", "frame_tags", "frame_durations"),
            "spritesheet metadata",
        )
        for key in ("cols", "rows", "frameWidth", "frameHeight", "margin",
                    "spacing", "originX", "originY", "animations"):
            if key not in data:
                raise SpritesheetError(
                    "Spritesheet metadata is missing %r." % (key,),
                    code="bad_metadata",
                )
        # from_dict is sync metadata only when image is already loaded.
        # For URL/blob loading, use from_url/from_blob/from_data_url with
        # the same dict keys. This keeps one metadata shape.
        if image is None:
            raise SpritesheetError(
                "from_dict needs a loaded image. Use from_url, from_blob, or from_data_url with the same metadata dict.",
                code="bad_metadata",
            )
        sheet_w = data.get("sheetWidth")
        sheet_h = data.get("sheetHeight")
        if sheet_w is not None:
            sheet_w = _require_positive_int(sheet_w, "sheetWidth")
        if sheet_h is not None:
            sheet_h = _require_positive_int(sheet_h, "sheetHeight")
        return cls(
            image,
            sheet_width=sheet_w if sheet_w is not None else image.naturalWidth,
            sheet_height=sheet_h if sheet_h is not None else image.naturalHeight,
            cols=data["cols"], rows=data["rows"],
            frame_width=data["frameWidth"], frame_height=data["frameHeight"],
            margin=data["margin"], spacing=data["spacing"],
            origin_x=data["originX"], origin_y=data["originY"],
            animations=data["animations"],
            transparent_color=data.get("transparentColor"),
            transparent_tolerance=data.get("transparentTolerance", 0),
            name=data.get("name"), source_url=data.get("source_url"),
            source_kind=data.get("source_kind"),
            source_file_name=data.get("source_file_name"),
            frame_mode=data.get("frameMode"),
            transparent_mode=data.get("transparentMode"),
            scale=data.get("scale"),
            frame_names=data.get("frame_names"),
            frame_tags=data.get("frame_tags"),
            frame_durations=data.get("frame_durations"),
            app=data.get("app"), version=data.get("version"),
            image_format=data.get("image_format"),
            description=data.get("description"), tags=data.get("tags"),
        )

    @classmethod
    def from_json(cls, text, image=None):
        if type(text) is not str or text.strip() == "":
            raise SpritesheetError(
                "from_json needs a non empty JSON string.",
                code="bad_metadata",
            )
        try:
            import json as _json
            data = _json.loads(text)
        except Exception as exc:
            raise SpritesheetError(
                "Could not parse spritesheet JSON. %s" % (exc,),
                code="bad_metadata",
            )
        _require_dict(data, "spritesheet JSON")
        # Aseprite: {"meta": {...}, "frames": [...]}
        if "meta" in data and "frames" in data:
            return cls._parse_aseprite_json(data)
        # TexturePacker: {"frames": {"name": {"frame": {...}}}, "meta": {...}}
        frames_dict = data.get("frames")
        if type(frames_dict) is dict and len(frames_dict) > 0:
            first_frame = list(frames_dict.values())[0]
            if type(first_frame) is dict and "frame" in first_frame:
                return cls._parse_texturepacker_json(data)
        # Piskel: {"piskel": {...}}
        if "piskel" in data:
            return cls._parse_piskel_json(data)
        # Generic SCS: {"cols": ..., "animations": ...}
        if "cols" in data and "animations" in data:
            if image is not None:
                return cls.from_dict(data, image=image)
            return data
        raise SpritesheetError(
            "Unknown spritesheet JSON. Expected SCS, Aseprite, TexturePacker, or Piskel format.",
            code="bad_metadata",
        )

    @classmethod
    def _parse_aseprite_json(cls, data):
        meta = data.get("meta") or {}
        frames = data.get("frames") or []
        if type(frames) is dict:
            frames = list(frames.values())
        if len(frames) == 0:
            raise SpritesheetError("Aseprite JSON has no frames.", code="bad_metadata")
        # Aseprite frames: each has frame {x,y,w,h}, duration, filename
        frame_names = []
        frame_durations = []
        rects = []
        for f in frames:
            fr = f.get("frame") or {}
            frame_names.append(str(f.get("filename") or len(frame_names)))
            frame_durations.append(_require_positive_int(f.get("duration", 100), "Aseprite frame duration"))
            rects.append((fr.get("x", 0), fr.get("y", 0), fr.get("w", 0), fr.get("h", 0)))
        # Aseprite frameTags become animations
        animations = {}
        tags = meta.get("frameTags") or []
        if len(tags) == 0:
            animations["default"] = {
                "frames": list(range(len(frames))),
                "fps": 12, "loop": True, "pingpong": False,
                "durations": frame_durations,
            }
        else:
            for tag in tags:
                frm = tag.get("from", 0)
                to = tag.get("to", len(frames) - 1)
                direction = str(tag.get("direction", "forward")).lower()
                animations[str(tag.get("name") or "default")] = {
                    "frames": list(range(frm, to + 1)),
                    "fps": 12, "loop": True,
                    "pingpong": direction == "pingpong",
                    "direction": direction if direction in ("forward", "reverse", "pingpong") else "forward",
                    "durations": frame_durations[frm:to + 1],
                    "tag": str(tag.get("name") or ""),
                }
        size = meta.get("size") or {}
        return {
            "name": str(meta.get("image") or ""),
            "app": str(meta.get("app") or "Aseprite"),
            "version": str(meta.get("version") or ""),
            "image_format": str(meta.get("format") or "png"),
            "sheetWidth": size.get("w"), "sheetHeight": size.get("h"),
            "frame_names": frame_names,
            "frame_durations": frame_durations,
            "animations": animations,
            "_aseprite_rects": rects,
            "_aseprite_meta": meta,
        }

    @classmethod
    def _parse_texturepacker_json(cls, data):
        frames = data.get("frames") or {}
        meta = data.get("meta") or {}
        names = list(frames.keys())
        if len(names) == 0:
            raise SpritesheetError("TexturePacker JSON has no frames.", code="bad_metadata")
        animations = {"default": {"frames": list(range(len(names))), "fps": 12, "loop": True, "pingpong": False}}
        return {
            "name": str(meta.get("image") or ""),
            "app": str(meta.get("app") or "TexturePacker"),
            "version": str(meta.get("version") or ""),
            "image_format": str(meta.get("format") or "png"),
            "frame_names": names,
            "animations": animations,
            "_texturepacker_frames": frames,
            "_texturepacker_meta": meta,
        }

    @classmethod
    def _parse_piskel_json(cls, data):
        piskel = data.get("piskel") or {}
        return {
            "name": str(piskel.get("name") or ""),
            "description": str(piskel.get("description") or ""),
            "app": "Piskel",
            "version": str(piskel.get("version") or ""),
            "fps": piskel.get("fps"),
            "animations": {"default": {"frames": [], "fps": 12, "loop": True, "pingpong": False}},
            "_piskel": piskel,
        }

    @classmethod
    async def _from_image(cls, image, cols, rows, frame_width, frame_height,
                          margin, spacing, origin_x, origin_y, animations,
                          transparent_color, transparent_tolerance,
                          name=None, source_url=None, source_kind=None,
                          source_file_name=None, frame_mode=None,
                          transparent_mode=None, scale=None,
                          frame_names=None, frame_tags=None,
                          frame_durations=None, app=None, version=None,
                          image_format=None, description=None, tags=None):
        width, height = _image_size(image)
        sheet = cls(
            image, sheet_width=width, sheet_height=height,
            cols=cols, rows=rows, frame_width=frame_width,
            frame_height=frame_height, margin=margin, spacing=spacing,
            origin_x=origin_x, origin_y=origin_y, animations=animations,
            transparent_color=transparent_color,
            transparent_tolerance=transparent_tolerance,
            name=name, source_url=source_url, source_kind=source_kind,
            source_file_name=source_file_name, frame_mode=frame_mode,
            transparent_mode=transparent_mode, scale=scale,
            frame_names=frame_names, frame_tags=frame_tags,
            frame_durations=frame_durations, app=app, version=version,
            image_format=image_format, description=description, tags=tags,
        )
        # Eager slicing: build the metadata object AND slice every
        # frame now. Lazy slicing hid the real failure: the image
        # bytes arrived (200) but canvas export failed, and the
        # app had already claimed the sheet was loaded. If any
        # frame cannot be exported, from_url raises here, with
        # that frame index, and loads nothing. No partial sheet.
        for index in range(sheet.frame_count):
            sheet.frame_data_url(index)
        return sheet

    @classmethod
    async def from_url(cls, url, cols, rows, frame_width, frame_height,
                       margin, spacing, origin_x, origin_y, animations,
                       transparent_color, transparent_tolerance,
                       name=None, source_url=None, source_kind=None,
                       source_file_name=None, frame_mode=None,
                       transparent_mode=None, scale=None,
                       frame_names=None, frame_tags=None,
                       frame_durations=None, app=None, version=None,
                       image_format=None, description=None, tags=None):
        if type(url) is not str or url == "":
            raise SpritesheetError(
                "from_url needs a non empty URL string, got %r." % (url,),
                code="bad_metadata",
            )
        try:
            image = await _load_image(url, _cross_origin_for_url(url))
        except Exception as exc:
            raise SpritesheetError(
                "Could not load image from %r. Check the URL and CORS headers. %s"
                % (url, exc),
                code="load_failed",
            )
        return await cls._from_image(
            image, cols, rows, frame_width, frame_height, margin, spacing,
            origin_x, origin_y, animations,
            transparent_color, transparent_tolerance,
            name=name, source_url=source_url if source_url is not None else url,
            source_kind=source_kind if source_kind is not None else "url",
            source_file_name=source_file_name, frame_mode=frame_mode,
            transparent_mode=transparent_mode, scale=scale,
            frame_names=frame_names, frame_tags=frame_tags,
            frame_durations=frame_durations, app=app, version=version,
            image_format=image_format, description=description, tags=tags,
        )

    @classmethod
    async def from_data_url(cls, data_url, cols, rows, frame_width,
                            frame_height, margin, spacing, origin_x,
                            origin_y, animations, transparent_color,
                            transparent_tolerance,
                            name=None, source_url=None, source_kind=None,
                            source_file_name=None, frame_mode=None,
                            transparent_mode=None, scale=None,
                            frame_names=None, frame_tags=None,
                            frame_durations=None, app=None, version=None,
                            image_format=None, description=None, tags=None):
        if type(data_url) is not str or not data_url.startswith("data:image"):
            raise SpritesheetError(
                "from_data_url needs a data:image URL, got %r." % (data_url,),
                code="bad_metadata",
            )
        try:
            image = await _load_image(data_url, None)
        except Exception as exc:
            raise SpritesheetError(
                "Could not load image from data URL. %s" % (exc,),
                code="load_failed",
            )
        return await cls._from_image(
            image, cols, rows, frame_width, frame_height, margin, spacing,
            origin_x, origin_y, animations,
            transparent_color, transparent_tolerance,
            name=name, source_url=source_url, source_kind=source_kind if source_kind is not None else "data_url",
            source_file_name=source_file_name, frame_mode=frame_mode,
            transparent_mode=transparent_mode, scale=scale,
            frame_names=frame_names, frame_tags=frame_tags,
            frame_durations=frame_durations, app=app, version=version,
            image_format=image_format, description=description, tags=tags,
        )

    @classmethod
    async def from_blob(cls, blob, cols, rows, frame_width, frame_height,
                        margin, spacing, origin_x, origin_y, animations,
                        transparent_color, transparent_tolerance,
                        name=None, source_url=None, source_kind=None,
                        source_file_name=None, frame_mode=None,
                        transparent_mode=None, scale=None,
                        frame_names=None, frame_tags=None,
                        frame_durations=None, app=None, version=None,
                        image_format=None, description=None, tags=None):
        if blob is None:
            raise SpritesheetError(
                "from_blob needs a Blob or File.", code="bad_metadata"
            )
        object_url = WINDOW.URL.createObjectURL(blob)
        try:
            image = await _load_image(object_url, None)
        except Exception as exc:
            raise SpritesheetError(
                "Could not load image from Blob. %s" % (exc,),
                code="load_failed",
            )
        finally:
            WINDOW.URL.revokeObjectURL(object_url)
        return await cls._from_image(
            image, cols, rows, frame_width, frame_height, margin, spacing,
            origin_x, origin_y, animations,
            transparent_color, transparent_tolerance,
            name=name, source_url=source_url, source_kind=source_kind if source_kind is not None else "blob",
            source_file_name=source_file_name, frame_mode=frame_mode,
            transparent_mode=transparent_mode, scale=scale,
            frame_names=frame_names, frame_tags=frame_tags,
            frame_durations=frame_durations, app=app, version=version,
            image_format=image_format, description=description, tags=tags,
        )

    @classmethod
    async def from_file(cls, file, cols, rows, frame_width, frame_height,
                        margin, spacing, origin_x, origin_y, animations,
                        transparent_color, transparent_tolerance,
                        name=None, source_url=None, source_kind=None,
                        source_file_name=None, frame_mode=None,
                        transparent_mode=None, scale=None,
                        frame_names=None, frame_tags=None,
                        frame_durations=None, app=None, version=None,
                        image_format=None, description=None, tags=None):
        try:
            file_name = str(file.name)
        except Exception:
            file_name = None
        return await cls.from_blob(
            file, cols, rows, frame_width, frame_height, margin, spacing,
            origin_x, origin_y, animations,
            transparent_color, transparent_tolerance,
            name=name, source_url=source_url,
            source_kind=source_kind if source_kind is not None else "file",
            source_file_name=source_file_name if source_file_name is not None else file_name,
            frame_mode=frame_mode, transparent_mode=transparent_mode, scale=scale,
            frame_names=frame_names, frame_tags=frame_tags,
            frame_durations=frame_durations, app=app, version=version,
            image_format=image_format, description=description, tags=tags,
        )


async def load_spritesheet(url, cols, rows, frame_width, frame_height,
                           margin, spacing, origin_x, origin_y, animations,
                           transparent_color, transparent_tolerance,
                           name=None, source_url=None, source_kind=None,
                           source_file_name=None, frame_mode=None,
                           transparent_mode=None, scale=None,
                           frame_names=None, frame_tags=None,
                           frame_durations=None, app=None, version=None,
                           image_format=None, description=None, tags=None):
    """Load a sheet from a URL. Same arguments as Spritesheet.from_url."""
    return await Spritesheet.from_url(
        url, cols, rows, frame_width, frame_height, margin, spacing,
        origin_x, origin_y, animations,
        transparent_color, transparent_tolerance,
        name=name, source_url=source_url, source_kind=source_kind,
        source_file_name=source_file_name, frame_mode=frame_mode,
        transparent_mode=transparent_mode, scale=scale,
        frame_names=frame_names, frame_tags=frame_tags,
        frame_durations=frame_durations, app=app, version=version,
        image_format=image_format, description=description, tags=tags,
    )


class Sprite:
    """Playable state for one sheet. The app owns selection and movement."""

    def __init__(self, sheet, animation_name, steps_per_second):
        if not isinstance(sheet, Spritesheet):
            raise SpritesheetError(
                "Sprite needs a Spritesheet, got %r." % (sheet,),
                code="bad_metadata",
            )
        _require_positive_int(steps_per_second, "steps_per_second")
        self.sheet = sheet
        self.steps_per_second = steps_per_second
        self.tick = 0
        self.playing = True
        self.finished = False
        self.animation_name = None
        self.play(animation_name)

    def play(self, animation_name):
        animation = self.sheet.get_animation(animation_name)
        if self.animation_name != animation.name:
            self.animation_name = animation.name
            self.tick = 0
            self.finished = False
        self.playing = True
        return animation

    def pause(self):
        self.playing = False

    def resume(self):
        self.playing = True

    def reset(self):
        self.tick = 0
        self.finished = False

    def advance(self, steps):
        steps = _require_int(steps, "steps")
        if not self.playing or self.finished:
            return self.current_frame_index
        self.tick += steps
        animation = self.sheet.get_animation(self.animation_name)
        if animation.is_finished_at_tick(self.tick, self.steps_per_second):
            self.finished = True
        return self.current_frame_index

    def jump_to_position(self, position):
        position = _require_int(position, "position")
        animation = self.sheet.get_animation(self.animation_name)
        if position < 0 or position >= animation.frame_count:
            raise SpritesheetError(
                "Position %d is outside animation %r with %d frames."
                % (position, self.animation_name, animation.frame_count),
                code="bad_frame",
            )
        self.tick = (position * self.steps_per_second) // animation.fps
        self.finished = False
        return self.current_frame_index

    def jump_to_frame(self, frame_index):
        frame_index = _require_int(frame_index, "frame_index")
        animation = self.sheet.get_animation(self.animation_name)
        if frame_index not in animation.frames:
            raise SpritesheetError(
                "Frame %d is not in animation %r. Pick a frame from this animation."
                % (frame_index, self.animation_name),
                code="bad_frame",
            )
        position = animation.frames.index(frame_index)
        return self.jump_to_position(position)

    @property
    def current_animation(self):
        return self.sheet.get_animation(self.animation_name)

    @property
    def current_position(self):
        animation = self.sheet.get_animation(self.animation_name)
        return animation.position_index_at_tick(self.tick, self.steps_per_second)

    @property
    def current_frame_index(self):
        animation = self.sheet.get_animation(self.animation_name)
        return animation.frame_index_at_tick(self.tick, self.steps_per_second)

    @property
    def current_frame_data_url(self):
        return self.sheet.frame_data_url(self.current_frame_index)


# View helpers. These are the extension components that draw. They use
# the 2D CMU Graphics API only, and they draw inside the app bounds.
# The app calls these from redrawAll. No DOM is used for drawing.

def draw_sprite(sprite, center_x, center_y, width, height):
    """Draw the current frame of a Sprite with drawImage."""
    if not isinstance(sprite, Sprite):
        raise SpritesheetError(
            "draw_sprite needs a Sprite, got %r." % (sprite,),
            code="bad_metadata",
        )
    _require_positive_int(int(width), "width")
    _require_positive_int(int(height), "height")
    drawImage(sprite.current_frame_data_url, center_x, center_y, width, height, align="center")


def draw_sprite_left_top(sprite, left, top, width, height):
    """Draw a Sprite when the caller has left, top, not center."""
    if not isinstance(sprite, Sprite):
        raise SpritesheetError(
            "draw_sprite_left_top needs a Sprite, got %r." % (sprite,),
            code="bad_metadata",
        )
    _require_positive_int(int(width), "width")
    _require_positive_int(int(height), "height")
    drawImage(sprite.current_frame_data_url, left, top, width, height, align="left-top")


def draw_frame(sheet, index, center_x, center_y, width, height, highlight=False):
    """Draw one sheet frame with drawImage, plus a border when highlighted."""
    if not isinstance(sheet, Spritesheet):
        raise SpritesheetError(
            "draw_frame needs a Spritesheet, got %r." % (sheet,),
            code="bad_metadata",
        )
    _require_positive_int(int(width), "width")
    _require_positive_int(int(height), "height")
    drawImage(sheet.frame_data_url(index), center_x, center_y, width, height, align="center")
    if highlight:
        drawRect(center_x, center_y, width + 4, height + 4,
                 fill=None, border=rgb(255, 215, 94), borderWidth=3)


def draw_frame_label(sheet, index, center_x, center_y):
    """Draw a small frame number label under a frame with drawLabel."""
    _require_int(index, "index")
    drawLabel(str(index), center_x, center_y, fill="white", size=11, bold=True)
