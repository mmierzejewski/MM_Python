#!/usr/bin/env python3
"""Unit tests for PNA.py."""

from datetime import timedelta
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import PNA


class TestPrimeGeneration(unittest.TestCase):
    """Tests for standard and segmented Sieve of Eratosthenes."""

    def test_edge_cases(self) -> None:
        for limit in (-5, 0, 1):
            self.assertEqual(PNA.generate_primes(limit), [])
            self.assertEqual(PNA.generate_primes_segmented(limit), [])

        self.assertEqual(PNA.generate_primes(2), [2])
        self.assertEqual(PNA.generate_primes_segmented(2), [2])

    def test_known_counts_and_values(self) -> None:
        primes_30 = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29]
        self.assertEqual(PNA.generate_primes(30), primes_30)
        self.assertEqual(PNA.generate_primes_segmented(30), primes_30)

        # Prime-counting function pi(10_000) == 1229, pi(100_000) == 9592
        self.assertEqual(len(PNA.generate_primes(10_000)), 1229)
        self.assertEqual(len(PNA.generate_primes(100_000)), 9592)

    def test_segmented_matches_standard_across_segments(self) -> None:
        # Force multiple segments by crossing the 1_000_000 default segment size
        limit = 1_050_000
        standard = PNA.generate_primes(limit)
        segmented = PNA.generate_primes_segmented(limit)
        self.assertEqual(segmented, standard)


class TestPrimalityAndDivisors(unittest.TestCase):
    """Tests for is_prime and get_divisors."""

    def test_is_prime_basic(self) -> None:
        for non_prime in (-7, 0, 1, 4, 9, 15, 25, 100, 121):
            self.assertFalse(PNA.is_prime(non_prime), f"{non_prime} should not be prime")
        for prime in (2, 3, 5, 17, 97, 541, 7919):
            self.assertTrue(PNA.is_prime(prime), f"{prime} should be prime")

    def test_is_prime_large_square_precision(self) -> None:
        # (10^8 + 7)^2 > 2^53: tests exact integer math.isqrt precision
        p = 100_000_007
        self.assertTrue(PNA.is_prime(p))
        self.assertFalse(PNA.is_prime(p * p))

    def test_get_divisors(self) -> None:
        self.assertEqual(PNA.get_divisors(0), [])
        self.assertEqual(PNA.get_divisors(-12), [])
        self.assertEqual(PNA.get_divisors(1), [1])
        self.assertEqual(PNA.get_divisors(1, exclude_trivial=True), [])
        self.assertEqual(PNA.get_divisors(17, exclude_trivial=True), [])
        self.assertEqual(PNA.get_divisors(24), [1, 2, 3, 4, 6, 8, 12, 24])
        self.assertEqual(PNA.get_divisors(24, exclude_trivial=True), [2, 3, 4, 6, 8, 12])
        self.assertEqual(PNA.get_divisors(36, exclude_trivial=True), [2, 3, 4, 6, 9, 12, 18])


class TestFirstNPrimes(unittest.TestCase):
    """Tests for first_n_primes."""

    def test_first_n_values(self) -> None:
        self.assertEqual(PNA.first_n_primes(0), [])
        self.assertEqual(PNA.first_n_primes(-3), [])
        self.assertEqual(PNA.first_n_primes(1), [2])
        self.assertEqual(PNA.first_n_primes(2), [2, 3])
        self.assertEqual(PNA.first_n_primes(10), [2, 3, 5, 7, 11, 13, 17, 19, 23, 29])
        primes_100 = PNA.first_n_primes(100)
        self.assertEqual(len(primes_100), 100)
        self.assertEqual(primes_100[-1], 541)


