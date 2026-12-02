from types import SimpleNamespace
from queue import Queue
from threading import RLock
import unittest
from unittest.mock import Mock, patch

try:
    from . import gui as gui_module
    from .gui import (
        ENGINE_MOVE_DELAY_MS,
        START_FEN,
        ChessGui,
        default_player_modes,
        game_status_message,
        parse_fen4,
        should_search_for_turn,
    )
    from .engine_client import EngineClient, EngineClientError
    from .test_special_moves import build_fen
except ImportError:
    import gui as gui_module
    from gui import (
        ENGINE_MOVE_DELAY_MS,
        START_FEN,
        ChessGui,
        default_player_modes,
        game_status_message,
        parse_fen4,
        should_search_for_turn,
    )
    from engine_client import EngineClient, EngineClientError
    from test_special_moves import build_fen


class _TestValue:
    def __init__(self, value=None):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class _TestWidget:
    def configure(self, **kwargs):
        if "state" in kwargs:
            self.state = kwargs["state"]

    def delete(self, *args):
        pass


class _TestRoot:
    def after(self, delay, callback, *args):
        self.pending = (delay, callback, args)


class EngineSearchProtocolTest(unittest.TestCase):
    def setUp(self):
        self.engine = EngineClient("")

    def test_search_reads_bestmove_after_search_info(self):
        with patch.object(self.engine, "_send") as send:
            with patch.object(
                self.engine,
                "_read_response_line",
                side_effect=["info depth 1 score cp 0 nodes 20", "bestmove g13g12"],
            ):
                self.assertEqual(self.engine.search(1), "g13g12")

        send.assert_called_once_with("go depth 1")

    def test_search_rejects_missing_or_malformed_bestmove(self):
        responses = (
            "bestmove",
            "bestmove invalid",
            "bestmove a0b2",
            "bestmove e2e4 ponder e7e5",
        )
        for response in responses:
            with self.subTest(response=response):
                with patch.object(self.engine, "_send"):
                    with patch.object(
                        self.engine,
                        "_read_response_line",
                        return_value=response,
                    ):
                        with self.assertRaises(EngineClientError):
                            self.engine.search(2)

    def test_search_reports_no_legal_move(self):
        with patch.object(self.engine, "_send"):
            with patch.object(
                self.engine,
                "_read_response_line",
                return_value="bestmove 0000",
            ):
                with self.assertRaisesRegex(EngineClientError, "no legal move"):
                    self.engine.search(1)

    def test_search_validates_depth_before_sending(self):
        for depth in (0, 65, True, 1.5):
            with self.subTest(depth=depth):
                with patch.object(self.engine, "_send") as send:
                    with self.assertRaises(EngineClientError):
                        self.engine.search(depth)
                send.assert_not_called()


class PlayerControlTest(unittest.TestCase):
    def test_player_modes_default_to_human_and_are_independent(self):
        modes = {
            code: _TestValue(mode)
            for code, mode in default_player_modes().items()
        }

        self.assertEqual(
            {code: mode.get() for code, mode in modes.items()},
            {"R": "Human", "B": "Human", "Y": "Human", "G": "Human"},
        )

        modes["Y"].set("Engine")
        self.assertTrue(should_search_for_turn(False, "Y", modes))
        self.assertFalse(should_search_for_turn(False, "R", modes))
        self.assertFalse(should_search_for_turn(True, "Y", modes))

    def test_gui_rejects_invalid_search_depth(self):
        gui = ChessGui.__new__(ChessGui)
        gui.searching = False
        gui.closing = False
        gui.game_over = False
        gui.current_turn = "R"
        gui.player_modes = {"R": _TestValue("Engine")}
        gui.engine = SimpleNamespace(process=Mock())
        gui.engine.process.poll.return_value = None
        gui.search_depth_entry = _TestValue("0")
        gui.status_var = _TestValue()
        gui.engine_status_var = _TestValue()
        gui._search_controls = []

        with patch.object(gui_module.messagebox, "showerror") as showerror:
            gui._maybe_start_engine_turn()

        self.assertFalse(gui.searching)
        showerror.assert_called_once()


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

    def test_search_returns_a_legal_move_from_the_engine(self):
        self.engine.set_position()
        legal_moves = self.engine.legal_moves()

        self.assertIn(self.engine.search(1), legal_moves)

    def test_automatic_engine_turn_is_accepted_and_boards_agree(self):
        self.engine.set_position(fen=START_FEN)
        gui = ChessGui.__new__(ChessGui)
        gui.board = parse_fen4(START_FEN)
        gui.selected = None
        gui.highlighted_destinations = set()
        gui.move_history = []
        gui.legal_moves = set()
        gui.base_fen = START_FEN
        gui.current_turn = "R"
        gui.game_over = False
        gui.engine = self.engine
        gui._engine_lock = RLock()
        gui._search_results = Queue()
        search_control = _TestWidget()
        gui._search_controls = [(search_control, "normal")]
        gui.searching = False
        gui.close_after_search = False
        gui.closing = False
        gui.player_modes = {
            code: _TestValue("Engine" if code == "R" else "Human")
            for code in ("R", "B", "Y", "G")
        }
        gui.search_depth_entry = _TestValue("1")
        gui.status_var = _TestValue()
        gui.engine_status_var = _TestValue()
        gui.turn_label = _TestWidget()
        gui.move_entry = _TestWidget()
        gui.root = _TestRoot()
        gui.draw_board = lambda: None

        gui.sync_engine_state()
        self.assertTrue(gui.searching)
        self.assertEqual(search_control.state, "disabled")
        result = gui._search_results.get(timeout=10)
        gui._handle_engine_search_result(result)

        self.assertEqual(gui.move_history, [])
        self.assertEqual(search_control.state, "disabled")
        delay, callback, args = gui.root.pending
        self.assertEqual(delay, ENGINE_MOVE_DELAY_MS)
        callback(*args)

        self.assertEqual(len(gui.move_history), 1)
        self.assertEqual(gui.board, parse_fen4(self.engine.get_fen()))
        self.assertEqual(search_control.state, "normal")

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
