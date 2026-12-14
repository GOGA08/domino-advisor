"""
game_controller.py — UI-agnostic controller for the Domino Move Advisor.

Wraps the existing engine (game_state + belief_tracker + decision_engine) and
tracks the connected-table geometry (cells/slots). Imported by the Kivy mobile
app AND usable in headless tests. No UI toolkit is imported here.

All game rules / AI stay in the untouched engine modules.
"""

import random

from game_state import GameState, Tile, ALL_TILES
from belief_tracker import BeliefTracker
from decision_engine import DecisionEngine


class GameController:
    def __init__(self, match_target=150):
        self.match_target = match_target
        self.reset_new_game()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def reset_new_game(self):
        self.gs = GameState(match_target=self.match_target)
        self.engine = DecisionEngine(match_target=self.match_target)
        self.belief = None
        self.cells = {}          # (row, col) -> pip value  (connected table)
        self.slots = {}          # engine_end_id -> (row, col, dr, dc, value)
        self._pass_streak = 0
        self.suggest_leader = "me"
        self.last_event = ""     # short text for the UI log / popups

    def start_round(self, my_tiles, leader):
        """Begin a new round. my_tiles = my 7 tiles; leader in ('me','opp')."""
        remaining = [t for t in ALL_TILES() if t not in set(my_tiles)]
        random.shuffle(remaining)
        boneyard = remaining[:14]
        self.gs.deal(my_tiles, boneyard)
        self.gs.set_leader(leader)
        self.belief = BeliefTracker(my_tiles, [], boneyard)
        self.reset_geometry()
        self._pass_streak = 0
        self.suggest_leader = leader
        self.last_event = f"რაუნდი {self.gs.round_number} დაიწყო. იწყებს: {leader}"

    def reset_geometry(self):
        self.cells = {}
        self.slots = {}

    # ------------------------------------------------------------------
    # Connected-table geometry (ported from the desktop GUI)
    # ------------------------------------------------------------------
    def _engine_end_value(self, eid):
        for e in self.gs.open_ends:
            if e.end_id == eid:
                return e.value
        return None

    def apply_and_geom(self, tile, end_id, player):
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

    # ------------------------------------------------------------------
    # State queries (for the UI)
    # ------------------------------------------------------------------
    @property
    def current_player(self):
        return self.gs.current_player

    @property
    def round_over(self):
        return self.gs.round_over

    def my_hand(self):
        return self.gs.my_hand

    def open_end_values(self):
        return self.gs.open_end_values()

    def legal_moves(self):
        return self.gs.legal_moves(self.gs.my_hand)

    def has_legal_move(self):
        return self.gs.has_legal_move(self.gs.my_hand)

    def drawable_count(self):
        return self.gs.drawable_count()

    def matching_pips(self, tile):
        """Open pip values this tile can attach to (unique)."""
        vals = []
        for e in self.gs.open_ends:
            if tile.matches(e.value) and e.value not in vals:
                vals.append(e.value)
        return vals

    def end_id_for_pip(self, pip):
        return next((e.end_id for e in self.gs.open_ends if e.value == pip), None)

    # ------------------------------------------------------------------
    # Turn actions
    # ------------------------------------------------------------------
    def my_play(self, tile, end_id):
        """I play a tile. Returns True if the round ended."""
        self.apply_and_geom(tile, end_id, "me")
        self.belief.record_tile_played(tile, by_me=True)
        self._pass_streak = 0
        self.last_event = f"თქვენ ითამაშეთ {tile}."
        if self.gs.round_over:
            return True
        self.gs.current_player = "opp"
        return False

    def opp_play(self, tile, end_id):
        """Opponent plays a tile. Returns True if the round ended."""
        self.apply_and_geom(tile, end_id, "opp")
        self.belief.record_tile_played(tile, by_me=False)
        self._pass_streak = 0
        self.last_event = f"მოწინააღმდეგემ ითამაშა {tile}."
        if self.gs.round_over:
            return True
        self.gs.current_player = "me"
        return False

    def me_draw(self, tile):
        """I drew a specific (real) tile. Returns error string or None."""
        if tile in self.gs.my_hand:
            return "ეს ფილა უკვე გაქვთ ხელში."
        if tile in self.gs.played_tiles:
            return "ეს ფილა უკვე გამოყენებულია."
        self.gs.my_hand.append(tile)
        self.gs.my_hand.sort(key=lambda t: (t.left, t.right))
        if tile in self.gs.boneyard:
            self.gs.boneyard.remove(tile)
        self.gs.boneyard_drawn += 1
        self.belief.record_my_draw(tile)
        self._pass_streak = 0
        self.last_event = f"თქვენ აიღეთ {tile}."
        return None

    def opp_draw(self):
        """Opponent drew an unknown tile. Returns False if none drawable."""
        if self.gs.drawable_count() <= 0:
            return False
        self.gs.draw_tile()
        self._pass_streak = 0
        self.last_event = "მოწინააღმდეგემ აიღო ფილა (უცნობია)."
        return True

    def me_pass(self):
        self._pass_streak += 1
        self.last_event = "თქვენ გაატარეთ."
        if self._is_block():
            return True
        self.gs.current_player = "opp"
        return False

    def opp_pass(self):
        self.belief.record_opponent_pass(self.gs.open_end_values())
        self._pass_streak += 1
        self.last_event = "მოწინააღმდეგემ გაატარა."
        if self._is_block():
            return True
        self.gs.current_player = "me"
        return False

    def _is_block(self):
        return self._pass_streak >= 2 and self.gs.drawable_count() == 0


    # ------------------------------------------------------------------
    # Opponent-input validation (used by the UI picker)
    # ------------------------------------------------------------------
    def validate_opp_tile(self, tile):
        """Return an error string if this cannot be the opponent's tile."""
        if tile in self.gs.played_tiles:
            return f"ფილა {tile} უკვე დევს სუფრაზე (მეორედ არ არსებობს)."
        if tile in self.gs.my_hand:
            return f"ეს ფილა თქვენ გაქვთ ხელში — მოწინააღმდეგეს არ აქვს."
        if self.gs.open_ends and not self.matching_pips(tile):
            return f"ფილა {tile} ვერ ერთვება არცერთ ღია პიპს ({self.open_end_values()})."
        return None

    # ------------------------------------------------------------------
    # Recommendation (runs the real engine)
    # ------------------------------------------------------------------
    def recommend(self):
        """Returns (best_move, scored_list, stage, rationale) or None."""
        if self.gs.round_over or self.gs.current_player != "me" or not self.gs.my_hand:
            return None
        if not self.gs.has_legal_move(self.gs.my_hand):
            return None
        return self.engine.recommend_move(self.gs, self.belief)

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------
    def hand_out_score(self, opp_tiles_for_me=None):
        """Score a hand-out (engine already set round_over/winner).
        If I won, pass opponent's revealed remaining tiles for correct points."""
        if self.gs.round_winner == "me" and opp_tiles_for_me is not None:
            self.gs.set_opp_hand_tiles(opp_tiles_for_me)
        pts = self.gs.score_round()
        self.suggest_leader = self.gs.round_winner or self.suggest_leader
        return pts

    def block_resolution(self, opp_tiles):
        """Resolve a blocked ('fish') round using opponent's revealed tiles."""
        gs = self.gs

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
        self.suggest_leader = winner
        self.last_event = f"თევზი! გამარჯვებული: {winner} (+{loser_total})"
        return winner, my_total, opp_total, loser_total

    def check_match_over(self):
        gs = self.gs
        if gs.my_score >= gs.match_target:
            gs.match_over, gs.match_winner = True, "me"
            return "me"
        if gs.opp_score >= gs.match_target:
            gs.match_over, gs.match_winner = True, "opp"
            return "opp"
        return None

    def next_leader(self):
        return self.gs.round_winner or self.suggest_leader
