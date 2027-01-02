import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import Horse


def solve(height: int, width: int, start=(0, 0), timeout: int = 60) -> Horse.KnightsTour:
    solver = Horse.KnightsTour(height, width)
    with contextlib.redirect_stdout(io.StringIO()):
        solver.solve(*start, timeout=timeout)
    return solver


def assert_valid_tour(test: unittest.TestCase, solver: Horse.KnightsTour) -> None:
    board = solver.best_state.board
    total = solver.height * solver.width
    position = {board[r][c]: (r, c) for r in range(solver.height) for c in range(solver.width)}
    test.assertEqual(sorted(position), list(range(1, total + 1)))
    for move in range(1, total):
        (r1, c1), (r2, c2) = position[move], position[move + 1]
        test.assertIn((abs(r1 - r2), abs(c1 - c2)), {(1, 2), (2, 1)})


class KnightsTourTests(unittest.TestCase):
    def test_complete_tours_are_valid(self) -> None:
        for height, width in ((5, 5), (6, 6), (8, 8), (5, 6)):
            with self.subTest(board=f"{height}x{width}"):
                solver = solve(height, width)
                self.assertEqual(solver.best_state.moves_count, height * width)
                assert_valid_tour(self, solver)

    def test_board_without_tour_reports_partial_result(self) -> None:
        solver = solve(4, 4)
        self.assertLess(solver.best_state.moves_count, 16)
        self.assertGreater(solver.stats.backtracks, 0)

    def test_large_board_beyond_recursion_limit(self) -> None:
        solver = solve(32, 32)
        self.assertEqual(solver.best_state.moves_count, 32 * 32)
        assert_valid_tour(self, solver)

    def test_timeout_stops_search(self) -> None:
        solver = solve(5, 5, start=(1, 0), timeout=0)
        self.assertTrue(solver.stats.timeout_occurred)

    def test_print_board_aligns_three_digit_moves(self) -> None:
        solver = solve(10, 10)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            solver.print_board()
        lines = output.getvalue().strip().splitlines()[1:]
        self.assertEqual(len({len(line) for line in lines}), 1)
        self.assertIn("100", output.getvalue())

    def test_export_solution(self) -> None:
        solver = solve(5, 5)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tour.txt"
            with contextlib.redirect_stdout(io.StringIO()):
                solver.export_solution(str(path))
            text = path.read_text(encoding="utf-8")
        self.assertIn("COMPLETE SOLUTION", text)
        self.assertIn("Maximum search depth: 24", text)

    def test_rejects_invalid_dimensions_and_start(self) -> None:
        with self.assertRaises(ValueError):
            Horse.KnightsTour(2, 5)
        with self.assertRaises(ValueError):
            Horse.KnightsTour(5, 5).solve(5, 0)


if __name__ == "__main__":
    unittest.main()
