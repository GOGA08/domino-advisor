"""
belief_tracker.py — BeliefTracker module.

Tracks unseen tiles and opponent pip exclusions from draws/passes.
Supports sampling belief-consistent opponent hands (MCTS) and enumerating all
valid assignments (endgame minimax).
"""

from __future__ import annotations
from typing import Optional
import random
import itertools

from game_state import Tile, ALL_TILES, tile_from_str


class BeliefTracker:
    def __init__(self, my_hand, played_tiles, boneyard_tiles):
        all_tiles = set(ALL_TILES())
        known = set(my_hand) | set(played_tiles)
        self.unseen = all_tiles - known
        self.boneyard_remaining = set(boneyard_tiles) - set(played_tiles)
        self.opp_exclusions = {p: set() for p in range(7)}
        self.opp_known_hold = set()
        self.rng = random.Random()

    def record_opponent_pass(self, open_end_values):
        for v in open_end_values:
            to_exclude = {t for t in self.unseen if t.matches(v)}
            self.opp_exclusions[v] |= to_exclude
            self.unseen -= to_exclude

    def record_opponent_draw_play(self, tile, end_value):
        self.unseen.discard(tile)
        self.boneyard_remaining.discard(tile)
        self.opp_known_hold.add(tile)

    def record_my_draw(self, tile):
        self.unseen.discard(tile)
        self.boneyard_remaining.discard(tile)

    def record_tile_played(self, tile, by_me):
        self.unseen.discard(tile)
        self.boneyard_remaining.discard(tile)

    def sample_opp_hand(self, opp_hand_count):
        excluded_union = set()
        for pip_set in self.opp_exclusions.values():
            excluded_union |= pip_set
        candidates = list(self.unseen - excluded_union | self.opp_known_hold)
        known = list(self.opp_known_hold)
        if len(known) > opp_hand_count:
            return known[:opp_hand_count]
        remaining_needed = opp_hand_count - len(known)
        pool = [t for t in candidates if t not in known]
        if remaining_needed > len(pool):
            pool = [t for t in self.unseen if t not in known]
        self.rng.shuffle(pool)
        sampled = known + pool[:remaining_needed]
        return sorted(sampled, key=lambda t: (t.left, t.right))

    def possible_assignments(self, opp_hand_count, max_assignments=2000):
        excluded_union = set()
        for pip_set in self.opp_exclusions.values():
            excluded_union |= pip_set
        pool = [t for t in self.unseen if t not in excluded_union and t not in self.opp_known_hold]
        known = list(self.opp_known_hold)
        needed = opp_hand_count - len(known)
        if needed < 0:
            return [known]
        if needed == 0:
            return [known]
        if needed > len(pool):
            return [known + pool]
        assignments = []
        for combo in itertools.combinations(pool, needed):
            hand = sorted(known + list(combo), key=lambda t: (t.left, t.right))
            assignments.append(hand)
            if len(assignments) >= max_assignments:
                break
        return assignments

    def unseen_count(self):
        return len(self.unseen)

    def __repr__(self):
        return (f"BeliefTracker(unseen={len(self.unseen)}, "
                f"exclusions={{k: {len(v)} for k, v in self.opp_exclusions.items()}}, "
                f"known_hold={len(self.opp_known_hold)})")