"""
gui_pro.py — Georgian GUI wired to the REAL engine
(game_state + belief_tracker + decision_engine).

Features:
  - Clickable pip pickers (no typing tiles): click pip A, click pip B -> tile A:B.
  - Recommendations come from the stage engine (Opening heuristic / MCTS / Endgame minimax).
  - Shows ranked alternative moves with estimated win probability.
  - Opponent-start support, new game / new round, block (fish) handling with hand reveal.

Run on PC:      python gui_pro.py
Run on Android: paste into Pydroid 3 and press run (needs the other .py files beside it).
"""

import tkinter as tk
from tkinter import messagebox
import random

from game_state import GameState, Tile, ALL_TILES
from belief_tracker import BeliefTracker
import decision_engine as _de
from decision_engine import DecisionEngine, detect_stage

# Keep the live GUI responsive: fewer MCTS iterations than the CLI default.
_de.MCTS_ITERATIONS = 120


# ---------------------------------------------------------------------------
# Pip picker: click two pip values (0-6) to build one tile.
# ---------------------------------------------------------------------------

def pick_tile_dialog(parent, title="აირჩიე ფილა"):
    result = {"tile": None}
    win = tk.Toplevel(parent)
    win.title(title)
    win.geometry("360x270")
    win.configure(bg="#f0f0f0")
    win.transient(parent)

    first = tk.IntVar(value=-1)
    second = tk.IntVar(value=-1)
    preview = tk.StringVar(value="— : —")

    def update(*_):
        a, b = first.get(), second.get()
        if a >= 0 and b >= 0:
            preview.set(f"{min(a, b)}:{max(a, b)}")

    tk.Label(win, text="აირჩიე პირველი რიცხვი:", bg="#f0f0f0",
             font="Helvetica 10 bold").pack(pady=(10, 2))
    row1 = tk.Frame(win, bg="#f0f0f0"); row1.pack()
    for d in range(7):
        tk.Radiobutton(row1, text=str(d), variable=first, value=d, indicatoron=False,
                       width=4, command=update, bg="#ddeeff", selectcolor="#4a90e2",
                       activebackground="#bbd4ff", font="Helvetica 12 bold").pack(side="left", padx=1)

    tk.Label(win, text="აირჩიე მეორე რიცხვი:", bg="#f0f0f0",
             font="Helvetica 10 bold").pack(pady=(8, 2))
    row2 = tk.Frame(win, bg="#f0f0f0"); row2.pack()
    for d in range(7):
        tk.Radiobutton(row2, text=str(d), variable=second, value=d, indicatoron=False,
                       width=4, command=update, bg="#ddeeff", selectcolor="#4a90e2",
                       activebackground="#bbd4ff", font="Helvetica 12 bold").pack(side="left", padx=1)

    tk.Label(win, textvariable=preview, bg="#ffffcc", font="Helvetica 16 bold").pack(pady=8)

    def ok():
        a, b = first.get(), second.get()
        if a < 0 or b < 0:
            return
        result["tile"] = Tile(a, b)
        win.destroy()

    bf = tk.Frame(win, bg="#f0f0f0"); bf.pack(pady=4)
    tk.Button(bf, text="დადასტურება", command=ok, bg="#ccffcc",
              font="Helvetica 10 bold").pack(side="left", padx=6)
    tk.Button(bf, text="გაუქმება", command=win.destroy, bg="#ffcccc",
              font="Helvetica 10 bold").pack(side="left", padx=6)

    win.grab_set()
    win.wait_window()
    return result["tile"]


# ---------------------------------------------------------------------------
# Hand builder: click pips to add N tiles to a list (for "my 7 tiles" / reveal).
# ---------------------------------------------------------------------------

