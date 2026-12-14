"""
decision_engine.py — DecisionEngine module.

Hybrid stage-based move recommendation:
  - Opening:  fast heuristic scoring.
  - Midgame:  Determinized MCTS over belief-consistent opponent hands.
  - Endgame:  Minimax with alpha-beta over exact hidden-tile assignments.
"""

from __future__ import annotations
from typing import Optional
import math
import random

from game_state import GameState, Tile, ALL_TILES, tile_from_str
from belief_tracker import BeliefTracker

W_HEAVY = 2.0
W_BLOCK = 3.0
W_FISH = 4.0
W_ZEROZERO = 5.0
W_SPINNER = 1.5
W_MATCH = 1.0

MCTS_ITERATIONS = 150
MCTS_EXPLORATION = 1.414
ROLLOUT_LIMIT = 100


class MoveScore:
    __slots__ = ("tile", "end_id", "heuristic", "win_prob", "expected_pts", "rationale")

    def __init__(self, tile, end_id, heuristic=0.0, win_prob=0.5, expected_pts=0.0, rationale=""):
        self.tile = tile
        self.end_id = end_id
        self.heuristic = heuristic
        self.win_prob = win_prob
        self.expected_pts = expected_pts
        self.rationale = rationale

    def __repr__(self):
        return (f"MoveScore({self.tile} on end {self.end_id}, "
                f"heur={self.heuristic:.2f}, win={self.win_prob:.2f}, "
                f"exp_pts={self.expected_pts:+.1f})")

def detect_stage(gs, belief):
    unknown_total = belief.unseen_count() + gs.opp_hand_count
    drawable = gs.drawable_count()
    tiles_played = gs._tiles_played_this_round
    if drawable == 0 or unknown_total <= 3:
        return "endgame"
    if drawable > 8 and tiles_played < 4:
        return "opening"
    return "midgame"


def heuristic_score(gs, belief, tile, end_id, open_end_value):
    score = 0.0
    reasons = []
    heavy = tile.points
    score += W_HEAVY * (heavy / 12.0)
    if heavy >= 9:
        reasons.append(f"sheds heavy {tile}")
    # First move of round: no open end yet
    if open_end_value is None:
        if tile.is_double:
            score += W_SPINNER * 0.5
            reasons.append("opens with double (spinner)")
        return score, "; ".join(reasons) if reasons else "opening move"
    blocked_value = False
    for pip, excluded in belief.opp_exclusions.items():
        if pip == open_end_value and excluded:
            blocked_value = True
            break
    if blocked_value:
        score += W_BLOCK
        reasons.append(f"plays on passed pip {open_end_value}")
    if tile.left == 0 and tile.right == 0:
        score += W_ZEROZERO * 0.5
        reasons.append("sheds 0:0 (avoids -10 if lost)")
    if tile.is_double:
        matching_in_hand = sum(1 for t in gs.my_hand if t.matches(tile.left) and t is not tile)
        if matching_in_hand >= 2:
            score += W_SPINNER
            reasons.append("opens spinner with control tiles")
        else:
            score -= W_SPINNER * 0.5
            reasons.append("opens spinner but weak control")
    current_values = gs.open_end_values()
    other_pip = tile.other_end(open_end_value)
    new_values = [v for v in current_values if v != open_end_value] + [other_pip]
    if tile.is_double:
        new_values = [v for v in current_values if v != open_end_value] + [tile.left] * 4
    diversity = len(set(new_values))
    score += 0.5 * diversity
    if diversity >= 3:
        reasons.append("keeps diverse open ends")
    if gs.my_score >= gs.match_target - 30 or gs.opp_score >= gs.match_target - 30:
        if heavy <= 6:
            score += W_MATCH
            reasons.append("safe low-pip move near match target")
    return score, "; ".join(reasons) if reasons else "balanced move"

class MCTSNode:
    __slots__ = ("gs", "parent", "move", "children", "visits", "wins", "total_pts", "untried")

    def __init__(self, gs, parent=None, move=None):
        self.gs = gs
        self.parent = parent
        self.move = move
        self.children = []
        self.visits = 0
        self.wins = 0.0
        self.total_pts = 0.0
        self.untried = None

