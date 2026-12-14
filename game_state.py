"""
game_state.py — GameState module for the Domino Move Advisor.

Implements the exact domino rules:
  - Standard 28-tile set (0:0 through 6:6).
  - Tile points = sum of pips; 0:0 worth 10 if left in loser's hand at round end.
  - 7 tiles per player, 14 in boneyard, last 2 untouchable (max 12 drawable).
  - First round led by highest double; later rounds by round winner (blocker after block).
  - 4-way spinner: a double opens 4 open directions (net +3 open ends).
  - Round ends on hand-out or blocked game ("fish").
  - Match target: 150 or 200 points.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Tile:
    """An immutable domino tile [left|right], pips 0..6."""

    left: int
    right: int

    def __post_init__(self):
        if not (0 <= self.left <= 6 and 0 <= self.right <= 6):
            raise ValueError(f"Tile pips must be 0..6, got {self.left}|{self.right}")
        l, r = self.left, self.right
        object.__setattr__(self, "left", min(l, r))
        object.__setattr__(self, "right", max(l, r))

    @property
    def is_double(self) -> bool:
        return self.left == self.right

    @property
    def points(self) -> int:
        return self.left + self.right

    def ends(self) -> tuple[int, int]:
        return (self.left, self.right)

    def matches(self, pip: int) -> bool:
        return self.left == pip or self.right == pip

    def other_end(self, pip: int) -> int:
        if self.left == pip:
            return self.right
        if self.right == pip:
            return self.left
        raise ValueError(f"Tile {self} does not match pip {pip}")

    def __str__(self) -> str:
        return f"{self.left}:{self.right}"

    def __repr__(self) -> str:
        return f"Tile({self.left},{self.right})"

    def __lt__(self, other):
        return (self.left, self.right) < (other.left, other.right)

    def __hash__(self):
        return hash((self.left, self.right))


def ALL_TILES() -> list[Tile]:
    """Full standard 28-tile set, sorted."""
    return [Tile(i, j) for i in range(7) for j in range(i, 7)]


def tile_from_str(s: str) -> Tile:
    """Parse a tile from '6:6', '3|5', '3,5' etc."""
    s = s.strip()
    for sep in (":", "|", ",", " "):
        if sep in s:
            a, b = s.split(sep, 1)
            return Tile(int(a.strip()), int(b.strip()))
    raise ValueError(f"Cannot parse tile: {s!r}")


@dataclass
class OpenEnd:
    """One open direction on the board."""

    end_id: int
    value: int

    def __repr__(self) -> str:
        return f"OpenEnd(id={self.end_id}, v={self.value})"


class GameState:
    def __init__(self, match_target: int = 150):
        self.match_target = match_target
        self.my_hand = []
        self.opp_hand_count = 7
        self.boneyard = []
        self.boneyard_drawn = 0
        self.open_ends = []
        self.played_tiles = []
        self.round_number = 1
        self.my_score = 0
        self.opp_score = 0
        self.current_player = "me"
        self.round_leader = "me"
        self.round_over = False
        self.round_winner = None
        self.round_ending_reason = None
        self.blocker = None
        self.match_over = False
        self.match_winner = None
        self._next_end_id = 0
        self._tiles_played_this_round = 0

    def deal(self, my_tiles, boneyard_tiles):
        if len(my_tiles) != 7:
            raise ValueError(f"Player must start with exactly 7 tiles, got {len(my_tiles)}")
        if len(boneyard_tiles) != 14:
            raise ValueError(f"Boneyard must have exactly 14 tiles, got {len(boneyard_tiles)}")
        self.my_hand = sorted(my_tiles, key=lambda t: (t.left, t.right))
        self.opp_hand_count = 7
        self.boneyard = list(boneyard_tiles)
        self.boneyard_drawn = 0
        self.open_ends = []
        self.played_tiles = []
        self._next_end_id = 0
        self._tiles_played_this_round = 0
        self.round_over = False
        self.round_winner = None
        self.round_ending_reason = None
        self.blocker = None
        self.current_player = self.round_leader

    def set_leader(self, player):
        self.round_leader = player
        self.current_player = player

    def legal_moves(self, hand):
        moves = []
        # First move of round: board empty, any tile can be played.
        if not self.open_ends:
            for tile in hand:
                moves.append((tile, 0))  # end_id 0 = "place first tile"
            return moves
        for tile in hand:
            for end in self.open_ends:
                if tile.matches(end.value):
                    moves.append((tile, end.end_id))
        return moves

    def has_legal_move(self, hand):
        return len(self.legal_moves(hand)) > 0

    def play_tile(self, tile, end_id, player):
        # First move of the round: board is empty, any tile can be played.
        if not self.open_ends:
            self._next_end_id += 1
            e1 = OpenEnd(self._next_end_id, tile.left)
            self.open_ends.append(e1)
            self._next_end_id += 1
            if tile.is_double:
                # Double: 4 open ends (spinner) — replace the 2 with 4
                self.open_ends.pop()
                self._next_end_id -= 1
                for _ in range(4):
                    self._next_end_id += 1
                    self.open_ends.append(OpenEnd(self._next_end_id, tile.left))
            else:
                self._next_end_id += 1
                e2 = OpenEnd(self._next_end_id, tile.right)
                self.open_ends.append(e2)
            if player == "me":
                self.my_hand.remove(tile)
            else:
                self.opp_hand_count = max(0, self.opp_hand_count - 1)
            self.played_tiles.append(tile)
            self._tiles_played_this_round += 1
            if player == "me" and len(self.my_hand) == 0:
                self._end_round("me", "handout")
            elif player == "opp" and self.opp_hand_count == 0:
                self._end_round("opp", "handout")
            return

        end_idx = None
        for i, e in enumerate(self.open_ends):
            if e.end_id == end_id:
                end_idx = i
                break
        if end_idx is None:
            raise ValueError(f"No open end with id {end_id}")
        end = self.open_ends[end_idx]
        if not tile.matches(end.value):
            raise ValueError(f"Tile {tile} does not match open end value {end.value}")
        self.open_ends.pop(end_idx)
        if tile.is_double:
            for _ in range(4):
                self._next_end_id += 1
                self.open_ends.append(OpenEnd(self._next_end_id, tile.left))
        else:
            other = tile.other_end(end.value)
            self._next_end_id += 1
            self.open_ends.append(OpenEnd(self._next_end_id, other))
        if player == "me":
            self.my_hand.remove(tile)
        else:
            self.opp_hand_count = max(0, self.opp_hand_count - 1)
        self.played_tiles.append(tile)
        self._tiles_played_this_round += 1
        if player == "me" and len(self.my_hand) == 0:
            self._end_round("me", "handout")
        elif player == "opp" and self.opp_hand_count == 0:
            self._end_round("opp", "handout")

    def draw_tile(self):
        if self.boneyard_drawn >= 12:
            return None
        if not self.boneyard:
            return None
        tile = self.boneyard.pop(0)
        self.boneyard_drawn += 1
        return tile

    def drawable_count(self):
        return max(0, 12 - self.boneyard_drawn)

    def check_block(self, opp_has_legal_move):
        if self.round_over:
            return False
        if self.drawable_count() > 0:
            return False
        if self.has_legal_move(self.my_hand) or opp_has_legal_move:
            return False
        self._end_round(self._block_winner(), "block")
        return True

    def _block_winner(self):
        my_total = self._hand_total(self.my_hand)
        opp_hand = getattr(self, "_opp_hand_tiles", [])
        opp_total = self._hand_total(opp_hand) if opp_hand else self.opp_hand_count * 7
        if my_total < opp_total:
            self.blocker = "me"
            return "me"
        if opp_total < my_total:
            self.blocker = "opp"
            return "opp"
        self.blocker = "opp" if self.current_player == "me" else "me"
        return "opp" if self.current_player == "me" else "me"

    def set_opp_hand_tiles(self, tiles):
        self._opp_hand_tiles = sorted(tiles, key=lambda t: (t.left, t.right))

    @staticmethod
    def _hand_total(hand):
        return sum(t.points for t in hand)

    def _end_round(self, winner, reason):
        self.round_over = True
        self.round_winner = winner
        self.round_ending_reason = reason
        if reason == "block":
            self.blocker = winner

    def score_round(self):
        if not self.round_over:
            return (0, 0)
        winner = self.round_winner
        loser = "opp" if winner == "me" else "me"
        loser_hand = self.my_hand if loser == "me" else getattr(self, "_opp_hand_tiles", [])
        points = 0
        for t in loser_hand:
            points += 10 if (t.left == 0 and t.right == 0) else t.points
        if winner == "me":
            self.my_score += points
            return (points, 0)
        self.opp_score += points
        return (0, points)

    def check_match_over(self):
        if self.my_score >= self.match_target:
            self.match_over = True
            self.match_winner = "me"
            return True
        if self.opp_score >= self.match_target:
            self.match_over = True
            self.match_winner = "opp"
            return True
        return False

    def next_round_leader(self):
        if self.round_ending_reason == "block":
            return self.blocker if self.blocker else self.round_winner
        return self.round_winner if self.round_winner else "me"

    def start_next_round(self):
        self.round_number += 1
        self.my_hand = []
        self.opp_hand_count = 7
        self.boneyard = []
        self.boneyard_drawn = 0
        self.open_ends = []
        self.played_tiles = []
        self._next_end_id = 0
        self._tiles_played_this_round = 0
        self.round_over = False
        self.round_winner = None
        self.round_ending_reason = None
        self.blocker = None
        self.current_player = self.next_round_leader()
        self.round_leader = self.current_player

    def clone(self):
        gs = GameState(match_target=self.match_target)
        gs.my_hand = list(self.my_hand)
        gs.opp_hand_count = self.opp_hand_count
        gs.boneyard = list(self.boneyard)
        gs.boneyard_drawn = self.boneyard_drawn
        gs.open_ends = [OpenEnd(e.end_id, e.value) for e in self.open_ends]
        gs.played_tiles = list(self.played_tiles)
        gs.round_number = self.round_number
        gs.my_score = self.my_score
        gs.opp_score = self.opp_score
        gs.current_player = self.current_player
        gs.round_leader = self.round_leader
        gs.round_over = self.round_over
        gs.round_winner = self.round_winner
        gs.round_ending_reason = self.round_ending_reason
        gs.blocker = self.blocker
        gs.match_over = self.match_over
        gs.match_winner = self.match_winner
        gs._next_end_id = self._next_end_id
        gs._tiles_played_this_round = self._tiles_played_this_round
        if hasattr(self, "_opp_hand_tiles"):
            gs._opp_hand_tiles = list(self._opp_hand_tiles)
        return gs

    def open_end_values(self):
        return [e.value for e in self.open_ends]

    def __repr__(self):
        return (
            f"GameState(round={self.round_number}, me={len(self.my_hand)}t, "
            f"opp={self.opp_hand_count}t, drawable={self.drawable_count()}, "
            f"open_ends={self.open_end_values()}, score={self.my_score}-{self.opp_score}, "
            f"turn={self.current_player})"
        )