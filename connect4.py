"""Connect 4 web game: Player vs Bot and Player vs Player.

Run with ``python connect4.py``; the browser opens by itself.
The file has three parts: the Board class (rules), the bot (minimax
with alpha-beta pruning) and the Flask routes (web server).
"""

import random
import socket
import threading
import webbrowser
from typing import Iterator, List, Optional, Tuple

from flask import Flask, jsonify, render_template, request, session

# Board geometry and rules.
ROWS = 6
COLUMNS = 7
WIN_LENGTH = 4
EMPTY = 0
PLAYER_ONE = 1
PLAYER_TWO = 2
# Directions to scan: right, down, and the two diagonals.
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))

# Bot settings.
WIN_SCORE = 1_000_000
DEFAULT_DEPTH = 4
PAIR_LENGTH = 2
THREE_SCORE = 5
PAIR_SCORE = 2
BLOCK_SCORE = -4
CENTER_BONUS = 3
CENTER_COLUMN = COLUMNS // 2
INFINITY = float("inf")
# Try the middle columns first: it makes alpha-beta prune more.
CENTER_FIRST = sorted(range(COLUMNS), key=lambda col: abs(col - CENTER_COLUMN))

# Web settings.
HOST = "127.0.0.1"
# Port 5000 is often taken (for example by AirPlay on macOS).
FIRST_PORT = 5050
PORT_ATTEMPTS = 50
BROWSER_DELAY = 1.5
SECRET_KEY = "change-me-for-a-real-project"
HTTP_BAD_REQUEST = 400
MODE_BOT = "bot"
MODE_PVP = "p2p"
SESSION_GRID = "grid"
SESSION_TURN = "turn"
SESSION_MODE = "mode"

Grid = List[List[int]]
Cells = List[Tuple[int, int]]


class Board:
    """The Connect 4 grid together with the rules for playing on it."""

    def __init__(self, grid: Optional[Grid] = None) -> None:
        """Create an empty board, or a copy of the given grid."""
        if grid:
            self.grid = [row[:] for row in grid]
        else:
            self.grid = [[EMPTY] * COLUMNS for _ in range(ROWS)]

    def valid_moves(self) -> List[int]:
        """Return the columns that are not full."""
        return [col for col in range(COLUMNS) if self.grid[0][col] == EMPTY]

    def drop(self, column: int, player: int) -> int:
        """Drop a disc into a column and return the row it landed on.

        Raise ValueError if the column does not exist or is full.
        """
        if column not in range(COLUMNS) or self.grid[0][column] != EMPTY:
            raise ValueError("Invalid or full column")
        row = self._lowest_empty_row(column)
        self.grid[row][column] = player
        return row

    def undo(self, row: int, column: int) -> None:
        """Remove the disc at the given cell (used by the bot)."""
        self.grid[row][column] = EMPTY

    def is_full(self) -> bool:
        """Return True if no more discs can be dropped."""
        return not self.valid_moves()

    def winner(self) -> Tuple[Optional[int], Optional[Cells]]:
        """Return (player, winning cells), or (None, None)."""
        for row in range(ROWS):
            for column in range(COLUMNS):
                player = self.grid[row][column]
                if player == EMPTY:
                    continue
                line = self._winning_line(row, column, player)
                if line:
                    return player, line
        return None, None

    def windows(self) -> Iterator[List[int]]:
        """Yield the values of every group of four connected cells.

        The bot uses these groups to score a position.
        """
        for row in range(ROWS):
            for column in range(COLUMNS):
                for row_step, col_step in DIRECTIONS:
                    cells = line_cells(row, column, row_step, col_step)
                    if cells:
                        yield [self.grid[r][c] for r, c in cells]

    def _lowest_empty_row(self, column: int) -> int:
        """Return the lowest empty row of a column that has space."""
        # Count from the bottom because discs fall down.
        for row in range(ROWS - 1, -1, -1):
            if self.grid[row][column] == EMPTY:
                return row
        raise ValueError("Column is full")

    def _winning_line(self, row: int, column: int,
                      player: int) -> Optional[Cells]:
        """Return a winning line that starts at the cell, if any."""
        for row_step, col_step in DIRECTIONS:
            cells = line_cells(row, column, row_step, col_step)
            if cells and all(self.grid[r][c] == player for r, c in cells):
                return cells
        return None


def line_cells(row: int, column: int, row_step: int,
               col_step: int) -> Optional[Cells]:
    """Return WIN_LENGTH cells from a start, or None if off board."""
    cells = [(row + i * row_step, column + i * col_step)
             for i in range(WIN_LENGTH)]
    if all(0 <= r < ROWS and 0 <= c < COLUMNS for r, c in cells):
        return cells
    return None


def opponent(player: int) -> int:
    """Return the other player."""
    return PLAYER_ONE if player == PLAYER_TWO else PLAYER_TWO


def score_window(window: List[int], me: int) -> int:
    """Score one group of four cells from the point of view of `me`."""
    mine = window.count(me)
    theirs = window.count(opponent(me))
    empty = window.count(EMPTY)
    if mine == WIN_LENGTH - 1 and empty == 1:
        return THREE_SCORE
    if mine == PAIR_LENGTH and empty == PAIR_LENGTH:
        return PAIR_SCORE
    if theirs == WIN_LENGTH - 1 and empty == 1:
        return BLOCK_SCORE
    return 0


def evaluate(board: Board, me: int) -> int:
    """Estimate how good the position is for `me`."""
    score = sum(score_window(window, me) for window in board.windows())
    center = [row[CENTER_COLUMN] for row in board.grid]
    return score + center.count(me) * CENTER_BONUS


