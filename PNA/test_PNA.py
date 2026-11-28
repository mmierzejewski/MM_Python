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


if __name__ == "__main__":
    unittest.main()