def mcts_search(gs, belief, iterations=MCTS_ITERATIONS, rng=None):
    if rng is None:
        rng = random.Random()
    move_stats = {}
    move_pts = {}
    legal = gs.legal_moves(gs.my_hand)
    if not legal:
        return {}
    for _ in range(iterations):
        opp_hand = belief.sample_opp_hand(gs.opp_hand_count)
        det_gs = gs.clone()
        if hasattr(det_gs, "_opp_hand_tiles"):
            det_gs._opp_hand_tiles = opp_hand
        root = MCTSNode(det_gs)
        for _ in range(16):
            if root.untried is None:
                root.untried = list(root.gs.legal_moves(root.gs.my_hand))
            _mcts_iterate(root, rng)
        for child in root.children:
            if child.move is None:
                continue
            key = child.move
            wp = child.wins / child.visits if child.visits else 0.5
            avg_pts = child.total_pts / child.visits if child.visits else 0.0
            move_stats.setdefault(key, []).append(wp)
            move_pts.setdefault(key, []).append(avg_pts)
    result = {}
    for key in move_stats:
        result[key] = sum(move_stats[key]) / len(move_stats[key])
    return result

def _mcts_iterate(node, rng):
    current = node
    while current.untried is not None and len(current.untried) == 0 and current.children:
        current = _select_child(current, rng)
    if current.untried is None:
        current.untried = list(current.gs.legal_moves(current.gs.my_hand))
    if current.untried:
        move = current.untried.pop(rng.randrange(len(current.untried)))
        new_gs = current.gs.clone()
        _apply_move(new_gs, move, "me", rng)
        child = MCTSNode(new_gs, parent=current, move=move)
        current.children.append(child)
        current = child
    result_wp, result_pts = _rollout(current.gs, rng)
    while current is not None:
        current.visits += 1
        current.wins += result_wp
        current.total_pts += result_pts
        current = current.parent


def _select_child(node, rng):
    best = None
    best_val = -1.0
    log_visits = math.log(node.visits) if node.visits > 0 else 0.0
    for child in node.children:
        if child.visits == 0:
            return child
        uct = (child.wins / child.visits) + MCTS_EXPLORATION * math.sqrt(log_visits / child.visits)
        if uct > best_val:
            best_val = uct
            best = child
    return best


def _apply_move(gs, move, player, rng):
    tile, end_id = move
    end_val = None
    for e in gs.open_ends:
        if e.end_id == end_id:
            end_val = e.value
            break
    if end_val is None:
        return
    gs.play_tile(tile, end_id, player)
    if gs.round_over:
        return
    next_player = "opp" if player == "me" else "me"
    gs.current_player = next_player
    if next_player == "me":
        return
    opp_hand = getattr(gs, "_opp_hand_tiles", [])
    opp_moves = gs.legal_moves(opp_hand)
    if opp_moves:
        opp_moves.sort(key=lambda m: -m[0].points)
        ot, oe = opp_moves[0]
        gs.play_tile(ot, oe, "opp")
        if ot in opp_hand:
            opp_hand.remove(ot)
    else:
        _opponent_draw_and_play(gs, rng)


def _opponent_draw_and_play(gs, rng):
    opp_hand = getattr(gs, "_opp_hand_tiles", [])
    drawn_playable = None
    while gs.drawable_count() > 0:
        drawn = gs.draw_tile()
        if drawn is None:
            break
        opp_hand.append(drawn)
        if any(drawn.matches(e.value) for e in gs.open_ends):
            drawn_playable = drawn
            break
    if drawn_playable:
        for e in gs.open_ends:
            if drawn_playable.matches(e.value):
                gs.play_tile(drawn_playable, e.end_id, "opp")
                opp_hand.remove(drawn_playable)
                break

