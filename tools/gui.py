import re
from queue import Empty, Queue
from threading import RLock, Thread
import tkinter as tk
from tkinter import messagebox
from tkinter import simpledialog
from tkinter import ttk
from typing import Dict, Optional, Tuple

try:
    from .engine_client import EngineClient, EngineClientError, MAX_SEARCH_DEPTH
except ImportError:
    from engine_client import EngineClient, EngineClientError, MAX_SEARCH_DEPTH


BOARD_SIZE = 14
CELL_SIZE = 48
HIDDEN_COLOR = "#dfe3e8"
MARGIN = 24
COORD_COLOR = "#555555"

START_FEN = (
    "R-0,0,0,0-1,1,1,1-1,1,1,1-0,0,0,0-0-"
    "3,yR,yN,yB,yK,yQ,yB,yN,yR,3/"
    "3,yP,yP,yP,yP,yP,yP,yP,yP,3/"
    "14/"
    "bR,bP,10,gP,gR/"
    "bN,bP,10,gP,gN/"
    "bB,bP,10,gP,gB/"
    "bK,bP,10,gP,gQ/"
    "bQ,bP,10,gP,gK/"
    "bB,bP,10,gP,gB/"
    "bN,bP,10,gP,gN/"
    "bR,bP,10,gP,gR/"
    "14/"
    "3,rP,rP,rP,rP,rP,rP,rP,rP,3/"
    "3,rR,rN,rB,rQ,rK,rB,rN,rR,3"
)

PIECE_TEXT = {
    "P": "\u265F",
    "N": "\u265E",
    "B": "\u265D",
    "R": "\u265C",
    "Q": "\u265B",
    "K": "\u265A",
}

PIECE_COLOR = {
    "r": "#e74c3c",
    "b": "#4d78ff",
    "y": "#f1c40f",
    "g": "#27ae60",
}

PLAYER_NAMES = {"R": "Red", "B": "Blue", "Y": "Yellow", "G": "Green"}
PLAYER_MODES = ("Human", "Engine")
ENGINE_MOVE_DELAY_MS = 500


Square = Tuple[int, int]
Board = Dict[Square, str]


def default_player_modes() -> Dict[str, str]:
    return {code: "Human" for code in PLAYER_NAMES}


def should_search_for_turn(
    game_over: bool,
    turn_code: str,
    player_modes: Dict[str, tk.StringVar],
) -> bool:
    mode = player_modes.get(turn_code)
    return not game_over and mode is not None and mode.get() == "Engine"


def valid_square(row: int, col: int) -> bool:
    return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE and (
        (row >= 3 and row <= 10) or (col >= 3 and col <= 10)
    )


def parse_fen4(fen: str) -> Board:
    fields = fen.split("-")
    if len(fields) != 7:
        raise ValueError("Expected a seven-field FEN4 position")

    board: Board = {}
    ranks = fields[6].split("/")
    if len(ranks) != BOARD_SIZE:
        raise ValueError("FEN4 board must contain 14 ranks")

    for row, rank in enumerate(ranks):
        col = 0
        for token in rank.split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit():
                col += int(token)
            elif token == "x":
                col += 1
            elif len(token) == 2 and token[0] in PIECE_COLOR and token[1] in PIECE_TEXT:
                if col >= BOARD_SIZE:
                    raise ValueError("Piece lies outside the board")
                board[(row, col)] = token
                col += 1
            else:
                raise ValueError("Unrecognized FEN4 board token: " + token)

            if col > BOARD_SIZE:
                raise ValueError("Rank extends beyond the board")

    return board


def square_to_uci(row: int, col: int) -> str:
    return chr(ord("a") + col) + str(BOARD_SIZE - row)


def uci_to_square(move_part: str) -> Optional[Square]:
    if len(move_part) < 2:
        return None

    col = ord(move_part[0].lower()) - ord("a")
    rank_text = move_part[1:]
    if not rank_text.isdigit():
        return None

    rank = int(rank_text)
    if not 1 <= rank <= BOARD_SIZE:
        return None

    row = BOARD_SIZE - rank
    if valid_square(row, col):
        return (row, col)
    return None


