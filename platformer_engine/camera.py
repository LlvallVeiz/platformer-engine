"""Camera as pure math: follow a target with a deadzone, clamp to level.

The camera position (x, y) is the top-left corner of the view rectangle
in tile units. While the target stays inside the deadzone (a rectangle
centred in the view) the camera does not move; once the target pushes
past a deadzone edge the camera shifts just enough to keep it inside.
The view is always clamped so it never shows outside the level (levels
smaller than the view pin the camera to 0 on that axis).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Camera:
    view_w: float = 16.0
    view_h: float = 9.0
    deadzone_w: float = 4.0
    deadzone_h: float = 3.0
    x: float = 0.0
    y: float = 0.0

    def _clamp_axis(self, pos: float, view: float, level_size: float) -> float:
        max_pos = max(0.0, level_size - view)
        return min(max(pos, 0.0), max_pos)

    def follow(self, target_x: float, target_y: float,
               level_w: float, level_h: float) -> tuple[float, float]:
        """Move the camera so (target_x, target_y) — typically the player
        centre — sits inside the deadzone, then clamp to level bounds."""
        dz_left = self.x + (self.view_w - self.deadzone_w) / 2.0
        dz_right = dz_left + self.deadzone_w
        dz_top = self.y + (self.view_h - self.deadzone_h) / 2.0
        dz_bottom = dz_top + self.deadzone_h

        if target_x < dz_left:
            self.x -= dz_left - target_x
        elif target_x > dz_right:
            self.x += target_x - dz_right
        if target_y < dz_top:
            self.y -= dz_top - target_y
        elif target_y > dz_bottom:
            self.y += target_y - dz_bottom

        self.x = self._clamp_axis(self.x, self.view_w, level_w)
        self.y = self._clamp_axis(self.y, self.view_h, level_h)
        return (self.x, self.y)

    def world_to_screen(self, wx: float, wy: float) -> tuple[float, float]:
        return (wx - self.x, wy - self.y)