def _rollout(gs, rng):
    max_steps = 200
    steps = 0
    while not gs.round_over and steps < max_steps:
        steps += 1
        if gs.current_player == "me":
            moves = gs.legal_moves(gs.my_hand)
            if moves:
                moves.sort(key=lambda m: -(m[0].points + rng.random()))
                tile, end_id = moves[0]
                gs.play_tile(tile, end_id, "me")
            else:
                _my_draw_and_play(gs, rng)
                if gs.round_over:
                    break
                gs.current_player = "opp"
        else:
            opp_hand = getattr(gs, "_opp_hand_tiles", [])
            moves = gs.legal_moves(opp_hand)
            if moves:
                moves.sort(key=lambda m: -(m[0].points + rng.random()))
                tile, end_id = moves[0]
                gs.play_tile(tile, end_id, "opp")
                if tile in opp_hand:
                    opp_hand.remove(tile)
            else:
                _opponent_draw_and_play(gs, rng)
                if gs.round_over:
                    break
                gs.current_player = "me"
    if not gs.round_over:
        my_total = sum(t.points for t in gs.my_hand)
        opp_hand = getattr(gs, "_opp_hand_tiles", [])
        opp_total = sum(t.points for t in opp_hand)
        if my_total <= opp_total:
            return 0.5, float(opp_total - my_total)
        return 0.5, float(opp_total - my_total)
    pts_me, pts_opp = gs.my_score, gs.opp_score
    win = 1.0 if pts_me > 0 else (0.5 if pts_me == pts_opp else 0.0)
    return win, float(pts_me - pts_opp)


def _my_draw_and_play(gs, rng):
    while gs.drawable_count() > 0:
        drawn = gs.draw_tile()
        if drawn is None:
            break
        gs.my_hand.append(drawn)
        if any(drawn.matches(e.value) for e in gs.open_ends):
            playable_moves = gs.legal_moves(gs.my_hand)
            if playable_moves:
                tile, end_id = playable_moves[0]
                gs.play_tile(tile, end_id, "me")
            return

def _round_terminal_value(gs) -> float:
    """Evaluation of a completed round from my perspective (+ = good for me)."""
    if not gs.round_over:
        return 0.0
    pts_me, pts_opp = gs.my_score, gs.opp_score
    # We only care about points awarded THIS round, but score_round adds to totals.
    # Recompute: use round delta stored externally? Simpler: return sign of round winner.
    if gs.round_winner == "me":
        return 1.0
    if gs.round_winner == "opp":
        return -1.0
    return 0.0


def _opponent_has_move(gs, opp_hand) -> bool:
    return gs.has_legal_move(opp_hand)


def _simulate_opponent_response(gs, opp_hand, rng):
    moves = gs.legal_moves(opp_hand)
    if moves:
        moves.sort(key=lambda m: -m[0].points)
        tile, end_id = moves[0]
        gs.play_tile(tile, end_id, "opp")
        if tile in opp_hand:
            opp_hand.remove(tile)
        gs.current_player = "me"
    else:
        drawn_playable = None
        while gs.drawable_count() > 0:
            drawn = gs.draw_tile()
            if drawn is None:
                break
            opp_hand.append(drawn)
            if any(drawn.matches(e.value) for e in gs.open_ends):
                drawn_playable = drawn
                break
        if drawn_playable:
            for e in gs.open_ends:
                if drawn_playable.matches(e.value):
                    gs.play_tile(drawn_playable, e.end_id, "opp")
                    opp_hand.remove(drawn_playable)
                    break
        gs.current_player = "me"
    return gs, opp_hand


def minimax_endgame(gs, belief, depth_limit=12, rng=None):
    """
    Exact minimax with alpha-beta over all belief-consistent opponent hands.
    Returns (best_move, best_value).
    """
    if rng is None:
        rng = random.Random()
    legal = gs.legal_moves(gs.my_hand)
    if not legal:
        return None, 0.0
    assignments = belief.possible_assignments(gs.opp_hand_count)
    if not assignments:
        assignments = [belief.sample_opp_hand(gs.opp_hand_count)]
    best_move = None
    best_value = -math.inf
    for move in legal:
        total_value = 0.0
        for opp_hand in assignments:
            trial_gs = gs.clone()
            trial_gs._opp_hand_tiles = list(opp_hand)
            tile, end_id = move
            # Apply my move
            trial_gs.play_tile(tile, end_id, "me")
            # Minimax: opponent minimizes my value
            val = _min_value(trial_gs, list(opp_hand), rng, -math.inf, math.inf, 0, depth_limit)
            total_value += val
        avg_value = total_value / len(assignments)
        if avg_value > best_value:
            best_value = avg_value
            best_move = move
    return best_move, best_value


