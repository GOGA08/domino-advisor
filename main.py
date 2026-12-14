"""
main.py — Kivy mobile app for the Domino Move Advisor.
Reuses the engine via GameController. Landscape, touch-first.

Run on PC:  python main.py
"""

from kivy.config import Config
Config.set('graphics', 'width', '1000')
Config.set('graphics', 'height', '640')
Config.set('graphics', 'resizable', '1')

import os
from kivy.core.text import LabelBase
from kivy.resources import resource_find

# Georgian-capable font that ALSO has digits/Latin punctuation (DejaVu Sans).
# Prefer the bundled DejaVuSans (works on Android); fall back to Windows fonts.
for _p in [os.path.join("assets", "DejaVuSans.ttf"),
           r"C:\Windows\Fonts\sylfaen.ttf",
           r"C:\Windows\Fonts\arialuni.ttf"]:
    _fp = _p if os.path.exists(_p) else resource_find(_p)
    if _fp:
        LabelBase.register(name="Roboto", fn_regular=_fp, fn_bold=_fp)
        break

from kivy.app import App
from kivy.metrics import dp
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.togglebutton import ToggleButton

from game_state import Tile
from game_controller import GameController
from board_widget import BoardWidget


def pip_row(parent, groupname, setter):
    row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(2))
    for d in range(7):
        tb = ToggleButton(text=str(d), group=groupname, font_size=dp(18))
        tb.bind(state=lambda w, val, d=d: (setter(d) if w.state == "down" else None))
        row.add_widget(tb)
    parent.add_widget(row)
    return row


class PipPicker(Popup):
    """Big 0-6 pip keypad to build one tile. callback(tile_or_None)."""

    def __init__(self, callback, title="აირჩიე ფილა", **kw):
        super().__init__(title=title, size_hint=(0.96, 0.94), **kw)
        self.callback = callback
        self.sel = {"a": -1, "b": -1}
        box = BoxLayout(orientation="vertical", spacing=dp(3), padding=dp(6),
                        size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))
        self.preview = Label(text="—:—", font_size=dp(22), size_hint_y=None, height=dp(34))

        def seta(d):
            self.sel["a"] = d
            self._upd()

        def setb(d):
            self.sel["b"] = d
            self._upd()

        box.add_widget(Label(text="პირველი რიცხვი", size_hint_y=None, height=dp(18), font_size=dp(13)))
        pip_row(box, f"{id(self)}a", seta)
        box.add_widget(Label(text="მეორე რიცხვი", size_hint_y=None, height=dp(18), font_size=dp(13)))
        pip_row(box, f"{id(self)}b", setb)
        box.add_widget(self.preview)
        btns = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        b_ok = Button(text="დადასტურება", on_release=self._ok, font_size=dp(13))
        b_cancel = Button(text="გაუქმება", on_release=self._cancel, font_size=dp(13))
        btns.add_widget(b_ok)
        btns.add_widget(b_cancel)
        box.add_widget(btns)
        sv = ScrollView(do_scroll_x=False)
        sv.add_widget(box)
        self.content = sv

    def _upd(self):
        a, b = self.sel["a"], self.sel["b"]
        self.preview.text = f"{min(a, b)}:{max(a, b)}" if a >= 0 and b >= 0 else "—:—"

    def _ok(self, *args):
        a, b = self.sel["a"], self.sel["b"]
        t = Tile(a, b) if a >= 0 and b >= 0 else None
        self.dismiss()
        if self.callback:
            self.callback(t)

    def _cancel(self, *args):
        self.dismiss()
        if self.callback:
            self.callback(None)


