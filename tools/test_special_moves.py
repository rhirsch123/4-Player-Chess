import unittest

try:
    from .engine_client import EngineClient
except ImportError:
    from engine_client import EngineClient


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


class SpecialMoveGenerationTest(unittest.TestCase):
    def setUp(self):
        self.engine = EngineClient.find_default()
        self.engine.start()
        self.addCleanup(self.engine.close)

    def test_red_castling_moves_are_generated(self):
        pieces = {
            (13, 7): "rK",
            (13, 3): "rR",
            (13, 10): "rR",
            (6, 0): "bK",
            (0, 6): "yK",
            (7, 13): "gK",
        }
        fen = build_fen("R", "1,0,0,0", "1,0,0,0", pieces)

        self.engine.set_position(fen=fen)
        moves = self.engine.legal_moves()

        self.assertIn("h1j1", moves)
        self.assertIn("h1f1", moves)

    def test_red_pawn_promotion_choices_are_generated(self):
        pieces = {
            (13, 7): "rK",
            (6, 0): "bK",
            (0, 6): "yK",
            (7, 13): "gK",
            (4, 0): "rP",
        }
        fen = build_fen("R", "0,0,0,0", "0,0,0,0", pieces)

        self.engine.set_position(fen=fen)
        moves = self.engine.legal_moves()

        self.assertTrue(
            {"a10a11n", "a10a11b", "a10a11r", "a10a11q"}.issubset(moves)
        )


if __name__ == "__main__":
    unittest.main()
