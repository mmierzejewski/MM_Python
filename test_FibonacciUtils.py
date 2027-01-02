import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import FibonacciUtils as fib


def run_main(answers: list[str]) -> str:
    inputs = iter(answers)
    output = io.StringIO()
    with patch("builtins.input", side_effect=lambda _="": next(inputs)), \
            contextlib.redirect_stdout(output):
        fib.main()
    return output.getvalue()


class FibonacciTests(unittest.TestCase):
    def tearDown(self) -> None:
        sys.set_int_max_str_digits(4300)

    def test_is_fibonacci_small_values(self) -> None:
        fibs = {0, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89}
        for number in range(-3, 90):
            with self.subTest(number=number):
                self.assertEqual(fib.is_fibonacci(number), number in fibs)

    def test_is_fibonacci_is_exact_for_large_values(self) -> None:
        for n in (80, 100, 1500, 5000):
            with self.subTest(n=n):
                value = fib.fibonacci_fast(n)
                self.assertTrue(fib.is_fibonacci(value))
                self.assertFalse(fib.is_fibonacci(value + 1))

    def test_fibonacci_fast_matches_iterative_version(self) -> None:
        for n in (0, 1, 2, 10, 93, 500):
            with self.subTest(n=n):
                self.assertEqual(fib.fibonacci_fast(n), fib.get_nth_fibonacci(n))

    def test_fibonacci_fast_rejects_negative_position(self) -> None:
        with self.assertRaises(fib.FibonacciError):
            fib.fibonacci_fast(-5)

    def test_export_labels_single_number_with_its_index(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "single.txt"
            with contextlib.redirect_stdout(io.StringIO()):
                fib.export_fibonacci_sequence([8], str(path), start_index=6)
            self.assertIn("F(6): 8\n", path.read_text())

    def test_export_labels_sequence_ranges(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "seq.txt"
            with contextlib.redirect_stdout(io.StringIO()):
                fib.export_fibonacci_sequence(fib.generate_first_n_fibonacci(12), str(path))
            text = path.read_text()
            self.assertIn("F(0)-F(9): 0, 1, 1, 2, 3, 5, 8, 13, 21, 34\n", text)
            self.assertIn("F(10)-F(11): 55, 89\n", text)

    def test_main_prints_numbers_above_default_digit_limit(self) -> None:
        output = run_main(["4", "25000", "8"])
        self.assertIn("Number of digits: 5225", output)
        self.assertNotIn("Invalid input", output)

    def test_main_reports_negative_fast_position_as_error(self) -> None:
        output = run_main(["4", "-5", "8"])
        self.assertIn("non-negative", output)

    def test_main_can_export_after_generating_up_to_a_value(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "upto.txt"
            output = run_main(["1", "10", "7", "Y", str(path), "8"])
            self.assertNotIn("No sequence to export", output)
            self.assertIn("F(0)-F(6): 0, 1, 1, 2, 3, 5, 8\n", path.read_text())

    def test_main_exports_nth_number_with_its_index(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nth.txt"
            run_main(["2", "6", "7", "Y", str(path), "8"])
            self.assertIn("F(6): 8\n", path.read_text())


if __name__ == "__main__":
    unittest.main()