class HandBuilder(Popup):
    """Click pips to add N tiles. callback(list_of_tiles_or_None)."""

    def __init__(self, count=7, callback=None, title="შეიყვანე ფილები", **kw):
        super().__init__(title=title, size_hint=(0.96, 0.96), **kw)
        self.count = count
        self.callback = callback
        self.chosen = []
        self.sel = {"a": -1, "b": -1}
        box = BoxLayout(orientation="vertical", spacing=dp(3), padding=dp(6),
                        size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))
        self.list_lbl = Label(text="(ცარიელი)", size_hint_y=None, height=dp(30), font_size=dp(14))
        box.add_widget(self.list_lbl)

        def seta(d):
            self.sel["a"] = d
            self._upd()

        def setb(d):
            self.sel["b"] = d
            self._upd()

        box.add_widget(Label(text="პირველი რიცხვი", size_hint_y=None, height=dp(16), font_size=dp(12)))
        pip_row(box, f"{id(self)}a", seta)
        box.add_widget(Label(text="მეორე რიცხვი", size_hint_y=None, height=dp(16), font_size=dp(12)))
        pip_row(box, f"{id(self)}b", setb)
        self.preview = Label(text="—:—", font_size=dp(18), size_hint_y=None, height=dp(30))
        box.add_widget(self.preview)
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        row.add_widget(Button(text="დამატება", on_release=self._add, font_size=dp(13)))
        row.add_widget(Button(text="უკან", on_release=self._undo, font_size=dp(13)))
        box.add_widget(row)
        self.status = Label(text=f"0 / {count}", size_hint_y=None, height=dp(20), font_size=dp(12))
        box.add_widget(self.status)
        self.done_btn = Button(text="დაწყება", size_hint_y=None, height=dp(40),
                               on_release=self._done, disabled=True, font_size=dp(13))
        box.add_widget(self.done_btn)
        sv = ScrollView(do_scroll_x=False)
        sv.add_widget(box)
        self.content = sv

    def _upd(self):
        a, b = self.sel["a"], self.sel["b"]
        self.preview.text = f"{min(a, b)}:{max(a, b)}" if a >= 0 and b >= 0 else "—:—"
        self.list_lbl.text = "   ".join(str(t) for t in self.chosen) if self.chosen else "(ცარიელი)"
        self.status.text = f"{len(self.chosen)} / {self.count}"
        self.done_btn.disabled = len(self.chosen) != self.count

    def _add(self, *args):
        a, b = self.sel["a"], self.sel["b"]
        if a < 0 or b < 0 or len(self.chosen) >= self.count:
            return
        t = Tile(a, b)
        if t in self.chosen:
            self.status.text = f"დუბლირებული: {t}"
            return
        self.chosen.append(t)
        self.sel = {"a": -1, "b": -1}
        self._upd()

    def _undo(self, *args):
        if self.chosen:
            self.chosen.pop()
            self._upd()

    def _done(self, *args):
        if len(self.chosen) == self.count:
            res = list(self.chosen)
            self.dismiss()
            if self.callback:
                self.callback(res)


