"""
board_widget.py — Kivy canvas for the connected domino table.

Draws the connected dominoes (real pip dots) from the GameController geometry
(cells + slots), highlights open ends, supports drag-to-pan, zoom, and
tap-an-end-to-play via on_end_tap(pip).
"""

from kivy.uix.widget import Widget
from kivy.graphics import Color, Rectangle, Line, Ellipse
from kivy.metrics import dp


PIP = {
    0: [],
    1: [(0.50, 0.50)],
    2: [(0.30, 0.30), (0.70, 0.70)],
    3: [(0.28, 0.28), (0.50, 0.50), (0.72, 0.72)],
    4: [(0.30, 0.30), (0.70, 0.30), (0.30, 0.70), (0.70, 0.70)],
    5: [(0.30, 0.30), (0.70, 0.30), (0.50, 0.50), (0.30, 0.70), (0.70, 0.70)],
    6: [(0.30, 0.26), (0.30, 0.50), (0.30, 0.74),
        (0.70, 0.26), (0.70, 0.50), (0.70, 0.74)],
}


class BoardWidget(Widget):
    def __init__(self, controller, on_end_tap=None, **kw):
        super().__init__(**kw)
        self.controller = controller
        self.on_end_tap = on_end_tap
        self.zoom = 1.0
        self.offx = 0.0
        self.offy = 0.0
        self.highlight_pips = []
        self._cell_rects = {}
        self._open_cells = set()
        self._cell_size = dp(30)
        self._drag = None
        self.bind(pos=self.redraw, size=self.redraw)

    def set_highlight(self, pips):
        self.highlight_pips = list(pips)
        self.redraw()

    def reset_view(self):
        self.zoom = 1.0
        self.offx = 0.0
        self.offy = 0.0
        self.redraw()

    def zoom_by(self, factor):
        self.zoom = max(0.4, min(3.5, self.zoom * factor))
        self.redraw()

    def redraw(self, *args):
        self.canvas.clear()
        with self.canvas:
            Color(1, 1, 1)
            Rectangle(pos=self.pos, size=self.size)
        cells = self.controller.cells
        if not cells:
            return
        rs = [p[0] for p in cells]
        cs_ = [p[1] for p in cells]
        minr, maxr = min(rs), max(rs)
        minc, maxc = min(cs_), max(cs_)
        rows = maxr - minr + 1
        cols = maxc - minc + 1
        pad = dp(8)
        aw = max(1.0, self.width - 2 * pad)
        ah = max(1.0, self.height - 2 * pad)
        base = min(aw / cols, ah / rows)
        cell = max(dp(14), base * self.zoom)
        self._cell_size = cell
        grid_w = cols * cell
        grid_h = rows * cell
        ox = self.x + (self.width - grid_w) / 2.0 + self.offx
        oy = self.y + (self.height - grid_h) / 2.0 + self.offy

        self._open_cells = {(s[0], s[1]) for s in self.controller.slots.values()}
        hl_cells = set()
        if self.highlight_pips:
            for s in self.controller.slots.values():
                if s[4] in self.highlight_pips:
                    hl_cells.add((s[0], s[1]))

        self._cell_rects = {}
        with self.canvas:
            for (r, c), val in cells.items():
                px = ox + (c - minc) * cell
                py = oy + (r - minr) * cell
                self._cell_rects[(r, c)] = (px, py, cell)
                if (r, c) in hl_cells:
                    Color(0.20, 0.85, 0.20)          # legal target (bright green)
                elif (r, c) in self._open_cells:
                    Color(0.78, 0.97, 0.78)          # open end (pale green)
                else:
                    Color(1, 1, 1)
                Rectangle(pos=(px, py), size=(cell, cell))
                Color(0.25, 0.25, 0.25)
                Line(rectangle=(px, py, cell, cell), width=1.2)
                Color(0, 0, 0)
                rr = max(1.2, cell * 0.06)
                for (fx, fy) in PIP.get(val, []):
                    cx = px + fx * cell
                    cy = py + fy * cell
                    Ellipse(pos=(cx - rr, cy - rr), size=(rr * 2, rr * 2))

    # --- interaction: drag to pan, tap to play ---
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        self._drag = (touch.pos[0], touch.pos[1], self.offx, self.offy)
        return True

    def on_touch_move(self, touch):
        if self._drag is None:
            return False
        dx = touch.pos[0] - self._drag[0]
        dy = touch.pos[1] - self._drag[1]
        if abs(dx) + abs(dy) > dp(6):
            self.offx = self._drag[2] + dx
            self.offy = self._drag[3] + dy
            self.redraw()
        return True

    def on_touch_up(self, touch):
        if self._drag is None:
            return False
        dx = touch.pos[0] - self._drag[0]
        dy = touch.pos[1] - self._drag[1]
        self._drag = None
        if (dx * dx + dy * dy) ** 0.5 < dp(12):
            self._handle_tap(touch.pos)
        return True

    def _handle_tap(self, pos):
        best = None
        bestd = 1e18
        for (r, c), (px, py, cell) in self._cell_rects.items():
            if (r, c) not in self._open_cells:
                continue
            cx = px + cell / 2.0
            cy = py + cell / 2.0
            d = (pos[0] - cx) ** 2 + (pos[1] - cy) ** 2
            if d < bestd:
                bestd = d
                best = (r, c)
        if best is None:
            return
        cell = self._cell_size
        if bestd > (cell * 1.1) ** 2:
            return
        # pip value of the open end(s) at that cell
        vals = [s[4] for s in self.controller.slots.values() if (s[0], s[1]) == best]
        if vals and self.on_end_tap:
            self.on_end_tap(vals[0])
