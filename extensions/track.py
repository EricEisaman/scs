"""Fixed Bloon path for tower defense.

App agnostic. Owns no rendering, no audio, no bloons. The app
decides when to spawn a bloon and how fast it moves. This extension
decides where a distance along the path is, what angle the path has
there, and whether a tower spot is on the path.
"""

import math

class TrackError(Exception):
    def __init__(self, message, code="track_error"):
        super().__init__(message)
        self.message = message
        self.code = code

def _require_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TrackError(name + " must be a number, got %r." % (value,), code="bad_metadata")
    return value

def _require_point(value, name):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise TrackError(name + " must be a point of 2 numbers.", code="bad_metadata")
    return (float(_require_number(value[0], name + "[0]")), float(_require_number(value[1], name + "[1]")))

DEFAULT_WAYPOINTS = [(-50.0, 150.0), (900.0, 150.0), (900.0, 350.0), (150.0, 350.0), (150.0, 550.0), (1100.0, 550.0)]

class Track:
    def __init__(self, waypoints=None):
        if waypoints is None:
            waypoints = DEFAULT_WAYPOINTS
        if not isinstance(waypoints, (list, tuple)) or len(waypoints) < 2:
            raise TrackError("waypoints must be a list of at least 2 points.", code="bad_metadata")
        self.waypoints = [_require_point(pt, "waypoint") for pt in waypoints]
        self.segment_lengths = []
        self.cumulative = [0.0]
        total = 0.0
        for i in range(len(self.waypoints) - 1):
            x1, y1 = self.waypoints[i]
            x2, y2 = self.waypoints[i + 1]
            length = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)
            if length <= 0:
                raise TrackError("waypoints must not repeat a point.", code="bad_metadata")
            self.segment_lengths.append(length)
            total += length
            self.cumulative.append(total)
        self.total_length = total

    def point_at(self, distance):
        distance = float(_require_number(distance, "distance"))
        if distance <= 0:
            x1, y1 = self.waypoints[0]
            x2, y2 = self.waypoints[1]
            length = self.segment_lengths[0]
            ux = (x2 - x1) / length
            uy = (y2 - y1) / length
            x = x1 + ux * distance
            y = y1 + uy * distance
            angle = math.degrees(math.atan2(uy, ux))
            return (x, y, angle)
        if distance >= self.total_length:
            x1, y1 = self.waypoints[-2]
            x2, y2 = self.waypoints[-1]
            length = self.segment_lengths[-1]
            ux = (x2 - x1) / length
            uy = (y2 - y1) / length
            extra = distance - self.total_length
            x = x2 + ux * extra
            y = y2 + uy * extra
            angle = math.degrees(math.atan2(uy, ux))
            return (x, y, angle)
        for i in range(len(self.segment_lengths)):
            start = self.cumulative[i]
            end = self.cumulative[i + 1]
            if distance >= start and distance <= end:
                x1, y1 = self.waypoints[i]
                x2, y2 = self.waypoints[i + 1]
                length = self.segment_lengths[i]
                frac = (distance - start) / length
                x = x1 + (x2 - x1) * frac
                y = y1 + (y2 - y1) * frac
                angle = math.degrees(math.atan2(y2 - y1, x2 - x1))
                return (x, y, angle)
        x, y = self.waypoints[-1]
        return (x, y, 0.0)

    def angle_at(self, distance):
        _x, _y, angle = self.point_at(distance)
        return angle

    def closest_on_track(self, x, y):
        x = float(_require_number(x, "x"))
        y = float(_require_number(y, "y"))
        best_dist_along = 0.0
        best_perp = 1e18
        best_point = self.waypoints[0]
        for i in range(len(self.waypoints) - 1):
            x1, y1 = self.waypoints[i]
            x2, y2 = self.waypoints[i + 1]
            dx = x2 - x1
            dy = y2 - y1
            length_sq = dx * dx + dy * dy
            frac = ((x - x1) * dx + (y - y1) * dy) / length_sq
            if frac < 0:
                frac = 0.0
            if frac > 1:
                frac = 1.0
            px = x1 + dx * frac
            py = y1 + dy * frac
            perp = math.sqrt((x - px) ** 2 + (y - py) ** 2)
            if perp < best_perp:
                best_perp = perp
                best_dist_along = self.cumulative[i] + frac * self.segment_lengths[i]
                best_point = (px, py)
        return {"distance": best_dist_along, "perp": best_perp, "point": best_point}

    def is_on_track(self, x, y, tolerance=35.0):
        tolerance = float(_require_number(tolerance, "tolerance"))
        info = self.closest_on_track(x, y)
        return info["perp"] <= tolerance

    def to_dict(self):
        return {"waypoints": list(self.waypoints), "total_length": self.total_length, "segment_lengths": list(self.segment_lengths)}
