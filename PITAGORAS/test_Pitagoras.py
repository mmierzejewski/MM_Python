import contextlib
import io
import math
import unittest
from unittest.mock import patch

import Pitagoras as pt


def brute_force_primitive(max_perimeter: int) -> set[tuple[int, int, int]]:
    triples = set()
    for a in range(1, max_perimeter):
        for b in range(a, max_perimeter - a):
            c = math.isqrt(a * a + b * b)
            if c * c == a * a + b * b and a + b + c <= max_perimeter and math.gcd(a, b) == 1:
                triples.add((a, b, c))
    return triples


class PythagoreanTests(unittest.TestCase):
    def test_first_triples(self) -> None:
        triples = pt.generate_primitive_triples(4)
        self.assertEqual([(t.a, t.b, t.c) for t in triples],
                         [(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25)])

    def test_matches_brute_force_by_perimeter(self) -> None:
        expected = brute_force_primitive(300)
        triples = pt.generate_primitive_triples(len(expected))
        self.assertEqual({(t.a, t.b, t.c) for t in triples}, expected)
        perimeters = [t.perimeter for t in triples]
        self.assertEqual(perimeters, sorted(perimeters))

    def test_triple_validation_and_ordering(self) -> None:
        self.assertEqual(pt.PythagoreanTriple(4, 3, 5), pt.PythagoreanTriple(3, 4, 5))
        with self.assertRaises(ValueError):
            pt.PythagoreanTriple(3, 4, 6)
        with self.assertRaises(ValueError):
            pt.PythagoreanTriple(0, 4, 4)

    def test_sieve_and_prime_detection(self) -> None:
        primes = pt.sieve_of_eratosthenes(30)
        self.assertEqual(sorted(primes), [2, 3, 5, 7, 11, 13, 17, 19, 23, 29])
        self.assertEqual(pt.analyze_primes_in_triple(pt.PythagoreanTriple(5, 12, 13), primes), [5, 13])

    def test_prompt_states_real_maximum(self) -> None:
        prompts = []

        def fake_input(prompt: str) -> str:
            prompts.append(prompt)
            return "5"

        with patch("builtins.input", side_effect=fake_input):
            self.assertEqual(pt.get_valid_count(), 5)
        self.assertIn(f"1-{pt.MAX_TRIPLE_COUNT:,}", prompts[0])

    def test_large_count_requires_confirmation(self) -> None:
        answers = iter(["5000", "N", "20", ])
        with patch("builtins.input", side_effect=lambda _: next(answers)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pt.get_valid_count(), 20)


if __name__ == "__main__":
    unittest.main()