def parse_uci_move(move: str) -> Optional[Tuple[Square, Square, str]]:
    match = re.fullmatch(r"([a-n])(1[0-4]|[1-9])([a-n])(1[0-4]|[1-9])([nbrq]?)", move.lower())
    if not match:
        return None

    source = uci_to_square(match.group(1) + match.group(2))
    destination = uci_to_square(match.group(3) + match.group(4))
    if source is None or destination is None:
        return None
    return source, destination, match.group(5)


def legal_destinations_for(source: Square, moves: set[str]) -> set[Square]:
    return {
        parsed[1]
        for move in moves
        if (parsed := parse_uci_move(move)) is not None and parsed[0] == source
    }


def legal_moves_between(source: Square, destination: Square, moves: set[str]) -> list[str]:
    return [
        move
        for move in moves
        if (parsed := parse_uci_move(move)) is not None
        and parsed[0] == source
        and parsed[1] == destination
    ]


def game_status_message(status: str, turn_code: str) -> Optional[str]:
    player_names = {"R": "Red", "B": "Blue", "Y": "Yellow", "G": "Green"}
    if status == "checkmate":
        winning_team = (
            "Blue and Green" if turn_code in {"R", "Y"} else "Red and Yellow"
        )
        return (
            "Checkmate! %s is checkmated. %s win."
            % (player_names[turn_code], winning_team)
        )
    if status == "stalemate":
        return "Draw by stalemate: %s has no legal moves." % player_names[turn_code]
    if status == "check":
        return "Check! %s is in check." % player_names[turn_code]
    return None


def apply_move_to_board(board: Board, move_text: str, turn_code: str) -> Board:
    parsed_move = parse_uci_move(move_text)
    if parsed_move is None:
        raise ValueError("Invalid UCI move: " + move_text)
    source, destination, promotion = parsed_move

    piece = board.get(source)
    if not piece:
        raise ValueError("The source square is empty.")

    updated_board = board.copy()
    moved_piece = piece[0] + promotion.upper() if promotion else piece
    rook_move: Optional[Tuple[Square, Square, str]] = None

    if piece[1] == "K":
        castle_step = {
            "r": (0, 1),
            "b": (-1, 0),
            "y": (0, -1),
            "g": (1, 0),
        }[piece[0]]
        delta = (destination[0] - source[0], destination[1] - source[1])
        if delta == (2 * castle_step[0], 2 * castle_step[1]):
            direction = castle_step
            rook_distance = 3
        elif delta == (-2 * castle_step[0], -2 * castle_step[1]):
            direction = (-castle_step[0], -castle_step[1])
            rook_distance = 4
        else:
            direction = None
            rook_distance = 0

        if direction:
            rook_source = (
                source[0] + rook_distance * direction[0],
                source[1] + rook_distance * direction[1],
            )
            rook_destination = (
                source[0] + direction[0],
                source[1] + direction[1],
            )
            rook_piece = board.get(rook_source)
            if not rook_piece or rook_piece != piece[0] + "R":
                raise ValueError("Castling move is missing its rook.")
            rook_move = (rook_source, rook_destination, rook_piece)

    if (
        piece[1] == "P"
        and source[0] != destination[0]
        and source[1] != destination[1]
        and destination not in board
    ):
        previous_mover = {"R": "g", "B": "r", "Y": "b", "G": "y"}[turn_code]
        pawn_step = {
            "r": (-1, 0),
            "b": (0, 1),
            "y": (1, 0),
            "g": (0, -1),
        }[previous_mover]
        captured_square = (
            destination[0] + pawn_step[0],
            destination[1] + pawn_step[1],
        )
        if board.get(captured_square) != previous_mover + "P":
            raise ValueError("En-passant capture is missing the double-moved pawn.")
        del updated_board[captured_square]

    del updated_board[source]
    updated_board[destination] = moved_piece
    if rook_move:
        rook_source, rook_destination, rook_piece = rook_move
        del updated_board[rook_source]
        updated_board[rook_destination] = rook_piece
    return updated_board