def build_hand_dialog(parent, count=7, title="შეიყვანე ფილები"):
    result = {"tiles": None}
    win = tk.Toplevel(parent)
    win.title(title)
    win.geometry("400x380")
    win.configure(bg="#f0f0f0")
    win.transient(parent)

    chosen = []
    listvar = tk.StringVar(value="(ცარიელი)")
    preview = tk.StringVar(value="— : —")
    first = tk.IntVar(value=-1)
    second = tk.IntVar(value=-1)
    status = tk.StringVar(value=f"აირჩიე {count} ფილა")

    def refresh_ui():
        listvar.set("   ".join(str(t) for t in chosen) if chosen else "(ცარიელი)")
        a, b = first.get(), second.get()
        preview.set(f"{min(a, b)}:{max(a, b)}" if (a >= 0 and b >= 0) else "— : —")
        status.set(f"არჩეულია {len(chosen)} / {count}")
        start_btn.config(state=("normal" if len(chosen) == count else "disabled"))

    def update_preview(*_):
        refresh_ui()

    def add_tile():
        a, b = first.get(), second.get()
        if a < 0 or b < 0:
            status.set("ჯერ აირჩიე ორივე რიცხვი!")
            return
        if len(chosen) >= count:
            return
        t = Tile(a, b)
        if t in chosen:
            status.set(f"ასეთი ფილა უკვე არჩეულია: {t}")
            return
        chosen.append(t)
        first.set(-1)
        second.set(-1)
        refresh_ui()

    def undo():
        if chosen:
            chosen.pop()
            refresh_ui()

    def start():
        if len(chosen) == count:
            result["tiles"] = list(chosen)
            win.destroy()

    # chosen list display
    tk.Label(win, text="არჩეული ფილები:", bg="#f0f0f0", font="Helvetica 10 bold").pack(pady=(10, 2))
    tk.Label(win, textvariable=listvar, bg="#ffffcc", font="Helvetica 11 bold",
             wraplength=370, justify="left").pack(padx=6, fill="x")

    # pip rows
    tk.Label(win, text="პირველი რიცხვი:", bg="#f0f0f0", font="Helvetica 9").pack(pady=(8, 0))
    r1 = tk.Frame(win, bg="#f0f0f0"); r1.pack()
    for d in range(7):
        tk.Radiobutton(r1, text=str(d), variable=first, value=d, indicatoron=False,
                       width=4, command=update_preview, bg="#ddeeff", selectcolor="#4a90e2",
                       font="Helvetica 11 bold").pack(side="left", padx=1)
    tk.Label(win, text="მეორე რიცხვი:", bg="#f0f0f0", font="Helvetica 9").pack(pady=(6, 0))
    r2 = tk.Frame(win, bg="#f0f0f0"); r2.pack()
    for d in range(7):
        tk.Radiobutton(r2, text=str(d), variable=second, value=d, indicatoron=False,
                       width=4, command=update_preview, bg="#ddeeff", selectcolor="#4a90e2",
                       font="Helvetica 11 bold").pack(side="left", padx=1)

    tk.Label(win, textvariable=preview, bg="#eef", font="Helvetica 14 bold").pack(pady=6)

    bf = tk.Frame(win, bg="#f0f0f0"); bf.pack(pady=2)
    tk.Button(bf, text="➕ დამატება", command=add_tile, bg="#ccffcc",
              font="Helvetica 10 bold").pack(side="left", padx=4)
    tk.Button(bf, text="↩ უკან", command=undo, bg="#ffe0b0",
              font="Helvetica 10").pack(side="left", padx=4)
    start_btn = tk.Button(bf, text="✔ დაწყება", command=start, bg="#4a90e2", fg="white",
                          font="Helvetica 10 bold")
    start_btn.pack(side="left", padx=4)

    tk.Label(win, textvariable=status, bg="#f0f0f0", fg="#333",
             font="Helvetica 9").pack(pady=4)
    refresh_ui()

    win.grab_set()
    win.wait_window()
    return result["tiles"]


# ---------------------------------------------------------------------------
# Main GUI
# ---------------------------------------------------------------------------

class DominoProGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("დომინოს მრჩეველი PRO — საუკეთესო სვლა")
        self.root.geometry("480x820")
        self.root.configure(bg="#f0f0f0")

        self.match_target = 150
        self.gs = GameState(match_target=self.match_target)
        self.engine = DecisionEngine(match_target=self.match_target)
        self.belief = None
        self._suggest_leader = "me"
        self._pass_streak = 0
        self._rec_cache = None
        self.cells = {}   # connected-table geometry: (row,col) -> pip
        self.slots = {}   # engine_end_id -> (row,col,dr,dc,value)

        self._build_widgets()
        self.refresh()

    def _build_widgets(self):
        # Score / status
        self.score_var = tk.StringVar()
        tk.Label(self.root, textvariable=self.score_var, bg="#222", fg="#0f0",
                 font="Helvetica 12 bold").pack(fill="x", pady=2)
        self.status_var = tk.StringVar()
        tk.Label(self.root, textvariable=self.status_var, bg="#f0f0f0",
                 font="Helvetica 9").pack(fill="x", pady=1)

        # Board canvas
        self.canvas = tk.Canvas(self.root, width=460, height=270, bg="#ffffff",
                                highlightthickness=1, highlightbackground="gray")
        self.canvas.pack(padx=6, pady=4)

        # Recommendation (big yellow)
        self.rec_var = tk.StringVar(value="")
        tk.Label(self.root, textvariable=self.rec_var, bg="#ffffcc", wraplength=420,
                 font="Helvetica 11 bold", justify="left", anchor="w").pack(fill="x", padx=6, pady=2)

        # Alternatives (ranked with win %)
        self.alt_var = tk.StringVar(value="")
        tk.Label(self.root, textvariable=self.alt_var, bg="#fffbe0", wraplength=420,
                 font="Helvetica 8", justify="left", anchor="w").pack(fill="x", padx=6, pady=(0, 2))

        # My hand
        tk.Label(self.root, text="თქვენი ფილები (შეეხეთ სათამაშოდ):", bg="#f0f0f0",
                 font="Helvetica 9 bold").pack(anchor="w", padx=6)
        self.hand_frame = tk.Frame(self.root, bg="#f0f0f0")
        self.hand_frame.pack(fill="x", padx=6, pady=2)

        # Opponent action buttons
        tk.Label(self.root, text="მოწინააღმდეგის სვლა:", bg="#f0f0f0",
                 font="Helvetica 9 bold").pack(anchor="w", padx=6, pady=(6, 0))
        of = tk.Frame(self.root, bg="#f0f0f0")
        of.pack(fill="x", padx=6, pady=2)
        self.btn_opp_played = tk.Button(of, text="ითამაშა", command=self._opp_played,
                                        bg="#ffcccc", font="Helvetica 9")
        self.btn_opp_played.pack(side="left", padx=2)
        self.btn_opp_drew = tk.Button(of, text="აიღო", command=self._opp_drew,
                                      bg="#ffcccc", font="Helvetica 9")
        self.btn_opp_drew.pack(side="left", padx=2)
        self.btn_opp_passed = tk.Button(of, text="გაატარა", command=self._opp_passed,
                                        bg="#ffcccc", font="Helvetica 9")
        self.btn_opp_passed.pack(side="left", padx=2)

        # Bottom controls
        b1 = tk.Frame(self.root, bg="#f0f0f0")
        b1.pack(fill="x", padx=6, pady=(6, 1))
        tk.Button(b1, text="🆕 ახალი თამაში", command=self._new_game, bg="#ffd9a0",
                  font="Helvetica 9 bold").pack(side="left", padx=2)
        tk.Button(b1, text="ახალი რაუნდი", command=self._new_round, bg="#ccccff",
                  font="Helvetica 9").pack(side="left", padx=2)
        b2 = tk.Frame(self.root, bg="#f0f0f0")
        b2.pack(fill="x", padx=6, pady=(0, 4))
        self.btn_me_drew = tk.Button(b2, text="მე ავიღე", command=self._me_drew,
                                     bg="#ccffcc", font="Helvetica 9")
        self.btn_me_drew.pack(side="left", padx=2)
        self.btn_me_pass = tk.Button(b2, text="მე ვაგდებ", command=self._me_pass,
                                     bg="#ccffcc", font="Helvetica 9")
        self.btn_me_pass.pack(side="left", padx=2)

        # Log
        self.log_text = tk.Text(self.root, height=6, width=60, font="Courier 10")
        self.log_text.pack(fill="both", expand=True, padx=6, pady=4)
        self._log("მოგესალმებით! დააჭირეთ '🆕 ახალი თამაში' დასაწყებად.")

    def _log(self, msg):
        self.log_text.config(state="normal")
        self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------

    def refresh(self):
        gs = self.gs
        self.score_var.set(f"მატჩი   მე {gs.my_score}  |  მოწინააღმდეგე {gs.opp_score}"
                           f"   (სამიზნე {gs.match_target})")
        turn = "თქვენი სვლაა" if gs.current_player == "me" else "მოწინააღმდეგის სვლა"
        self.status_var.set(f"რაუნდი {gs.round_number}  |  {turn}  |  "
                            f"ღია პიპები: {gs.open_end_values()}  |  საცავი: {gs.drawable_count()}")
        self._draw_board()
        self._draw_hand()
        self._update_turn_buttons()
        self._show_recommendation()

    def _update_turn_buttons(self):
        gs = self.gs
        my_turn = (gs.current_player == "me" and not gs.round_over)
        opp_turn = (gs.current_player == "opp" and not gs.round_over)
        for b in (self.btn_opp_played, self.btn_opp_drew, self.btn_opp_passed):
            b.config(state=("normal" if opp_turn else "disabled"))
        for b in (self.btn_me_drew, self.btn_me_pass):
            b.config(state=("normal" if my_turn else "disabled"))

    # standard domino pip positions (fractions of a square)
    _PIP_POS = {
        0: [],
        1: [(0.50, 0.50)],
        2: [(0.30, 0.30), (0.70, 0.70)],
        3: [(0.28, 0.28), (0.50, 0.50), (0.72, 0.72)],
        4: [(0.30, 0.30), (0.70, 0.30), (0.30, 0.70), (0.70, 0.70)],
        5: [(0.30, 0.30), (0.70, 0.30), (0.50, 0.50), (0.30, 0.70), (0.70, 0.70)],
        6: [(0.30, 0.26), (0.30, 0.50), (0.30, 0.74),
            (0.70, 0.26), (0.70, 0.50), (0.70, 0.74)],
    }

    def _draw_square(self, x, y, size, value, fill="white", outline="black"):
        c = self.canvas
        c.create_rectangle(x, y, x + size, y + size, fill=fill, outline=outline, width=1)
        r = size * 0.085
        for (fx, fy) in self._PIP_POS.get(value, []):
            cx = x + fx * size
            cy = y + fy * size
            c.create_oval(cx - r, cy - r, cx + r, cy + r, fill="black", outline="")

    def _draw_domino(self, x, y, sq, a, b, outline="black"):
        self._draw_square(x, y, sq, a, fill="white", outline=outline)
        self._draw_square(x + sq, y, sq, b, fill="white", outline=outline)
        self.canvas.create_line(x + sq, y, x + sq, y + sq, fill=outline, width=2)

    def _draw_board(self):
        c = self.canvas
        c.delete("all")
        gs = self.gs
        W, H = 460, 270
        c.create_text(8, 11, anchor="w",
                      text=f"სუფრა — ფილები: {len(gs.played_tiles)}",
                      font="Helvetica 9 bold", fill="#333")

        cells = self.cells
        if not cells:
            c.create_text(W // 2, 100, text="(ცარიელი სუფრა — ჯერ არაფერი დევს)",
                          fill="gray", font="Helvetica 10")
        else:
            rs = [p[0] for p in cells]
            cs_ = [p[1] for p in cells]
            minr, maxr = min(rs), max(rs)
            minc, maxc = min(cs_), max(cs_)
            rows = maxr - minr + 1
            cols = maxc - minc + 1
            area_top = 20
            area_bottom = H - 52
            avail_h = area_bottom - area_top
            avail_w = W - 16
            size = min(34, avail_w // max(cols, 1), avail_h // max(rows, 1))
            size = max(size, 9)
            grid_w = cols * size
            grid_h = rows * size
            ox = (W - grid_w) // 2
            oy = area_top + max(0, (avail_h - grid_h) // 2)
            open_cells = {(s[0], s[1]) for s in self.slots.values()}
            for (r, cc), val in cells.items():
                px = ox + (cc - minc) * size
                py = oy + (r - minr) * size
                fill = "#d4f8d4" if (r, cc) in open_cells else "white"
                self._draw_square(px, py, size, val, fill=fill, outline="#333")

        # open-ends strip
        c.create_line(0, H - 46, W, H - 46, fill="#cccccc")
        c.create_text(8, H - 32, anchor="w", text="ღია ბოლოები:", font="Helvetica 9 bold",
                      fill="#1a6b1a")
        sx = 158
        if not gs.open_ends:
            c.create_text(sx, H - 32, anchor="w", text="—", font="Helvetica 10", fill="gray")
        for e in gs.open_ends:
            if sx + 26 > W - 6:
                break
            self._draw_square(sx, H - 45, 26, e.value, fill="#d4f8d4", outline="#1a8b1a")
            sx += 30

    # ----- connected-table geometry (cells on an integer grid) -----

    def _reset_geometry(self):
        self.cells = {}   # (row, col) -> pip value
        self.slots = {}   # engine_end_id -> (row, col, dr, dc, value)

    def _engine_end_value(self, eid):
        for e in self.gs.open_ends:
            if e.end_id == eid:
                return e.value
        return None

    def _apply_and_geom(self, tile, end_id, player):
        gs = self.gs
        board_empty = not gs.open_ends
        before = {e.end_id for e in gs.open_ends}
        gs.play_tile(tile, end_id, player)
        new_ids = [e.end_id for e in gs.open_ends if e.end_id not in before]
        if board_empty:
            self._geom_first(tile, new_ids)
        else:
            self._geom_connect(tile, end_id, new_ids)

    def _geom_first(self, tile, new_ids):
        self.cells = {}
        self.slots = {}
        if tile.is_double:
            v = tile.left
            self.cells[(0, 0)] = v
            self.cells[(0, 1)] = v
            dirs = [(0, 0, -1, 0), (0, 1, 1, 0), (0, 0, 0, -1), (0, 1, 0, 1)]
            for i, eid in enumerate(new_ids):
                r, cc, dr, dc = dirs[i] if i < len(dirs) else dirs[-1]
                self.slots[eid] = (r, cc, dr, dc, v)
        else:
            a, b = tile.left, tile.right
            self.cells[(0, 0)] = a
            self.cells[(0, 1)] = b
            val_slot = {a: (0, 0, 0, -1, a), b: (0, 1, 0, 1, b)}
            for eid in new_ids:
                val = self._engine_end_value(eid)
                self.slots[eid] = val_slot.get(val, (0, 1, 0, 1, b))

    def _geom_connect(self, tile, used_eid, new_ids):
        slot = self.slots.pop(used_eid, None)
        if slot is None:
            return
        r, cc, dr, dc, v = slot
        if tile.is_double:
            near = (r + dr, cc + dc)
            far = (r + 2 * dr, cc + 2 * dc)
            self.cells[near] = v
            self.cells[far] = v
            perp = (-dc, dr)
            dirs = [(far[0], far[1], dr, dc),
                    (near[0], near[1], perp[0], perp[1]),
                    (near[0], near[1], -perp[0], -perp[1]),
                    (far[0], far[1], dr, dc)]
            for i, eid in enumerate(new_ids):
                ds = dirs[i] if i < len(dirs) else dirs[-1]
                self.slots[eid] = ds + (v,)
        else:
            other = tile.right if tile.left == v else tile.left
            near = (r + dr, cc + dc)
            far = (r + 2 * dr, cc + 2 * dc)
            self.cells[near] = v
            self.cells[far] = other
            for eid in new_ids:
                self.slots[eid] = (far[0], far[1], dr, dc, other)

    def _draw_hand(self):
        for w in self.hand_frame.winfo_children():
            w.destroy()
        gs = self.gs
        active = (gs.current_player == "me" and not gs.round_over)
        for tile in gs.my_hand:
            tk.Button(self.hand_frame, text=str(tile), width=4,
                      command=lambda t=tile: self._click_tile(t),
                      bg="#99ff99" if active else "#dddddd",
                      state=("normal" if active else "disabled"),
                      font="Helvetica 11 bold").pack(side="left", padx=1, pady=1)

    # ------------------------------------------------------------------
    # Recommendation (uses the REAL engine)
    # ------------------------------------------------------------------

    def _show_recommendation(self):
        gs = self.gs
        if gs.round_over:
            self.rec_var.set(f"რაუნდი დასრულდა — გამარჯვებული: {gs.round_winner}")
            self.alt_var.set("")
            return
        if gs.current_player != "me":
            if not gs.open_ends:
                self.rec_var.set("მოწინააღმდეგე იწყებს — დააჭირეთ 'ითამაშა' და ჩაწერეთ მისი პირველი ფილა.")
            else:
                self.rec_var.set("მოწინააღმდეგის სვლა — ჩაწერეთ წითელი ღილაკებით.")
            self.alt_var.set("")
            return
        if not gs.my_hand:
            self.rec_var.set("ხელი ცარიელია.")
            self.alt_var.set("")
            return
        if not gs.has_legal_move(gs.my_hand):
            self.rec_var.set("ლეგალური სვლა არ არის — დააჭირეთ 'მე ავიღე' ან 'მე ვაგდებ'.")
            self.alt_var.set("")
            return

        self.rec_var.set("⏳ ითვლება საუკეთესო სვლა...")
        self.alt_var.set("")
        self.root.update_idletasks()
        try:
            best_move, scored, stage, rationale = self.engine.recommend_move(gs, self.belief)
        except Exception as e:
            self.rec_var.set(f"შეცდომა რეკომენდაციაში: {e}")
            return
        if not best_move:
            self.rec_var.set("რეკომენდაცია ვერ მოიძებნა.")
            return

        tile, eid = best_move
        pip = next((e.value for e in gs.open_ends if e.end_id == eid), None)
        if pip is None:
            self.rec_var.set(f"✅ რეკომენდაცია: დაიწყე {tile}-ით (პირველი სვლა).  [{stage}]")
        else:
            self.rec_var.set(f"✅ რეკომენდაცია: ითამაშე {tile} პიპზე {pip}.  [{stage}]")
        # ranked alternatives
        parts = []
        for ms in scored[:5]:
            p2 = next((e.value for e in gs.open_ends if e.end_id == ms.end_id), None)
            where = f"პიპ {p2}" if p2 is not None else "დაწყება"
            parts.append(f"{ms.tile}→{where} (win {ms.win_prob:.0%})")
        self.alt_var.set("ალტერნატივები:  " + "   |   ".join(parts))

    # ------------------------------------------------------------------
    # My move
    # ------------------------------------------------------------------

    def _click_tile(self, tile):
        gs = self.gs
        if gs.current_player != "me" or gs.round_over:
            messagebox.showinfo("დაელოდეთ", "თქვენი სვლა არ არის ან რაუნდი დასრულდა.")
            return
        legal = gs.legal_moves([tile])
        if not legal:
            messagebox.showwarning("არალეგალური",
                                   f"{tile} არცერთ ღია პიპს არ ემთხვევა. აიღე ფილა ან გაატარე.")
            return
        if len(legal) == 1:
            self._do_my_play(tile, legal[0][1])
            return
        # multiple ends -> choose pip
        win = tk.Toplevel(self.root)
        win.title(f"სად ითამაშო {tile}?")
        win.geometry("240x260")
        win.configure(bg="#f0f0f0")
        tk.Label(win, text=f"აირჩიე პიპი ფილისთვის {tile}:", bg="#f0f0f0",
                 font="Helvetica 10 bold").pack(pady=8)
        for (t, eid) in legal:
            pv = next((e.value for e in gs.open_ends if e.end_id == eid), None)
            tk.Button(win, text=f"პიპი {pv}", width=12,
                      command=lambda e=eid: (win.destroy(), self._do_my_play(tile, e)),
                      bg="#ccddff", font="Helvetica 11 bold").pack(pady=3)

    def _do_my_play(self, tile, end_id):
        gs = self.gs
        try:
            self._apply_and_geom(tile, end_id, "me")
            self.belief.record_tile_played(tile, by_me=True)
            pip = next((e.value for e in gs.open_ends), None)
            self._pass_streak = 0
            self._log(f"თქვენ ითამაშეთ {tile}.")
            if gs.round_over:
                self._handle_round_end()
                return
            gs.current_player = "opp"
            self.refresh()
        except ValueError as e:
            messagebox.showerror("შეცდომა", str(e))

    # ------------------------------------------------------------------
    # Opponent moves
    # ------------------------------------------------------------------

    def _opp_played(self):
        gs = self.gs
        if gs.current_player != "opp":
            messagebox.showinfo("დაელოდეთ", "მოწინააღმდეგის სვლა არ არის.")
            return
        tile = pick_tile_dialog(self.root, title="მოწინააღმდეგემ ითამაშა — აირჩიე ფილა")
        if tile is None:
            return
        # Each tile exists only once in a normal set (28 tiles) -> reject duplicates.
        if tile in gs.played_tiles:
            messagebox.showerror("შეცდომა",
                                 f"ფილა {tile} უკვე დევს სუფრაზე — ასეთი ფილა მეორედ არ არსებობს.")
            return
        if tile in gs.my_hand:
            messagebox.showerror("შეცდომა",
                                 f"ეს ფილა თქვენ გაქვთ ხელში — მოწინააღმდეგეს არ აქვს.")
            return
        # First tile of the round: place freely
        if not gs.open_ends:
            try:
                self._apply_and_geom(tile, 0, "opp")
                self.belief.record_tile_played(tile, by_me=False)
                self._pass_streak = 0
                self._log(f"მოწინააღმდეგემ დაიწყო {tile}-ით.")
                if gs.round_over:
                    self._handle_round_end(); return
                gs.current_player = "me"
                self.refresh()
            except ValueError as e:
                messagebox.showerror("შეცდომა", str(e))
            return
        # Choose which open pip they attached to
        win = tk.Toplevel(self.root)
        win.title("რომელ პიპზე?")
        win.geometry("260x300")
        win.configure(bg="#f0f0f0")
        tk.Label(win, text=f"ფილა {tile} — რომელ პიპზე დაამატა?", bg="#f0f0f0",
                 font="Helvetica 10 bold", wraplength=240).pack(pady=8)
        # Only pips this tile can actually attach to
        unique = []
        for e in gs.open_ends:
            if e.value not in unique and tile.matches(e.value):
                unique.append(e.value)
        if not unique:
            messagebox.showerror(
                "შეცდომა",
                f"ფილა {tile} ვერ ერთვება არცერთ ღია პიპს "
                f"({sorted(set(gs.open_end_values()))}).")
            return

        def place(pip):
            if not tile.matches(pip):
                messagebox.showerror("შეცდომა", f"ფილა {tile} არ ემთხვევა პიპს {pip}.")
                return
            eid = next((e.end_id for e in gs.open_ends if e.value == pip), None)
            try:
                self._apply_and_geom(tile, eid, "opp")
                self.belief.record_tile_played(tile, by_me=False)
                self._pass_streak = 0
                win.destroy()
                self._log(f"მოწინააღმდეგემ ითამაშა {tile} პიპზე {pip}.")
                if gs.round_over:
                    self._handle_round_end(); return
                gs.current_player = "me"
                self.refresh()
            except ValueError as e:
                messagebox.showerror("შეცდომა", str(e))

        for pip in unique:
            bg = "#ffcccc" if tile.matches(pip) else "#eeeeee"
            tk.Button(win, text=f"პიპი {pip}", width=12, bg=bg,
                      command=lambda p=pip: place(p),
                      font="Helvetica 11 bold").pack(pady=3)

    def _opp_drew(self):
        gs = self.gs
        if gs.current_player != "opp":
            messagebox.showinfo("დაელოდეთ", "მოწინააღმდეგის სვლა არ არის.")
            return
        if gs.drawable_count() <= 0:
            messagebox.showinfo("საცავი ამოიწურა",
                                "12-ფილიანი ლიმიტი ამოიწურა — მოწინააღმდეგე გაატარებს.")
            return
        gs.draw_tile()  # bumps the 12-limit counter; the drawn tile is unknown to you
        self._pass_streak = 0
        self._log("მოწინააღმდეგემ აიღო ფილა (უცნობია თქვენთვის).")
        # stays opponent's turn: they will either play or pass next
        self.refresh()

    def _opp_passed(self):
        gs = self.gs
        if gs.current_player != "opp":
            messagebox.showinfo("დაელოდეთ", "მოწინააღმდეგის სვლა არ არის.")
            return
        self.belief.record_opponent_pass(gs.open_end_values())
        self._log("მოწინააღმდეგემ გაატარა.")
        self._pass_streak += 1
        if self._pass_streak >= 2 and gs.drawable_count() == 0:
            self._block_resolution()
            return
        gs.current_player = "me"
        self.refresh()

    # ------------------------------------------------------------------
    # My draw / pass
    # ------------------------------------------------------------------

    def _me_drew(self):
        gs = self.gs
        if gs.current_player != "me" or gs.round_over:
            messagebox.showinfo("დაელოდეთ", "თქვენი სვლა არ არის ან რაუნდი დასრულდა.")
            return
        if gs.drawable_count() <= 0:
            messagebox.showinfo("საცავი ამოიწურა",
                                "12-ფილიანი ლიმიტი ამოიწურა — გთხოვთ გაატაროთ.")
            return
        tile = pick_tile_dialog(self.root, title="მე ავიღე ფილა — აირჩიე რომელი")
        if tile is None:
            return
        if tile in gs.my_hand:
            messagebox.showerror("შეცდომა", f"ეს ფილა უკვე გაქვთ: {tile}")
            return
        if tile in gs.played_tiles:
            messagebox.showerror("შეცდომა", f"ეს ფილა უკვე გამოყენებულია: {tile}")
            return
        gs.my_hand.append(tile)
        gs.my_hand.sort(key=lambda t: (t.left, t.right))
        if tile in gs.boneyard:
            gs.boneyard.remove(tile)
        gs.boneyard_drawn += 1
        self.belief.record_my_draw(tile)
        self._pass_streak = 0
        if gs.has_legal_move(gs.my_hand):
            self._log(f"თქვენ აიღეთ {tile}. ახლა შეგიძლიათ ითამაშოთ.")
        else:
            self._log(f"თქვენ აიღეთ {tile}. ჯერ კიდევ არ არის სვლა — აიღე კიდევ ან გაატარე.")
        self.refresh()

    def _me_pass(self):
        gs = self.gs
        if gs.current_player != "me" or gs.round_over:
            messagebox.showinfo("დაელოდეთ", "თქვენი სვლა არ არის ან რაუნდი დასრულდა.")
            return
        if gs.has_legal_move(gs.my_hand):
            if not messagebox.askyesno("დადასტურება", "გაქვთ ლეგალური სვლა. მაინც გაატაროთ?"):
                return
        self._log("თქვენ გაატარეთ.")
        self._pass_streak += 1
        if self._pass_streak >= 2 and gs.drawable_count() == 0:
            self._block_resolution()
            return
        gs.current_player = "opp"
        self.refresh()

    # ------------------------------------------------------------------
    # Round end (hand-out) and block ("fish")
    # ------------------------------------------------------------------

    def _match_over_check(self):
        gs = self.gs
        if gs.my_score >= gs.match_target:
            gs.match_over, gs.match_winner = True, "me"
        elif gs.opp_score >= gs.match_target:
            gs.match_over, gs.match_winner = True, "opp"
        else:
            return False
        name = "მე" if gs.match_winner == "me" else "მოწინააღმდეგე"
        messagebox.showinfo("მატჩი დასრულდა",
                            f"{name} იმარჯვებს მატჩში!\nსაბოლოო: {gs.my_score} - {gs.opp_score}")
        return True

    def _handle_round_end(self):
        gs = self.gs
        winner = gs.round_winner
        # Hand-out: if I won, opponent still holds tiles -> reveal them to score.
        if winner == "me":
            opp_tiles = build_hand_dialog(
                self.root, count=gs.opp_hand_count,
                title="შენ მოიგე რაუნდი — შეიყვანე მოწინააღმდეგის დარჩენილი ფილები")
            if opp_tiles is None:
                messagebox.showinfo("გაუქმდა", "შეფასება გაუქმდა. დააჭირე 'ახალი რაუნდი'.")
                return
            gs.set_opp_hand_tiles(opp_tiles)
        pts_me, pts_opp = gs.score_round()
        self._suggest_leader = winner
        self._log(f"რაუნდი დასრულდა (hand-out) — გამარჯვებული {winner}; "
                  f"+მე {pts_me}, +მოწინააღმდეგე {pts_opp}")
        if not self._match_over_check():
            messagebox.showinfo("რაუნდი დასრულდა",
                                f"გამარჯვებული: {winner}\n"
                                f"ქულები: მე +{pts_me}, მოწინააღმდეგე +{pts_opp}\n"
                                f"მატჩი: {gs.my_score} - {gs.opp_score}")
        self.refresh()

    def _block_resolution(self):
        gs = self.gs
        opp_tiles = build_hand_dialog(
            self.root, count=gs.opp_hand_count,
            title="დაფიქსირდა 'თევზი' — შეიყვანე მოწინააღმდეგის დარჩენილი ფილები")
        if opp_tiles is None:
            messagebox.showinfo("გაუქმდა", "ბლოკის შეფასება გაუქმდა.")
            return

        def total(hand):
            s = 0
            for t in hand:
                s += 10 if (t.left == 0 and t.right == 0) else t.points
            return s

        my_total = total(gs.my_hand)
        opp_total = total(opp_tiles)
        if my_total < opp_total:
            winner = "me"
        elif opp_total < my_total:
            winner = "opp"
        else:
            winner = "me" if len(gs.my_hand) < len(opp_tiles) else "opp"
        loser_total = opp_total if winner == "me" else my_total
        if winner == "me":
            gs.my_score += loser_total
        else:
            gs.opp_score += loser_total
        gs.set_opp_hand_tiles(opp_tiles)
        gs.round_over = True
        gs.round_winner = winner
        gs.round_ending_reason = "block"
        gs.blocker = winner
        self._suggest_leader = winner
        self._log(f"თევზი! შენი ჯამი={my_total}, მოწინააღმდეგის={opp_total}. "
                  f"გამარჯვებული: {winner} (+{loser_total})")
        if not self._match_over_check():
            messagebox.showinfo("თევზი (ბლოკი)",
                                f"შენი ჯამი: {my_total}\nმოწინააღმდეგის: {opp_total}\n"
                                f"გამარჯვებული: {winner}  (+{loser_total} ქულა)\n"
                                f"მატჩი: {gs.my_score} - {gs.opp_score}")
        self.refresh()


    # ------------------------------------------------------------------
    # New game / new round
    # ------------------------------------------------------------------

    def _new_game(self):
        if self.gs.my_score > 0 or self.gs.opp_score > 0:
            if not messagebox.askyesno("ახალი თამაში",
                                       "დარწმუნებული ხარ? მიმდინარე ანგარიში ჩამოყრილდება."):
                return
        self.gs = GameState(match_target=self.match_target)
        self.engine = DecisionEngine(match_target=self.match_target)
        self._suggest_leader = "me"
        self._pass_streak = 0
        self.belief = None
        self._log("=== ახალი თამაში დაიწყო (0 - 0) ===")
        self._start_round(first=True)

    def _new_round(self):
        self._start_round(first=False)

    def _ask_leader(self):
        res = {"leader": None}
        win = tk.Toplevel(self.root)
        win.title("ვინ იწყებს?")
        win.geometry("320x150")
        win.configure(bg="#f0f0f0")
        win.transient(self.root)
        tk.Label(win, text="ვინ იწყებს ამ რაუნდს?", bg="#f0f0f0",
                 font="Helvetica 11 bold").pack(pady=12)
        lv = tk.StringVar(value=self._suggest_leader)
        tk.Radiobutton(win, text="მე ვიწყებ", variable=lv, value="me", bg="#f0f0f0",
                       font="Helvetica 11").pack()
        tk.Radiobutton(win, text="მოწინააღმდეგე იწყებს", variable=lv, value="opp", bg="#f0f0f0",
                       font="Helvetica 11").pack()

        def ok():
            res["leader"] = lv.get()
            win.destroy()
        tk.Button(win, text="დადასტურება", command=ok, bg="#ccffcc",
                  font="Helvetica 10 bold").pack(pady=10)
        win.grab_set()
        win.wait_window()
        return res["leader"]

    def _start_round(self, first):
        gs = self.gs
        my_tiles = build_hand_dialog(self.root, count=7,
                                     title="აირჩიე შენი 7 ფილა (დააწკაპუნე რიცხვებზე)")
        if my_tiles is None:
            return
        leader = self._ask_leader()
        if leader is None:
            return
        if not first:
            gs.round_number += 1
        remaining = [t for t in ALL_TILES() if t not in set(my_tiles)]
        random.shuffle(remaining)
        boneyard = remaining[:14]
        gs.deal(my_tiles, boneyard)
        gs.set_leader(leader)
        self.belief = BeliefTracker(my_tiles, [], boneyard)
        self._reset_geometry()
        self._suggest_leader = leader
        self._pass_streak = 0
        who = "თქვენ" if leader == "me" else "მოწინააღმდეგე"
        self._log(f"--- რაუნდი {gs.round_number} დაიწყო. იწყებს: {who} ---")
        self.refresh()


def main():
    root = tk.Tk()
    DominoProGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()