import unittest

try:
    from .gui import game_status_message
    from .engine_client import EngineClient
    from .test_special_moves import build_fen
except ImportError:
    from gui import game_status_message
    from engine_client import EngineClient
    from test_special_moves import build_fen


class GuiEngineSequenceTest(unittest.TestCase):
    def setUp(self):
        self.engine = EngineClient.find_default()
        self.engine.start()
        self.addCleanup(self.engine.close)

    def test_g2g4_b7d7_reaches_yellow_with_moves(self):
        self.engine.set_position(moves=["g2g4", "b7d7"])

        self.assertEqual(self.engine.get_turn(), "Y")
        moves = self.engine.legal_moves()
        self.assertGreater(len(moves), 0)
        self.assertIn("g13g12", moves)
        self.assertIn("g13g11", moves)

    def test_game_status_changes_to_checkmate_on_the_mated_players_turn(self):
        pieces = {
            (6, 0): "bK",
            (0, 6): "yK",
            (7, 13): "gK",
            (13, 7): "rK",
            (7, 2): "rQ",
            (9, 0): "rR",
        }
        fen = build_fen("R", "0,0,0,0", "0,0,0,0", pieces)

        self.engine.set_position(fen=fen)
        self.assertEqual(self.engine.game_status(), "ongoing")
        self.assertIn("c7c8", self.engine.legal_moves())

        blue_to_move_fen = "B" + fen[1:]
        self.engine.set_position(fen=blue_to_move_fen)
        self.assertEqual(self.engine.game_status(), "check")
        self.assertGreater(len(self.engine.legal_moves()), 0)

        self.engine.set_position(fen=fen, moves=["c7c8"])
        self.assertEqual(self.engine.get_turn(), "B")
        self.assertEqual(self.engine.legal_moves(), [])
        self.assertEqual(self.engine.game_status(), "checkmate")
        self.assertEqual(
            game_status_message("checkmate", "B"),
            "Checkmate! Blue is checkmated. Red and Yellow win.",
        )

    def test_game_status_reports_stalemate_as_a_draw(self):
        pieces = {
            (6, 0): "bK",
            (0, 6): "yK",
            (3, 13): "gK",
            (13, 7): "rK",
        }
        for row in (5, 6, 7):
            for col in range(14):
                if (row, col) != (6, 0):
                    pieces[(row, col)] = "bP"
        fen = build_fen("B", "0,0,0,0", "0,0,0,0", pieces)

        self.engine.set_position(fen=fen)

        self.assertEqual(self.engine.legal_moves(), [])
        self.assertEqual(self.engine.game_status(), "stalemate")
        self.assertEqual(
            game_status_message("stalemate", "B"),
            "Draw by stalemate: Blue has no legal moves.",
        )


if __name__ == "__main__":
    unittest.main()
