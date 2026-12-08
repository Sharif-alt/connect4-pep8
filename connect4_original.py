"""Original Connect 4 (board.py + bot.py + main.py merged)."""
import random
from flask import Flask, jsonify, render_template, request, session

ROWS, COLS = 6, 7
EMPTY, P1, P2 = 0, 1, 2
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))  # right, down, diagonals


class Board:
    def __init__(self, grid=None):
        if grid:
            self.grid = [row[:] for row in grid]
        else:
            self.grid = [[EMPTY] * COLS for _ in range(ROWS)]

    def valid_moves(self):
        """Columns that are not full."""
        return [c for c in range(COLS) if self.grid[0][c] == EMPTY]

    def drop(self, col, player):
        """Drop a disc in a column. Returns the row it landed on."""
        if col not in range(COLS) or self.grid[0][col] != EMPTY:
            raise ValueError("Invalid or full column")
        for r in range(ROWS - 1, -1, -1):
            if self.grid[r][col] == EMPTY:
                self.grid[r][col] = player
                return r

    def undo(self, row, col):
        self.grid[row][col] = EMPTY

    def is_full(self):
        return not self.valid_moves()

    def winner(self):
        """Returns (player, [4 cells]) if someone has four in a row, else (None, None)."""
        for r in range(ROWS):
            for c in range(COLS):
                p = self.grid[r][c]
                if p == EMPTY:
                    continue
                for dr, dc in DIRECTIONS:
                    cells = [(r + i * dr, c + i * dc) for i in range(4)]
                    if all(0 <= y < ROWS and 0 <= x < COLS and self.grid[y][x] == p
                           for y, x in cells):
                        return p, cells
        return None, None

    def windows(self):
        """Every group of 4 connected cells (used by the bot to score the board)."""
        for r in range(ROWS):
            for c in range(COLS):
                for dr, dc in DIRECTIONS:
                    end_r, end_c = r + 3 * dr, c + 3 * dc
                    if 0 <= end_r < ROWS and 0 <= end_c < COLS:
                        yield [self.grid[r + i * dr][c + i * dc] for i in range(4)]


WIN = 1_000_000
CENTER_FIRST = sorted(range(COLS), key=lambda c: abs(c - COLS // 2))


def score_window(window, me):
    opp = P1 if me == P2 else P2
    mine, theirs, empty = window.count(me), window.count(opp), window.count(EMPTY)
    if mine == 3 and empty == 1:
        return 5
    if mine == 2 and empty == 2:
        return 2
    if theirs == 3 and empty == 1:
        return -4
    return 0


def evaluate(board, me):
    score = sum(score_window(w, me) for w in board.windows())
    centre = [board.grid[r][COLS // 2] for r in range(len(board.grid))]
    return score + centre.count(me) * 3


def minimax(board, depth, alpha, beta, maximizing, me):
    """Returns (best column, score) from the point of view of `me`."""
    opp = P1 if me == P2 else P2
    winner, _ = board.winner()
    if winner:
        return None, (WIN + depth) if winner == me else -(WIN + depth)
    moves = [c for c in CENTER_FIRST if c in board.valid_moves()]
    if not moves:
        return None, 0
    if depth == 0:
        return None, evaluate(board, me)

    best_col = random.choice(moves)
    if maximizing:
        best = -float("inf")
        for col in moves:
            row = board.drop(col, me)
            _, score = minimax(board, depth - 1, alpha, beta, False, me)
            board.undo(row, col)
            if score > best:
                best, best_col = score, col
            alpha = max(alpha, best)
            if alpha >= beta:
                break
    else:
        best = float("inf")
        for col in moves:
            row = board.drop(col, opp)
            _, score = minimax(board, depth - 1, alpha, beta, True, me)
            board.undo(row, col)
            if score < best:
                best, best_col = score, col
            beta = min(beta, best)
            if alpha >= beta:
                break
    return best_col, best


def best_move(board, me, depth=4):
    """Pick a column for player `me`."""
    col, _ = minimax(Board(board.grid), depth, -float("inf"), float("inf"), True, me)
    return col


app = Flask(__name__)
app.secret_key = "change-me-for-a-real-project"


def load():
    return Board(session["grid"]), session["turn"], session["mode"]


def save(board, turn, mode):
    session["grid"], session["turn"], session["mode"] = board.grid, turn, mode


def snapshot(board, turn, mode, moves):
    winner, line = board.winner()
    return {
        "board": board.grid, "turn": turn, "mode": mode, "moves": moves,
        "winner": winner, "line": line,
        "draw": winner is None and board.is_full(),
        "over": winner is not None or board.is_full(),
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.post("/api/new")
def new_game():
    mode = request.get_json().get("mode", "p2p")
    board = Board()
    save(board, P1, "bot" if mode == "bot" else "p2p")
    return jsonify(snapshot(board, P1, session["mode"], []))


@app.post("/api/move")
def move():
    if "grid" not in session:
        return jsonify(error="No game in progress"), 400
    board, turn, mode = load()
    if board.winner()[0] or board.is_full():
        return jsonify(error="Game is over"), 400

    col = request.get_json().get("col")
    try:
        row = board.drop(col, turn)
    except (ValueError, TypeError):
        return jsonify(error="That column is full"), 400
    moves = [[row, col, turn]]
    turn = P2 if turn == P1 else P1

    # In bot mode the human is P1 and the bot (P2) answers right away.
    if mode == "bot" and not board.winner()[0] and not board.is_full():
        bot_col = best_move(board, P2)
        moves.append([board.drop(bot_col, P2), bot_col, P2])
        turn = P1

    save(board, turn, mode)
    return jsonify(snapshot(board, turn, mode, moves))


if __name__ == "__main__":
    app.run(debug=True)