def is_better(score: float, best: float, maximizing: bool) -> bool:
    """Return True if `score` beats `best` for the side to move."""
    return score > best if maximizing else score < best


def narrow_bounds(alpha: float, beta: float, best: float,
                  maximizing: bool) -> Tuple[float, float]:
    """Tighten the alpha-beta window after a better score is found."""
    if maximizing:
        return max(alpha, best), beta
    return alpha, min(beta, best)


def search_moves(board: Board, moves: List[int], depth: int,
                 bounds: Tuple[float, float], maximizing: bool,
                 me: int) -> Tuple[int, float]:
    """Try each move and return the best (column, score) found."""
    alpha, beta = bounds
    player = me if maximizing else opponent(me)
    best = -INFINITY if maximizing else INFINITY
    best_column = random.choice(moves)
    for column in moves:
        row = board.drop(column, player)
        _, score = minimax(board, depth - 1, alpha, beta,
                           not maximizing, me)
        board.undo(row, column)
        if is_better(score, best, maximizing):
            best, best_column = score, column
        alpha, beta = narrow_bounds(alpha, beta, best, maximizing)
        # The opponent would never allow this line, so stop looking.
        if alpha >= beta:
            break
    return best_column, best


def minimax(board: Board, depth: int, alpha: float, beta: float,
            maximizing: bool, me: int) -> Tuple[Optional[int], float]:
    """Return (best column, score) from the point of view of `me`."""
    winner, _ = board.winner()
    if winner:
        # Adding depth makes the bot prefer faster wins.
        bonus = WIN_SCORE + depth
        return None, bonus if winner == me else -bonus
    valid = board.valid_moves()
    moves = [col for col in CENTER_FIRST if col in valid]
    if not moves:
        return None, 0
    if depth == 0:
        return None, evaluate(board, me)
    return search_moves(board, moves, depth, (alpha, beta),
                        maximizing, me)


def best_move(board: Board, me: int,
              depth: int = DEFAULT_DEPTH) -> Optional[int]:
    """Pick a column for player `me`."""
    # Search on a copy so the real board is never touched.
    column, _ = minimax(Board(board.grid), depth, -INFINITY,
                        INFINITY, True, me)
    return column


app = Flask(__name__)
app.secret_key = SECRET_KEY


def load_game() -> Tuple[Board, int, str]:
    """Read board, player to move and mode from the session."""
    return (Board(session[SESSION_GRID]), session[SESSION_TURN],
            session[SESSION_MODE])


def save_game(board: Board, turn: int, mode: str) -> None:
    """Store board, player to move and mode in the session."""
    session[SESSION_GRID] = board.grid
    session[SESSION_TURN] = turn
    session[SESSION_MODE] = mode


def is_game_over(board: Board) -> bool:
    """Return True if someone has won or the board is full."""
    return board.winner()[0] is not None or board.is_full()


def snapshot(board: Board, turn: int, mode: str, moves: list) -> dict:
    """Describe the current game in the form the browser expects."""
    winner, line = board.winner()
    return {
        "board": board.grid, "turn": turn, "mode": mode, "moves": moves,
        "winner": winner, "line": line,
        "draw": winner is None and board.is_full(),
        "over": is_game_over(board),
    }


def error_response(message: str):
    """Build a JSON error answer with the 400 status code."""
    return jsonify(error=message), HTTP_BAD_REQUEST


def read_json_field(name: str):
    """Return a field of the JSON request body, or None if missing."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data.get(name)


def try_drop(board: Board, column, player: int) -> Optional[int]:
    """Drop a disc and return its row, or None if invalid."""
    try:
        return board.drop(column, player)
    except (ValueError, TypeError):
        return None


def play_bot_turn(board: Board) -> list:
    """Let the bot move and return the move as [row, column, player]."""
    column = best_move(board, PLAYER_TWO)
    return [board.drop(column, PLAYER_TWO), column, PLAYER_TWO]


@app.route("/")
def index():
    """Show the game page."""
    return render_template("index.html")


@app.post("/api/new")
def new_game():
    """Start a new game in the requested mode."""
    requested = read_json_field("mode")
    mode = MODE_BOT if requested == MODE_BOT else MODE_PVP
    board = Board()
    save_game(board, PLAYER_ONE, mode)
    return jsonify(snapshot(board, PLAYER_ONE, mode, []))


@app.post("/api/move")
def move():
    """Play a disc in the chosen column, then let the bot answer."""
    if SESSION_GRID not in session:
        return error_response("No game in progress")
    board, turn, mode = load_game()
    if is_game_over(board):
        return error_response("Game is over")

    column = read_json_field("col")
    row = try_drop(board, column, turn)
    if row is None:
        return error_response("That column is full")
    moves = [[row, column, turn]]
    turn = opponent(turn)

    # In bot mode the human is player one; the bot answers at once.
    if mode == MODE_BOT and not is_game_over(board):
        moves.append(play_bot_turn(board))
        turn = PLAYER_ONE

    save_game(board, turn, mode)
    return jsonify(snapshot(board, turn, mode, moves))


def find_free_port() -> int:
    """Return the first port from FIRST_PORT upwards that is free."""
    for port in range(FIRST_PORT, FIRST_PORT + PORT_ATTEMPTS):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex((HOST, port)) != 0:
                return port
    raise RuntimeError("No free port found")


def main() -> None:
    """Start the web server and open the game in the browser."""
    port = find_free_port()
    url = f"http://{HOST}:{port}"
    print(f"Connect 4 is running at {url}")
    print("Open this address in your browser. Press Ctrl+C to stop.")
    threading.Timer(BROWSER_DELAY, webbrowser.open, args=[url]).start()
    app.run(host=HOST, port=port)


if __name__ == "__main__":
    main()