def _min_value(gs, opp_hand, rng, alpha, beta, depth, depth_limit):
    if gs.round_over or depth >= depth_limit:
        return _round_terminal_value(gs)
    # Opponent's turn: they minimize my outcome
    if gs.current_player != "opp":
        gs.current_player = "opp"
    moves = gs.legal_moves(opp_hand)
    if not moves:
        # Opponent draws / passes
        _opponent_draw_and_play(gs, rng)
        if gs.round_over:
            return _round_terminal_value(gs)
        gs.current_player = "me"
        return _max_value(gs, opp_hand, rng, alpha, beta, depth + 1, depth_limit)
    value = math.inf
    for tile, end_id in moves:
        child_gs = gs.clone()
        child_opp = list(opp_hand)
        child_gs.play_tile(tile, end_id, "opp")
        if tile in child_opp:
            child_opp.remove(tile)
        child_gs.current_player = "me"
        value = min(value, _max_value(child_gs, child_opp, rng, alpha, beta, depth + 1, depth_limit))
        beta = min(beta, value)
        if beta <= alpha:
            break
    return value


def _max_value(gs, opp_hand, rng, alpha, beta, depth, depth_limit):
    if gs.round_over or depth >= depth_limit:
        return _round_terminal_value(gs)
    if gs.current_player != "me":
        gs.current_player = "me"
    moves = gs.legal_moves(gs.my_hand)
    if not moves:
        _my_draw_and_play(gs, rng)
        if gs.round_over:
            return _round_terminal_value(gs)
        gs.current_player = "opp"
        return _min_value(gs, opp_hand, rng, alpha, beta, depth + 1, depth_limit)
    value = -math.inf
    for tile, end_id in moves:
        child_gs = gs.clone()
        child_gs.play_tile(tile, end_id, "me")
        child_gs.current_player = "opp"
        value = max(value, _min_value(child_gs, opp_hand, rng, alpha, beta, depth + 1, depth_limit))
        alpha = max(alpha, value)
        if beta <= alpha:
            break
    return value

class DecisionEngine:
    def __init__(self, match_target=150):
        self.match_target = match_target
        self.rng = random.Random()

    def recommend_move(self, gs, belief):
        """
        Return (best_move, MoveScore list ranked, stage, rationale_summary).
        best_move = (tile, end_id) or None if no legal move.
        """
        stage = detect_stage(gs, belief)
        legal = gs.legal_moves(gs.my_hand)
        if not legal:
            return None, [], stage, "No legal move available."

        scored: list[MoveScore] = []

        if stage == "opening":
            for tile, end_id in legal:
                end_val = next((e.value for e in gs.open_ends if e.end_id == end_id), None)
                h, reason = heuristic_score(gs, belief, tile, end_id, end_val)
                scored.append(MoveScore(tile, end_id, heuristic=h, rationale=reason))
            scored.sort(key=lambda m: -m.heuristic)
            best = scored[0]
            return (best.tile, best.end_id), scored, stage, best.rationale

        elif stage == "endgame":
            best_move, best_val = minimax_endgame(gs, belief, rng=self.rng)
            # Build scored list with heuristics as fallback ranking
            for tile, end_id in legal:
                end_val = next((e.value for e in gs.open_ends if e.end_id == end_id), None)
                h, reason = heuristic_score(gs, belief, tile, end_id, end_val)
                wp = 0.9 if (tile, end_id) == best_move else 0.4
                scored.append(MoveScore(tile, end_id, heuristic=h, win_prob=wp, rationale=reason))
            scored.sort(key=lambda m: -m.win_prob)
            rationale = f"Endgame exact minimax: value={best_val:+.2f}"
            return (best_move[0], best_move[1]), scored, stage, rationale

        else:  # midgame
            mcts_results = mcts_search(gs, belief, iterations=MCTS_ITERATIONS, rng=self.rng)
            for tile, end_id in legal:
                end_val = next((e.value for e in gs.open_ends if e.end_id == end_id), None)
                h, reason = heuristic_score(gs, belief, tile, end_id, end_val)
                wp = mcts_results.get((tile, end_id), 0.5)
                exp_pts = wp * 5.0 - 2.5  # rough expected points
                scored.append(MoveScore(tile, end_id, heuristic=h, win_prob=wp,
                                        expected_pts=exp_pts, rationale=reason))
            scored.sort(key=lambda m: -(m.win_prob * 0.7 + m.heuristic * 0.3))
            best = scored[0]
            rationale = (f"MCTS win_prob={best.win_prob:.2f}; {best.rationale}")
            return (best.tile, best.end_id), scored, stage, rationale