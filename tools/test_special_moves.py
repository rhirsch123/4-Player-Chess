import unittest
from threading import RLock
from unittest.mock import patch

try:
    from . import gui as gui_module
    from .engine_client import EngineClient
    from .gui import ChessGui, parse_fen4, square_to_uci
except ImportError:
    import gui as gui_module
    from engine_client import EngineClient
    from gui import ChessGui, parse_fen4, square_to_uci


def build_fen(turn, kingside_rights, queenside_rights, pieces):
    board = [[None for _ in range(14)] for _ in range(14)]
    for (row, col), piece in pieces.items():
        board[row][col] = piece

    ranks = []
    for row in board:
        tokens = []
        empty_count = 0
        for piece in row:
            if piece is None:
                empty_count += 1
                continue
            if empty_count:
                tokens.append(str(empty_count))
                empty_count = 0
            tokens.append(piece)
        if empty_count:
            tokens.append(str(empty_count))
        ranks.append(",".join(tokens))

    return (
        "%s-0,0,0,0-%s-%s-0,0,0,0-0-%s"
        % (turn, kingside_rights, queenside_rights, "/".join(ranks))
    )


PLAYERS = (
    ("R", "r", (13, 7), (0, 1), ((4, 6), (3, 6), (3, 7))),
    ("B", "b", (6, 0), (-1, 0), ((6, 9), (6, 10), (5, 10))),
    ("Y", "y", (0, 6), (0, -1), ((9, 6), (10, 6), (10, 7))),
    ("G", "g", (7, 13), (1, 0), ((6, 4), (6, 3), (5, 3))),
)

PROMOTIONS = {"n": "N", "b": "B", "r": "R", "q": "Q"}

CAPTURE_KNIGHT_SOURCES = {
    "R": ((11, 9), (11, 4)),
    "B": ((5, 1), (8, 1)),
    "Y": ((1, 5), (1, 8)),
    "G": ((8, 12), (5, 12)),
}

EN_PASSANT_CASES = (
    ("R", (12, 6), (10, 6), (11, 6), "B", (12, 5)),
    ("B", (6, 1), (6, 3), (6, 2), "Y", (5, 3)),
    ("Y", (1, 6), (3, 6), (2, 6), "G", (3, 7)),
    ("G", (6, 12), (6, 10), (6, 11), "R", (7, 10)),
)


class _TestValue:
    def __init__(self, value=None):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class _TestWidget:
    def configure(self, **kwargs):
        pass

    def delete(self, *args):
        pass


class SpecialMoveIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.engine = EngineClient.find_default()
        self.engine.start()
        self.addCleanup(self.engine.close)

    def kings(self):
        return {
            home: color + "K"
            for _, color, home, _, _ in PLAYERS
        }

    def make_gui_harness(self, fen):
        self.engine.set_position(fen=fen)
        gui = ChessGui.__new__(ChessGui)
        gui.board = parse_fen4(fen)
        gui.selected = None
        gui.highlighted_destinations = set()
        gui.move_history = []
        gui.legal_moves = set(self.engine.legal_moves())
        gui.base_fen = fen
        gui.current_turn = fen.split("-", 1)[0]
        gui.game_over = False
        gui.engine = self.engine
        gui._engine_lock = RLock()
        gui._search_controls = []
        gui.searching = False
        gui.closing = False
        gui.player_modes = {
            code: _TestValue("Human") for code in ("R", "B", "Y", "G")
        }
        gui.status_var = _TestValue()
        gui.turn_label = _TestWidget()
        gui.move_entry = _TestWidget()
        gui.draw_board = lambda: None
        return gui

    def castle_position(self, player_index):
        code, color, king, step, _ = PLAYERS[player_index]
        pieces = self.kings()
        pieces[(king[0] + 3 * step[0], king[1] + 3 * step[1])] = color + "R"
        pieces[(king[0] - 4 * step[0], king[1] - 4 * step[1])] = color + "R"
        kingside = ["0"] * 4
        queenside = ["0"] * 4
        kingside[player_index] = "1"
        queenside[player_index] = "1"
        return build_fen(code, ",".join(kingside), ",".join(queenside), pieces)

    def castle_move(self, player_index, side):
        _, _, king, step, _ = PLAYERS[player_index]
        direction = step if side == 0 else (-step[0], -step[1])
        destination = (king[0] + 2 * direction[0], king[1] + 2 * direction[1])
        return square_to_uci(*king) + square_to_uci(*destination), destination, direction

    def test_castling_both_directions_for_every_color(self):
        for player_index, (code, color, king, step, _) in enumerate(PLAYERS):
            for side in (0, 1):
                with self.subTest(color=code, side=side):
                    fen = self.castle_position(player_index)
                    move, king_destination, direction = self.castle_move(player_index, side)
                    rook_distance = 3 if side == 0 else 4
                    rook_source = (
                        king[0] + rook_distance * direction[0],
                        king[1] + rook_distance * direction[1],
                    )
                    rook_destination = (
                        king[0] + direction[0],
                        king[1] + direction[1],
                    )
                    gui = self.make_gui_harness(fen)

                    self.assertIn(move, gui.legal_moves)
                    gui.apply_local_move(move)
                    engine_board = parse_fen4(self.engine.get_fen())

                    self.assertEqual(gui.board, engine_board)
                    self.assertEqual(gui.board[king_destination], color + "K")
                    self.assertEqual(gui.board[rook_destination], color + "R")
                    self.assertNotIn(king, gui.board)
                    self.assertNotIn(rook_source, gui.board)
                    self.assertEqual(gui.current_turn, PLAYERS[(player_index + 1) % 4][0])

    def test_castling_requires_the_rook_for_every_color_and_side(self):
        for player_index, (code, color, king, step, _) in enumerate(PLAYERS):
            for side in (0, 1):
                with self.subTest(color=code, side=side):
                    fen = self.castle_position(player_index)
                    fields = fen.split("-")
                    pieces = parse_fen4(fen)
                    rook_distance = 3 if side == 0 else 4
                    missing_rook = (
                        king[0] + (rook_distance if side == 0 else -rook_distance) * step[0],
                        king[1] + (rook_distance if side == 0 else -rook_distance) * step[1],
                    )
                    del pieces[missing_rook]
                    fen = build_fen(
                        code, fields[2], fields[3], pieces
                    )
                    missing_move, _, _ = self.castle_move(player_index, side)
                    other_move, _, _ = self.castle_move(player_index, 1 - side)

                    self.engine.set_position(fen=fen)
                    legal_moves = self.engine.legal_moves()

                    self.assertNotIn(missing_move, legal_moves)
                    self.assertIn(other_move, legal_moves)

    def test_castling_is_not_generated_while_the_king_is_in_check(self):
        checking_rooks = {
            "R": ("bR", (10, 7)),
            "B": ("rR", (6, 4)),
            "Y": ("bR", (3, 6)),
            "G": ("yR", (7, 9)),
        }
        for player_index, (code, _, _, _, _) in enumerate(PLAYERS):
            with self.subTest(color=code):
                fen = self.castle_position(player_index)
                fields = fen.split("-")
                pieces = parse_fen4(fen)
                attacker, square = checking_rooks[code]
                pieces[square] = attacker
                fen = build_fen(code, fields[2], fields[3], pieces)
                castle_moves = {
                    self.castle_move(player_index, side)[0]
                    for side in (0, 1)
                }

                self.engine.set_position(fen=fen)

                self.assertTrue(castle_moves.isdisjoint(self.engine.legal_moves()))

    def test_castling_is_not_generated_through_check(self):
        for side, attacker_square, forbidden_move, allowed_move in (
            (0, (11, 10), "h1j1", "h1f1"),
            (1, (11, 4), "h1f1", "h1j1"),
        ):
            with self.subTest(side=side):
                fen = self.castle_position(0)
                fields = fen.split("-")
                pieces = parse_fen4(fen)
                pieces[attacker_square] = "bB"
                fen = build_fen("R", fields[2], fields[3], pieces)

                self.engine.set_position(fen=fen)
                legal_moves = self.engine.legal_moves()

                self.assertNotIn(forbidden_move, legal_moves)
                self.assertIn(allowed_move, legal_moves)

    def test_all_promotions_and_capture_promotions_for_every_color(self):
        for player_index, (code, color, _, _, promotion_squares) in enumerate(PLAYERS):
            source, quiet_destination, capture_square = promotion_squares
            enemy_color = PLAYERS[(player_index + 1) % 4][1]
            for is_capture in (False, True):
                for suffix, promoted_type in PROMOTIONS.items():
                    with self.subTest(color=code, capture=is_capture, promotion=suffix):
                        pieces = self.kings()
                        pieces[source] = color + "P"
                        if is_capture:
                            pieces[capture_square] = enemy_color + "N"
                            destination = capture_square
                        else:
                            destination = quiet_destination
                        fen = build_fen(code, "0,0,0,0", "0,0,0,0", pieces)
                        move = (
                            square_to_uci(*source)
                            + square_to_uci(*destination)
                            + suffix
                        )
                        gui = self.make_gui_harness(fen)

                        self.assertIn(move, gui.legal_moves)
                        gui.apply_local_move(move)
                        engine_board = parse_fen4(self.engine.get_fen())

                        self.assertEqual(gui.board, engine_board)
                        self.assertEqual(gui.board[destination], color + promoted_type)
                        self.assertNotIn(source, gui.board)
                        self.assertEqual(
                            gui.current_turn,
                            PLAYERS[(player_index + 1) % 4][0],
                        )

    def test_capturing_original_rook_revokes_that_castle_for_every_color(self):
        for player_index, (code, color, king, step, _) in enumerate(PLAYERS):
            attacker_index = (player_index - 1) % 4
            attacker_code, attacker_color = PLAYERS[attacker_index][:2]
            for side in (0, 1):
                with self.subTest(color=code, side=side):
                    pieces = self.kings()
                    kingside_rook = (
                        king[0] + 3 * step[0],
                        king[1] + 3 * step[1],
                    )
                    queenside_rook = (
                        king[0] - 4 * step[0],
                        king[1] - 4 * step[1],
                    )
                    target = kingside_rook if side == 0 else queenside_rook
                    source = CAPTURE_KNIGHT_SOURCES[code][side]
                    pieces[kingside_rook] = color + "R"
                    pieces[queenside_rook] = color + "R"
                    pieces[source] = attacker_color + "N"
                    rights = ["0"] * 4
                    rights[player_index] = "1"
                    fen = build_fen(
                        attacker_code,
                        ",".join(rights),
                        ",".join(rights),
                        pieces,
                    )
                    move = square_to_uci(*source) + square_to_uci(*target)
                    gui = self.make_gui_harness(fen)

                    self.assertIn(move, gui.legal_moves)
                    gui.apply_local_move(move)
                    engine_board = parse_fen4(self.engine.get_fen())
                    captured_castle, _, _ = self.castle_move(player_index, side)
                    other_castle, _, _ = self.castle_move(player_index, 1 - side)

                    self.assertEqual(gui.board, engine_board)
                    self.assertEqual(gui.board[target], attacker_color + "N")
                    self.assertNotIn(captured_castle, gui.legal_moves)
                    self.assertIn(other_castle, gui.legal_moves)

    def test_engine_rejection_does_not_change_gui_board_or_history(self):
        fen = self.castle_position(0)
        gui = self.make_gui_harness(fen)
        original_board = dict(gui.board)
        gui.legal_moves.add("h1g3")

        with patch.object(gui_module.messagebox, "showerror"):
            gui.apply_local_move("h1g3")

        self.assertEqual(gui.board, original_board)
        self.assertEqual(gui.move_history, [])
        self.assertIn("Engine rejected", gui.status_var.value)

    def test_en_passant_capture_for_every_color_pair(self):
        for mover, source, destination, passed, capturer, capture_source in EN_PASSANT_CASES:
            with self.subTest(mover=mover):
                mover_color = dict((code, color) for code, color, *_ in PLAYERS)[mover]
                capturer_color = dict((code, color) for code, color, *_ in PLAYERS)[capturer]
                pieces = self.kings()
                pieces[source] = mover_color + "P"
                pieces[capture_source] = capturer_color + "P"
                fen = build_fen(mover, "0,0,0,0", "0,0,0,0", pieces)
                double_move = square_to_uci(*source) + square_to_uci(*destination)
                en_passant_move = (
                    square_to_uci(*capture_source) + square_to_uci(*passed)
                )
                gui = self.make_gui_harness(fen)

                self.assertIn(double_move, gui.legal_moves)
                gui.apply_local_move(double_move)
                self.assertIn(en_passant_move, gui.legal_moves)
                gui.apply_local_move(en_passant_move)

                engine_board = parse_fen4(self.engine.get_fen())
                self.assertEqual(gui.board, engine_board)
                self.assertEqual(gui.board[passed], capturer_color + "P")
                self.assertNotIn(destination, gui.board)
                self.assertNotIn(capture_source, gui.board)

    def test_en_passant_right_expires_after_the_next_move(self):
        for mover, source, destination, passed, capturer, capture_source in EN_PASSANT_CASES:
            with self.subTest(mover=mover):
                mover_color = dict((code, color) for code, color, *_ in PLAYERS)[mover]
                capturer_color = dict((code, color) for code, color, *_ in PLAYERS)[capturer]
                pieces = self.kings()
                pieces[source] = mover_color + "P"
                pieces[capture_source] = capturer_color + "P"
                fen = build_fen(mover, "0,0,0,0", "0,0,0,0", pieces)
                double_move = square_to_uci(*source) + square_to_uci(*destination)
                en_passant_move = (
                    square_to_uci(*capture_source) + square_to_uci(*passed)
                )
                gui = self.make_gui_harness(fen)

                gui.apply_local_move(double_move)
                other_move = next(
                    move for move in gui.legal_moves if move != en_passant_move
                )
                gui.apply_local_move(other_move)

                self.assertNotIn(en_passant_move, gui.legal_moves)


if __name__ == "__main__":
    unittest.main()