class ChessGui:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("4-Player Chess - Board Viewer")
        self.root.resizable(False, False)

        self.board: Board = {}
        self.selected: Optional[Square] = None
        self.move_count = 0
        self.engine = EngineClient.find_default()
        self._engine_lock = RLock()
        self._search_results: Queue[Tuple[Optional[str], Optional[str]]] = Queue()
        self._search_controls: list[Tuple[tk.Widget, str]] = []
        self.searching = False
        self.close_after_search = False
        self.closing = False
        self.player_modes = {
            code: tk.StringVar(value=mode)
            for code, mode in default_player_modes().items()
        }
        self.move_history: list[str] = []
        self.legal_moves: set[str] = set()
        self.base_fen = START_FEN
        self.current_turn = "R"
        self.highlighted_destinations: set[Square] = set()
        self.game_over = False

        self._build_layout()
        self.load_fen(START_FEN)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(50, self._poll_engine_search)

    def _build_layout(self) -> None:
        outer = ttk.Frame(self.root, padding=10)
        outer.grid(row=0, column=0, sticky="nsew")

        board_width = BOARD_SIZE * CELL_SIZE
        board_height = BOARD_SIZE * CELL_SIZE
        self.canvas = tk.Canvas(
            outer,
            width=board_width + 2 * MARGIN,
            height=board_height + 2 * MARGIN,
            background=HIDDEN_COLOR,
            highlightthickness=1,
            highlightbackground="#7f8c8d",
        )
        self.canvas.grid(row=0, column=0, rowspan=6)
        self.canvas.bind("<Button-1>", self.on_board_click)

        controls = ttk.Frame(outer, width=280, height=board_height + 2 * MARGIN)
        controls.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        controls.grid_propagate(False)

        ttk.Label(controls, text="Turn").grid(row=0, column=0, sticky="w")
        self.turn_label = ttk.Label(controls, text="Red", font=("TkDefaultFont", 11, "bold"))
        self.turn_label.grid(row=0, column=1, sticky="w", padx=(8, 0))

        player_frame = ttk.LabelFrame(controls, text="Players", padding=(6, 3))
        player_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        for index, (code, name) in enumerate(PLAYER_NAMES.items()):
            row = index // 2
            column = (index % 2) * 2
            ttk.Label(player_frame, text=name).grid(
                row=row, column=column, sticky="w", padx=(0, 3)
            )
            player_mode = ttk.Combobox(
                player_frame,
                textvariable=self.player_modes[code],
                values=PLAYER_MODES,
                state="readonly",
                width=8,
            )
            player_mode.grid(row=row, column=column + 1, sticky="ew", padx=(0, 6))
            player_mode.bind("<<ComboboxSelected>>", self.on_player_mode_changed)
            self._search_controls.append((player_mode, "readonly"))
        player_frame.columnconfigure(1, weight=1)
        player_frame.columnconfigure(3, weight=1)

        ttk.Label(controls, text="Search depth (1-%d)" % MAX_SEARCH_DEPTH).grid(
            row=2, column=0, sticky="w", pady=(8, 0)
        )
        self.search_depth_entry = ttk.Entry(controls, width=8)
        self.search_depth_entry.insert(0, "3")
        self.search_depth_entry.grid(row=2, column=1, sticky="e", pady=(8, 0))
        self._search_controls.append((self.search_depth_entry, tk.NORMAL))

        ttk.Label(controls, text="FEN4 position").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(10, 4)
        )
        self.fen_entry = tk.Text(controls, width=32, height=6, wrap="char")
        self.fen_entry.grid(row=4, column=0, columnspan=2, sticky="ew")
        self._search_controls.append((self.fen_entry, tk.NORMAL))

        load_position_button = ttk.Button(
            controls, text="Load position", command=self.load_entry_fen
        )
        load_position_button.grid(
            row=5, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )
        self._search_controls.append((load_position_button, tk.NORMAL))
        reset_button = ttk.Button(
            controls, text="Reset to start", command=lambda: self.load_fen(START_FEN)
        )
        reset_button.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self._search_controls.append((reset_button, tk.NORMAL))

        ttk.Label(controls, text="Move (for example d13d12)").grid(
            row=7, column=0, columnspan=2, sticky="w", pady=(10, 4)
        )
        self.move_entry = ttk.Entry(controls)
        self.move_entry.grid(row=8, column=0, columnspan=2, sticky="ew")
        self._search_controls.append((self.move_entry, tk.NORMAL))
        apply_move_button = ttk.Button(
            controls, text="Apply locally", command=self.apply_move_entry
        )
        apply_move_button.grid(
            row=9, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )
        self._search_controls.append((apply_move_button, tk.NORMAL))

        ttk.Separator(controls).grid(
            row=10, column=0, columnspan=2, sticky="ew", pady=(10, 8)
        )

        connect_button = ttk.Button(
            controls, text="Connect engine", command=self.connect_engine
        )
        connect_button.grid(row=11, column=0, columnspan=2, sticky="ew")
        self._search_controls.append((connect_button, tk.NORMAL))

        ttk.Label(controls, text="Perft depth").grid(
            row=12, column=0, sticky="w", pady=(8, 4)
        )
        self.perft_entry = ttk.Entry(controls, width=8)
        self.perft_entry.insert(0, "1")
        self.perft_entry.grid(row=12, column=1, sticky="e", pady=(8, 4))
        self._search_controls.append((self.perft_entry, tk.NORMAL))
        perft_button = ttk.Button(controls, text="Run perft", command=self.run_perft)
        perft_button.grid(row=13, column=0, columnspan=2, sticky="ew")
        self._search_controls.append((perft_button, tk.NORMAL))
        ttk.Label(controls, text="Perft result").grid(
            row=14, column=0, sticky="w", pady=(6, 0)
        )
        self.perft_result_var = tk.StringVar(value="-")
        ttk.Label(
            controls,
            textvariable=self.perft_result_var,
            font=("TkDefaultFont", 11, "bold"),
        ).grid(row=14, column=1, sticky="e", pady=(6, 0))

        self.status_var = tk.StringVar(value="Select a square to inspect it.")
        ttk.Label(
            controls,
            textvariable=self.status_var,
            wraplength=260,
            justify="left",
        ).grid(row=15, column=0, columnspan=2, sticky="ew", pady=(8, 0))

        self.engine_status_var = tk.StringVar(value="Engine: not connected")
        ttk.Label(
            controls,
            textvariable=self.engine_status_var,
            font=("TkDefaultFont", 9, "bold"),
        ).grid(row=16, column=0, columnspan=2, sticky="ew", pady=(8, 0))

        controls.columnconfigure(0, weight=1)
        controls.columnconfigure(1, weight=1)

    def load_fen(self, fen: str) -> None:
        if self.searching:
            return

        try:
            board = parse_fen4(fen)
        except ValueError as exc:
            messagebox.showerror("Invalid FEN4", str(exc))
            return

        self.board = board
        self.selected = None
        self.move_count = 0
        self.base_fen = fen
        self.current_turn = fen.split("-", 1)[0]
        self.fen_entry.delete("1.0", "end")
        self.fen_entry.insert("1.0", fen)
        turn_names = {"R": "Red", "B": "Blue", "Y": "Yellow", "G": "Green"}
        self.turn_label.configure(text=turn_names.get(fen.split("-", 1)[0], "Red"))
        self.status_var.set("Position loaded.")
        self.move_history.clear()
        self.legal_moves.clear()
        self.highlighted_destinations.clear()
        self.game_over = False
        if self.engine.process and self.engine.process.poll() is None:
            try:
                self.sync_engine_state()
            except EngineClientError as exc:
                messagebox.showerror("Engine error", str(exc))
        else:
            self._maybe_start_engine_turn()
        self.draw_board()

    def load_entry_fen(self) -> None:
        self.load_fen(self.fen_entry.get("1.0", "end").strip())

    def sync_engine_state(self) -> None:
        with self._engine_lock:
            if not self.engine.process or self.engine.process.poll() is not None:
                raise EngineClientError("Engine is not connected.")

            self.engine.set_position(fen=self.base_fen, moves=self.move_history)
            turn_code = self.engine.get_turn()
            legal_moves = set(self.engine.legal_moves())
            status = self.engine.game_status()

        self.current_turn = turn_code
        self.turn_label.configure(text=PLAYER_NAMES[turn_code])
        self.legal_moves = legal_moves
        self.game_over = status in {"checkmate", "stalemate"}
        message = game_status_message(status, turn_code)
        if status == "check":
            self.status_var.set(
                "%s to move: %d legal moves. %s"
                % (PLAYER_NAMES[turn_code], len(self.legal_moves), message)
            )
        elif message:
            self.status_var.set(message)
        else:
            self.status_var.set(
                "%s to move: %d legal moves."
                % (PLAYER_NAMES[turn_code], len(self.legal_moves))
            )
        self._maybe_start_engine_turn()

    def sync_board_from_fen(self, fen: str) -> None:
        if self.searching:
            return

        try:
            board = parse_fen4(fen)
        except ValueError as exc:
            messagebox.showerror("Invalid FEN4", str(exc))
            return

        self.board = board
        self.selected = None
        self.fen_entry.delete("1.0", "end")
        self.fen_entry.insert("1.0", fen)
        turn_names = {"R": "Red", "B": "Blue", "Y": "Yellow", "G": "Green"}
        self.turn_label.configure(text=turn_names.get(fen.split("-", 1)[0], "Red"))
        self.current_turn = fen.split("-", 1)[0]
        self.highlighted_destinations.clear()
        self.status_var.set("Engine position synchronized.")
        self.draw_board()

    def on_board_click(self, event: tk.Event) -> None:
        if self.game_over or self.searching:
            return
        if should_search_for_turn(self.game_over, self.current_turn, self.player_modes):
            self.status_var.set(
                "%s is controlled by the engine." % PLAYER_NAMES[self.current_turn]
            )
            return

        col = (event.x - MARGIN) // CELL_SIZE
        row = (event.y - MARGIN) // CELL_SIZE
        if not valid_square(row, col):
            self.selected = None
            self.status_var.set("That square is outside the playable board.")
            self.draw_board()
            return

        square = (row, col)
        piece = self.board.get(square)
        if self.selected is None:
            if piece:
                current_turn = {"R": "r", "B": "b", "Y": "y", "G": "g"}[self.current_turn]
                if piece[0] != current_turn:
                    names = {"r": "Red", "b": "Blue", "y": "Yellow", "g": "Green"}
                    self.status_var.set(
                        "It is %s's turn; %s cannot move now."
                        % (names.get(current_turn, "unknown"), names[piece[0]])
                    )
                    self.draw_board()
                    return

            self.select_square(square)
        else:
            if square == self.selected:
                self.selected = None
                self.highlighted_destinations.clear()
                self.status_var.set("Selection cleared.")
            elif piece and piece[0] == {"R": "r", "B": "b", "Y": "y", "G": "g"}[self.current_turn]:
                self.select_square(square)
            else:
                candidate_moves = legal_moves_between(self.selected, square, self.legal_moves)
                if not candidate_moves:
                    self.status_var.set("That is not a legal destination.")
                else:
                    move = candidate_moves[0]
                    promotion_moves = [
                        candidate for candidate in candidate_moves
                        if candidate[-1:] in {"n", "b", "r", "q"}
                    ]
                    if promotion_moves:
                        choice = simpledialog.askstring(
                            "Promote pawn",
                            "Choose promotion: queen (q), rook (r), bishop (b), or knight (n).",
                            parent=self.root,
                            initialvalue="q",
                        )
                        if choice is None:
                            self.draw_board()
                            return
                        move = (
                            square_to_uci(*self.selected)
                            + square_to_uci(row, col)
                            + choice.strip().lower()
                        )
                        if move not in promotion_moves:
                            messagebox.showerror(
                                "Invalid promotion",
                                "Choose q, r, b, or n.",
                            )
                            self.draw_board()
                            return
                    self.apply_local_move(move)
                    self.selected = None
                    self.highlighted_destinations.clear()
        self.draw_board()

    def select_square(self, square: Square) -> None:
        self.selected = square
        piece = self.board.get(square)
        if not piece:
            self.highlighted_destinations.clear()
            self.status_var.set("Selected empty square %s." % square_to_uci(*square))
            return

        color_name = {"r": "Red", "b": "Blue", "y": "Yellow", "g": "Green"}[piece[0]]
        destinations = legal_destinations_for(square, self.legal_moves)
        self.highlighted_destinations = destinations
        destination_text = (
            "%d legal destination(s)." % len(destinations)
            if destinations else "No legal destinations."
        )
        self.status_var.set(
            "Selected %s at %s. %s"
            % (color_name + " " + piece[1], square_to_uci(*square), destination_text)
        )

    def apply_move_entry(self) -> None:
        if self.searching:
            return
        move_text = self.move_entry.get().strip().lower()
        self.apply_local_move(move_text)

    def apply_local_move(self, move_text: str, engine_move: bool = False) -> None:
        if self.searching and not engine_move:
            return
        if self.game_over:
            self.status_var.set("The game is over. Reset or load a position to play again.")
            return
        if (
            not engine_move
            and should_search_for_turn(self.game_over, self.current_turn, self.player_modes)
        ):
            self.status_var.set(
                "%s is controlled by the engine." % PLAYER_NAMES[self.current_turn]
            )
            return

        parsed_move = parse_uci_move(move_text)
        if parsed_move is None:
            messagebox.showerror("Invalid move", "Enter a valid UCI move such as g13g12.")
            return
        source, _, _ = parsed_move

        piece = self.board.get(source)
        if not piece:
            messagebox.showerror("Invalid move", "The source square is empty.")
            return

        if not self.engine.process or self.engine.process.poll() is not None:
            messagebox.showerror(
                "Engine required",
                "Connect the engine before applying and validating moves.",
            )
            self.status_var.set("Connect the engine to validate moves.")
            self.selected = None
            self.draw_board()
            return

        try:
            updated_board = apply_move_to_board(self.board, move_text, self.current_turn)
            with self._engine_lock:
                self.engine.set_position(fen=self.base_fen, moves=self.move_history)
                accepted = self.engine.play_move(move_text)
                if not accepted:
                    self.legal_moves = set(self.engine.legal_moves())
            if not accepted:
                messagebox.showerror(
                    "Illegal move",
                    "%s was rejected by the engine." % move_text,
                )
                self.status_var.set("Engine rejected %s; the board was not changed." % move_text)
                self.selected = None
                self.highlighted_destinations.clear()
                self.draw_board()
                return
        except (EngineClientError, ValueError) as exc:
            messagebox.showerror("Move error", str(exc))
            return

        self.board = updated_board
        self.move_history.append(move_text)
        self.status_var.set("Applied local move %s." % move_text)
        self.move_entry.delete(0, "end")
        self.selected = None
        self.highlighted_destinations.clear()
        if self.engine.process and self.engine.process.poll() is None:
            try:
                self.sync_engine_state()
            except EngineClientError as exc:
                messagebox.showerror("Engine error", str(exc))
        self.draw_board()

    def on_player_mode_changed(self, _event: Optional[tk.Event] = None) -> None:
        self._maybe_start_engine_turn()

    def _maybe_start_engine_turn(self) -> None:
        if self.searching or self.closing:
            return
        if not should_search_for_turn(self.game_over, self.current_turn, self.player_modes):
            return

        if not self.engine.process or self.engine.process.poll() is not None:
            self.status_var.set(
                "%s is engine-controlled. Connect the engine to continue."
                % PLAYER_NAMES[self.current_turn]
            )
            return

        try:
            depth = int(self.search_depth_entry.get().strip())
        except ValueError:
            messagebox.showerror(
                "Invalid search depth",
                "Enter a whole number from 1 to %d." % MAX_SEARCH_DEPTH,
            )
            return
        if not 1 <= depth <= MAX_SEARCH_DEPTH:
            messagebox.showerror(
                "Invalid search depth",
                "Enter a whole number from 1 to %d." % MAX_SEARCH_DEPTH,
            )
            return

        self.searching = True
        self._set_search_controls_enabled(False)
        self.status_var.set(
            "Engine thinking for %s (depth %d)..."
            % (PLAYER_NAMES[self.current_turn], depth)
        )
        self.engine_status_var.set("Engine: searching")
        worker = Thread(
            target=self._run_engine_search,
            args=(self.base_fen, tuple(self.move_history), depth),
            daemon=True,
        )
        try:
            worker.start()
        except RuntimeError as exc:
            self.searching = False
            self._set_search_controls_enabled(True)
            self.engine_status_var.set("Engine: unavailable")
            self.status_var.set("Could not start engine search: " + str(exc))
            messagebox.showerror("Engine search error", str(exc))

    def _run_engine_search(
        self, fen: str, moves: Tuple[str, ...], depth: int
    ) -> None:
        move: Optional[str] = None
        error: Optional[str] = None
        try:
            with self._engine_lock:
                if not self.engine.process or self.engine.process.poll() is not None:
                    raise EngineClientError("Engine is not connected.")
                self.engine.set_position(fen=fen, moves=moves)
                move = self.engine.search(depth)
        except (EngineClientError, OSError, ValueError) as exc:
            error = str(exc)
        self._search_results.put((move, error))

    def _poll_engine_search(self) -> None:
        if self.closing:
            return

        try:
            result = self._search_results.get_nowait()
        except Empty:
            pass
        else:
            self._handle_engine_search_result(result)

        if not self.closing:
            self.root.after(50, self._poll_engine_search)

    def _handle_engine_search_result(
        self, result: Tuple[Optional[str], Optional[str]]
    ) -> None:
        move, error = result

        if self.close_after_search:
            self.searching = False
            self._set_search_controls_enabled(True)
            self._finish_close()
            return
        if error:
            self.searching = False
            self._set_search_controls_enabled(True)
            self.engine_status_var.set("Engine: error")
            self.status_var.set("Engine search failed: " + error)
            messagebox.showerror("Engine search error", error)
            return
        if not move:
            self.searching = False
            self._set_search_controls_enabled(True)
            error = "Engine search completed without a move."
            self.engine_status_var.set("Engine: error")
            self.status_var.set(error)
            messagebox.showerror("Engine search error", error)
            return

        self.engine_status_var.set("Engine: move ready")
        self.root.after(ENGINE_MOVE_DELAY_MS, self._accept_engine_move, move)

    def _accept_engine_move(self, move: str) -> None:
        self.searching = False
        self._set_search_controls_enabled(True)
        if self.close_after_search:
            self._finish_close()
            return

        self.engine_status_var.set("Engine: connected")
        self.apply_local_move(move, engine_move=True)

    def _set_search_controls_enabled(self, enabled: bool) -> None:
        for widget, enabled_state in self._search_controls:
            widget.configure(state=enabled_state if enabled else tk.DISABLED)

    def connect_engine(self) -> None:
        if self.searching:
            return
        try:
            with self._engine_lock:
                if not self.engine.executable:
                    self.engine = EngineClient.find_default()
                if not self.engine.process or self.engine.process.poll() is not None:
                    self.engine.start()
            fen = self.fen_entry.get("1.0", "end").strip()
            self.base_fen = fen
            self.engine_status_var.set("Engine: connected")
            self.sync_engine_state()
        except EngineClientError as exc:
            self.engine_status_var.set("Engine: unavailable")
            messagebox.showerror("Engine error", str(exc))

    def run_perft(self) -> None:
        if self.searching:
            return
        try:
            depth = int(self.perft_entry.get())
        except ValueError:
            messagebox.showerror("Invalid perft depth", "Enter a non-negative integer.")
            return

        try:
            with self._engine_lock:
                if not self.engine.process or self.engine.process.poll() is not None:
                    self.engine.start()
                    fen = self.fen_entry.get("1.0", "end").strip()
                    self.engine.set_position(fen=fen, moves=self.move_history)

                result = self.engine.perft(depth)
            self.perft_result_var.set(str(result))
            self.status_var.set("Perft depth %d completed." % depth)
        except EngineClientError as exc:
            messagebox.showerror("Engine error", str(exc))

    def close(self) -> None:
        if self.searching:
            self.close_after_search = True
            self.status_var.set("Search is running; the window will close when it finishes.")
            return
        self._finish_close()

    def _finish_close(self) -> None:
        if self.closing:
            return
        self.closing = True
        with self._engine_lock:
            self.engine.close()
        self.root.destroy()

    def draw_board(self) -> None:
        self.canvas.delete("all")

        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                x1 = MARGIN + col * CELL_SIZE
                y1 = MARGIN + row * CELL_SIZE
                x2 = x1 + CELL_SIZE
                y2 = y1 + CELL_SIZE

                if not valid_square(row, col):
                    self.canvas.create_rectangle(
                        x1, y1, x2, y2,
                        fill=HIDDEN_COLOR,
                        outline=HIDDEN_COLOR,
                    )
                    continue

                fill = "#f0d9b5" if (row + col) % 2 == 0 else "#b58863"
                if self.selected == (row, col):
                    fill = "#7fc8a9"
                if (row, col) in self.highlighted_destinations:
                    fill = "#85c1e9"

                self.canvas.create_rectangle(
                    x1, y1, x2, y2,
                    fill=fill,
                    outline="#6d4c41",
                    width=1,
                )

                piece = self.board.get((row, col))
                if piece:
                    self.canvas.create_text(
                        x1 + CELL_SIZE // 2,
                        y1 + CELL_SIZE // 2,
                        text=PIECE_TEXT[piece[1]],
                        fill=PIECE_COLOR[piece[0]],
                        font=("Segoe UI Symbol", 30),
                    )

        self.draw_coordinates()

    def draw_coordinates(self) -> None:
        font = ("TkDefaultFont", 10, "bold")
        far_edge = MARGIN + BOARD_SIZE * CELL_SIZE + MARGIN // 2
        near_edge = MARGIN // 2

        for col in range(BOARD_SIZE):
            x = MARGIN + col * CELL_SIZE + CELL_SIZE // 2
            label = chr(ord("a") + col)
            self.canvas.create_text(x, near_edge, text=label, fill=COORD_COLOR, font=font)
            self.canvas.create_text(x, far_edge, text=label, fill=COORD_COLOR, font=font)

        for row in range(BOARD_SIZE):
            y = MARGIN + row * CELL_SIZE + CELL_SIZE // 2
            label = str(BOARD_SIZE - row)
            self.canvas.create_text(near_edge, y, text=label, fill=COORD_COLOR, font=font)
            self.canvas.create_text(far_edge, y, text=label, fill=COORD_COLOR, font=font)


def main() -> None:
    root = tk.Tk()
    ChessGui(root)
    root.mainloop()


if __name__ == "__main__":
    main()