class DominoApp(App):
    def build(self):
        self.title = "დომინოს მრჩეველი"
        self.controller = GameController(match_target=150)
        self.selected_tile = None

        root = BoxLayout(orientation="vertical", spacing=dp(2), padding=dp(2))

        self.top = Label(text="დააჭირე 'ახალი თამაში'-ს", size_hint_y=None,
                         height=dp(26), font_size=dp(12), bold=True)
        root.add_widget(self.top)

        body = BoxLayout(orientation="horizontal", spacing=dp(3))
        self.board = BoardWidget(self.controller, on_end_tap=self.end_tapped)
        self.board.size_hint_x = 0.62
        body.add_widget(self.board)

        right = BoxLayout(orientation="vertical", size_hint_x=0.38, spacing=dp(2))
        self.hand_grid = GridLayout(cols=4, spacing=dp(2), size_hint=(1, None), height=dp(34))
        right.add_widget(self.hand_grid)

        merow = BoxLayout(size_hint_y=None, height=dp(32), spacing=dp(2))
        self.btn_draw = Button(text="მე ავიღე", font_size=dp(12),
                               on_release=lambda *a: self.me_draw())
        self.btn_pass = Button(text="მე ვაგდებ", font_size=dp(12),
                               on_release=lambda *a: self.me_pass())
        merow.add_widget(self.btn_draw)
        merow.add_widget(self.btn_pass)
        right.add_widget(merow)

        opprow = BoxLayout(size_hint_y=None, height=dp(32), spacing=dp(2))
        self.btn_opp_played = Button(text="ითამაშა", font_size=dp(12),
                                     on_release=lambda *a: self.opp_played())
        self.btn_opp_drew = Button(text="აიღო", font_size=dp(12),
                                   on_release=lambda *a: self.opp_drew())
        self.btn_opp_passed = Button(text="გაატარა", font_size=dp(12),
                                     on_release=lambda *a: self.opp_passed())
        opprow.add_widget(self.btn_opp_played)
        opprow.add_widget(self.btn_opp_drew)
        opprow.add_widget(self.btn_opp_passed)
        right.add_widget(opprow)
        body.add_widget(right)
        root.add_widget(body)

        zrow = BoxLayout(size_hint_y=None, height=dp(32), spacing=dp(3))
        zrow.add_widget(Button(text="ახალი თამაში", size_hint_x=None, width=dp(92),
                               font_size=dp(11), on_release=lambda *a: self.new_game()))
        zrow.add_widget(Button(text="ახალი რაუნდი", size_hint_x=None, width=dp(92),
                               font_size=dp(11), on_release=lambda *a: self.new_round()))
        zrow.add_widget(Button(text="zoom +", size_hint_x=None, width=dp(52),
                               font_size=dp(11), on_release=lambda *a: self.board.zoom_by(1.25)))
        zrow.add_widget(Button(text="zoom -", size_hint_x=None, width=dp(52),
                               font_size=dp(11), on_release=lambda *a: self.board.zoom_by(1 / 1.25)))
        zrow.add_widget(Button(text="ცენტრი", size_hint_x=None, width=dp(64),
                               font_size=dp(11), on_release=lambda *a: self.board.reset_view()))
        root.add_widget(zrow)

        self.rec = Label(text="", size_hint_y=None, height=dp(56), font_size=dp(14),
                         halign="left", valign="middle")
        self.rec.bind(size=lambda *a: setattr(self.rec, "text_size", (self.rec.width - 10, None)))
        root.add_widget(self.rec)

        self.refresh()
        return root


    # ------------------------------------------------------------------
    def pip_for_eid(self, eid):
        for e in self.controller.gs.open_ends:
            if e.end_id == eid:
                return e.value
        return None

    def refresh(self):
        c = self.controller
        gs = c.gs
        my_turn = (c.current_player == "me" and not c.round_over)
        opp_turn = (c.current_player == "opp" and not c.round_over)
        turn = "თქვენი სვლაა" if my_turn else ("მოწინააღმდეგის სვლა" if opp_turn else "—")
        self.top.text = (f"მე {gs.my_score} - {gs.opp_score}  (სამიზნე {gs.match_target})"
                         f"  |  რაუნდი {gs.round_number}  |  {turn}")

        hand = c.my_hand()
        rows = max(1, (len(hand) + 3) // 4)
        self.hand_grid.height = rows * dp(32) + (rows - 1) * dp(2)
        self.hand_grid.clear_widgets()
        for t in hand:
            b = Button(text=str(t), font_size=dp(12), disabled=not my_turn,
                       background_color=(0.6, 1, 0.6, 1) if my_turn else (0.8, 0.8, 0.8, 1))
            b.bind(on_release=lambda w, t=t: self.select_tile(t))
            self.hand_grid.add_widget(b)

        self.btn_draw.disabled = not my_turn
        self.btn_pass.disabled = not my_turn
        for bb in (self.btn_opp_played, self.btn_opp_drew, self.btn_opp_passed):
            bb.disabled = not opp_turn

        self.board.redraw()
        self.update_recommendation(my_turn)

    def update_recommendation(self, my_turn):
        c = self.controller
        if c.round_over:
            self.rec.text = f"რაუნდი დასრულდა — გამარჯვებული: {c.gs.round_winner}"
            return
        if not my_turn:
            if c.current_player == "opp":
                self.rec.text = ("მოწინააღმდეგის სვლა — დააჭირე 'ითამაშა/აიღო/გაატარა' "
                                 "და ჩაწერე რა გააკეთა.")
            else:
                self.rec.text = "დააჭირე 'ახალი თამაში'-ს."
            return
        if not c.my_hand():
            self.rec.text = "ხელი ცარიელია."
            return
        if not c.has_legal_move():
            self.rec.text = "ლეგალური სვლა არ არის — დააჭირე 'მე ავიღე' ან 'მე ვაგდებ'."
            return
        rec = c.recommend()
        if not rec:
            self.rec.text = "..."
            return
        bm, scored, stage, rat = rec
        tile, eid = bm
        pip = self.pip_for_eid(eid)
        if pip is None:
            line1 = f"რეკომენდაცია: დაიწყე {tile}-ით.  [{stage}]"
        else:
            line1 = f"რეკომენდაცია: ითამაშე {tile} პიპზე {pip}.  [{stage}]"
        alts = []
        for ms in scored[:3]:
            p2 = self.pip_for_eid(ms.end_id)
            where = f"პიპ{p2}" if p2 is not None else "დაწყება"
            alts.append(f"{ms.tile} - {where} {ms.win_prob:.0%}")
        self.rec.text = line1 + "\n" + "ალტ: " + " | ".join(alts)

    def select_tile(self, tile):
        c = self.controller
        if c.current_player != "me" or c.round_over:
            return
        # FIRST MOVE OF THE ROUND: board empty -> any tile can be played.
        if not c.gs.open_ends:
            self.selected_tile = None
            self.board.set_highlight([])
            ended = c.my_play(tile, 0)
            if ended:
                self.handle_round_end()
                return
            self.refresh()
            return
        pips = c.matching_pips(tile)
        if not pips:
            self.rec.text = f"{tile} არცერთ ღია პიპს არ ემთხვევა — აიღე ან გაატარე."
            return
        self.selected_tile = tile
        self.board.set_highlight(pips)
        self.rec.text = f"აირჩიე პიპი სუფრაზე: {tile} -> {pips}"

    def end_tapped(self, pip):
        c = self.controller
        if c.current_player != "me" or c.round_over or not self.selected_tile:
            return
        if not self.selected_tile.matches(pip):
            self.rec.text = f"{self.selected_tile} არ ემთხვევა პიპს {pip}."
            return
        eid = c.end_id_for_pip(pip)
        tile = self.selected_tile
        self.selected_tile = None
        self.board.set_highlight([])
        ended = c.my_play(tile, eid)
        if ended:
            self.handle_round_end()
            return
        self.refresh()


    # ------------------------------------------------------------------
    def _popup_message(self, title, text):
        pop = Popup(title=title, size_hint=(0.9, 0.5))
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        lbl = Label(text=text, halign="left", valign="middle", font_size=dp(14))
        lbl.bind(size=lambda *a: setattr(lbl, "text_size", (lbl.width, None)))
        box.add_widget(lbl)
        b = Button(text="კარგი", size_hint_y=None, height=dp(46))
        b.bind(on_release=lambda w: pop.dismiss())
        box.add_widget(b)
        pop.content = box
        pop.open()

    def handle_round_end(self):
        c = self.controller
        gs = c.gs
        if gs.round_winner == "me":
            def cb(tiles):
                if tiles is None:
                    return
                pts = c.hand_out_score(tiles)
                self.report_round(pts)
            HandBuilder(count=gs.opp_hand_count, callback=cb,
                        title="შენ მოიგე — შეიყვანე მოწინააღმდეგის დარჩენილი ფილები").open()
        else:
            pts = c.hand_out_score()
            self.report_round(pts)

    def handle_opp_round_end(self):
        pts = self.controller.hand_out_score()
        self.report_round(pts)

    def report_round(self, pts):
        c = self.controller
        gs = c.gs
        win = "მე" if gs.round_winner == "me" else "მოწინააღმდეგე"
        mo = c.check_match_over()
        txt = (f"გამარჯვებული: {win}\n"
               f"ქულები: მე +{pts[0]}, მოწინააღმდეგე +{pts[1]}\n"
               f"მატჩი: {gs.my_score} - {gs.opp_score}")
        if mo:
            who = "მე" if mo == "me" else "მოწინააღმდეგე"
            self.rec.text = f"მატჩი დასრულდა! {who} იმარჯვებს."
            self._popup_message("მატჩი დასრულდა", txt)
        else:
            self._popup_message("რაუნდი დასრულდა", txt)
        self.refresh()

    def me_draw(self):
        c = self.controller
        if c.current_player != "me" or c.round_over:
            return
        if c.drawable_count() <= 0:
            self._popup_message("საცავი", "12-ფილიანი ლიმიტი ამოიწურა — გაატარე.")
            return
        PipPicker(callback=self._after_me_draw, title="მე ავიღე — აირჩიე ფილა").open()

    def _after_me_draw(self, tile):
        if tile is None:
            return
        err = self.controller.me_draw(tile)
        if err:
            self._popup_message("შეცდომა", err)
            return
        self.refresh()

    def me_pass(self):
        c = self.controller
        if c.current_player != "me" or c.round_over:
            return
        block = c.me_pass()
        if block:
            self.block_resolve()
            return
        self.refresh()

    def block_resolve(self):
        c = self.controller
        gs = c.gs

        def cb(tiles):
            if tiles is None:
                return
            w, my_t, opp_t, loser = c.block_resolution(tiles)
            self._popup_message(
                "თევზი (ბლოკი)",
                f"მე: {my_t}   მოწინააღმდეგე: {opp_t}\n"
                f"გამარჯვებული: {'მე' if w == 'me' else 'მოწინააღმდეგე'} (+{loser})\n"
                f"მატჩი: {gs.my_score} - {gs.opp_score}")
            c.check_match_over()
            self.refresh()
        HandBuilder(count=gs.opp_hand_count, callback=cb,
                    title="თევზი — შეიყვანე მოწინააღმდეგის დარჩენილი ფილები").open()


    # ------------------------------------------------------------------
    def opp_played(self):
        c = self.controller
        if c.current_player != "opp" or c.round_over:
            return
        PipPicker(callback=self._after_opp_tile,
                  title="მოწინააღმდეგემ ითამაშა — აირჩიე ფილა").open()

    def _after_opp_tile(self, tile):
        if tile is None:
            return
        c = self.controller
        err = c.validate_opp_tile(tile)
        if err:
            self._popup_message("შეცდომა", err)
            return
        if not c.gs.open_ends:                       # opponent plays the first tile
            ended = c.opp_play(tile, 0)
            if ended:
                self.handle_opp_round_end()
                return
            self.refresh()
            return
        pips = c.matching_pips(tile)
        if len(pips) == 1:
            self._do_opp_play(tile, pips[0])
        else:
            self._choose_pip(tile, pips, lambda p: self._do_opp_play(tile, p))

    def _do_opp_play(self, tile, pip):
        c = self.controller
        eid = c.end_id_for_pip(pip)
        ended = c.opp_play(tile, eid)
        if ended:
            self.handle_opp_round_end()
            return
        self.refresh()

    def _choose_pip(self, tile, pips, cb):
        pop = Popup(title=f"{tile} — რომელ პიპზე?", size_hint=(0.85, 0.85))
        box = BoxLayout(orientation="vertical", spacing=dp(4), padding=dp(6),
                        size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))
        for p in pips:
            b = Button(text=f"პიპი {p}", size_hint_y=None, height=dp(44), font_size=dp(14))
            b.bind(on_release=lambda w, p=p: (pop.dismiss(), cb(p)))
            box.add_widget(b)
        sv = ScrollView(do_scroll_x=False)
        sv.add_widget(box)
        pop.content = sv
        pop.open()

    def opp_drew(self):
        c = self.controller
        if c.current_player != "opp" or c.round_over:
            return
        if not c.opp_draw():
            self._popup_message("საცავი", "12-ფილიანი ლიმიტი ამოიწურა — გაატაროს.")
            return
        self.refresh()

    def opp_passed(self):
        c = self.controller
        if c.current_player != "opp" or c.round_over:
            return
        block = c.opp_pass()
        if block:
            self.block_resolve()
            return
        self.refresh()


    # ------------------------------------------------------------------
    def new_game(self):
        self.controller.reset_new_game()
        self.selected_tile = None
        self.board.set_highlight([])
        self.board.reset_view()
        self._setup_round(first=True)

    def new_round(self):
        self._setup_round(first=False)

    def _setup_round(self, first):
        def got_tiles(tiles):
            if tiles is None:
                return
            self._ask_leader(tiles, first)
        HandBuilder(count=7, callback=got_tiles, title="აირჩიე შენი 7 ფილა").open()

    def _ask_leader(self, tiles, first):
        pop = Popup(title="ვინ იწყებს?", size_hint=(0.85, 0.7))
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))

        def choose(leader):
            pop.dismiss()
            c = self.controller
            if not first:
                c.gs.round_number += 1
            c.start_round(tiles, leader)
            self.selected_tile = None
            self.board.set_highlight([])
            self.board.reset_view()
            self.refresh()

        b1 = Button(text="მე ვიწყებ", size_hint_y=None, height=dp(44), font_size=dp(14))
        b1.bind(on_release=lambda w: choose("me"))
        b2 = Button(text="მოწინააღმდეგე იწყებს", size_hint_y=None, height=dp(44), font_size=dp(14))
        b2.bind(on_release=lambda w: choose("opp"))
        box.add_widget(b1)
        box.add_widget(b2)
        pop.content = box
        pop.open()


def main():
    DominoApp().run()


if __name__ == "__main__":
    main()