class TestFormattingAndIO(unittest.TestCase):
    """Tests for duration formatting, file export, and CLI interruption handling."""

    def test_format_duration_float_and_timedelta(self) -> None:
        self.assertEqual(PNA.format_duration(0.00025), "250.00 μs")
        self.assertEqual(PNA.format_duration(0.125), "125.00 ms")
        self.assertEqual(PNA.format_duration(2.5), "2.500 s")
        self.assertEqual(PNA.format_duration(timedelta(seconds=65.5)), "1m 5.50s")

    def test_save_primes_to_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "primes.txt"
            with patch("sys.stdout", new_callable=StringIO):
                PNA.save_primes_to_file([2, 3, 5, 7], 10, filename=str(target))
            content = target.read_text(encoding="utf-8")
            self.assertIn("Primes up to 10", content)
            self.assertIn("2, 3, 5, 7", content)

    def test_get_valid_limit_above_billion_fallback(self) -> None:
        with patch("builtins.input", side_effect=["1000000001", "N", "Y"]), patch(
            "sys.stdout", new_callable=StringIO
        ):
            self.assertEqual(PNA.get_valid_limit(), (1_000_000_001, False))

    def test_main_handles_keyboard_interrupt_during_operation(self) -> None:
        with (
            patch("builtins.input", side_effect=["1", "100", "4"]),
            patch("PNA.generate_primes", side_effect=KeyboardInterrupt),
            patch("sys.stdout", new_callable=StringIO) as out,
        ):
            exit_code = PNA.main()
        self.assertEqual(exit_code, 0)
        self.assertIn("Operation interrupted by user", out.getvalue())

    def test_main_handles_eof_gracefully(self) -> None:
        with patch("builtins.input", side_effect=EOFError), patch(
            "sys.stdout", new_callable=StringIO
        ):
            self.assertEqual(PNA.main(), 0)


    def test_standard_sieve_shows_progress(self) -> None:
        with patch("sys.stdout", new_callable=StringIO) as out:
            PNA.generate_primes(5_000_000, verbose=True)
        self.assertIn("Progress:", out.getvalue())

    def test_is_prime_matches_sieve(self) -> None:
        primes = set(PNA.generate_primes(100_000))
        for n in range(-5, 100_001):
            if PNA.is_prime(n) != (n in primes):
                self.fail(f"is_prime({n}) is wrong")

    def test_is_prime_rejects_pseudoprimes_and_accepts_large_primes(self) -> None:
        composites = (
            561, 41041, 3_215_031_751,  # Carmichael / strong pseudoprime to bases 2,3,5,7
            3_825_123_056_546_413_051,  # strong pseudoprime to bases 2..23
            (2**61 - 1) * (2**89 - 1),
        )
        for n in composites:
            with self.subTest(n=n):
                self.assertFalse(PNA.is_prime(n))
        for n in (2**61 - 1, 2**89 - 1, 2**127 - 1, 2**521 - 1):
            with self.subTest(n=n):
                self.assertTrue(PNA.is_prime(n))

    def test_streamed_summary_matches_list(self) -> None:
        limit = 3_500_000
        primes = PNA.generate_primes(limit)
        summary = PNA.summarize_primes_segmented(limit)
        self.assertEqual(summary.count, len(primes))
        self.assertEqual(summary.head, primes[:20])
        self.assertEqual(list(summary.tail), primes[-10:])

    def test_streamed_file_matches_list(self) -> None:
        limit = 2_100_000
        primes = PNA.generate_primes(limit)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "primes.txt"
            PNA.summarize_primes_segmented(limit, file_path=path)
            lines = path.read_text(encoding="utf-8").splitlines()
        number_lines = [line for line in lines if line and line[0].isdigit()]
        written = [int(x) for line in number_lines for x in line.split(", ")]
        self.assertEqual(written, primes)
        self.assertTrue(all(len(line.split(", ")) == 10 for line in number_lines[:-1]))
        self.assertEqual(lines[-1], f"Number found: {len(primes):,}")

    def test_summary_display_for_small_and_large_counts(self) -> None:
        with patch("sys.stdout", new_callable=StringIO) as out:
            PNA.display_summary(PNA.PrimeSummary.from_list(PNA.generate_primes(30)), limit=30)
            PNA.display_summary(PNA.PrimeSummary.from_list(PNA.generate_primes(1000)), limit=1000)
        text = out.getvalue()
        self.assertIn("All numbers:         2, 3, 5, 7, 11, 13, 17, 19, 23, 29", text)
        self.assertIn("Last 10:             937, 941, 947, 953, 967, 971, 977, 983, 991, 997", text)


    def test_main_segmented_mode_streams_and_saves(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "out.txt"
            with (
                patch("builtins.input", side_effect=["1", "Y", "4"]),
                patch("PNA.get_valid_limit", return_value=(100, True)),
                patch("PNA.default_primes_path", return_value=target),
                patch("PNA.generate_primes_segmented", side_effect=AssertionError("list built")),
                patch("sys.stdout", new_callable=StringIO) as out,
            ):
                self.assertEqual(PNA.main(), 0)
            self.assertIn("Primes:              25", out.getvalue())
            self.assertIn(f"Primes saved to: {target}", out.getvalue())
            self.assertIn("Number found: 25", target.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
