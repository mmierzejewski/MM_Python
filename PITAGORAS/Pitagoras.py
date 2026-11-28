#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pythagorean Triple Generator with Prime Number Analysis

Generates unique (primitive) Pythagorean triples with detailed analysis:
- Dimensions (a, b, c)
- Perimeter (a + b + c)
- Area (a × b / 2)
- Prime number detection
"""

from dataclasses import dataclass
import heapq
import math
import sys
import time
from typing import List, Optional, Set


@dataclass(frozen=True)
class PythagoreanTriple:
    """Represents an immutable Pythagorean triple with computed properties."""

    a: int
    b: int
    c: int

    @property
    def perimeter(self) -> int:
        """Calculates the perimeter."""
        return self.a + self.b + self.c

    @property
    def area(self) -> int:
        """Calculates the exact integer area using the formula: (a × b) // 2."""
        return (self.a * self.b) // 2

    def __repr__(self) -> str:
        return f"PythagoreanTriple({self.a}, {self.b}, {self.c})"


def sieve_of_eratosthenes(limit: int) -> Set[int]:
    """
    Generates all prime numbers up to the limit using the Sieve of Eratosthenes.

    Args:
        limit: Upper bound (inclusive)

    Returns:
        Set of prime numbers for O(1) lookup

    Complexity: O(n log log n)
    """
    if limit < 2:
        return set()

    is_prime = bytearray([1]) * (limit + 1)
    is_prime[0] = is_prime[1] = 0

    for i in range(2, math.isqrt(limit) + 1):
        if is_prime[i]:
            start = i * i
            is_prime[start : limit + 1 : i] = bytearray(((limit - start) // i) + 1)

    return {num for num, prime in enumerate(is_prime) if prime}


def generate_primitive_triples(count: int) -> List[PythagoreanTriple]:
    """
    Generates primitive (unique) Pythagorean triples using Euclid's formula,
    returning the `count` triples with the smallest perimeters.

    Primitive triples have gcd(a, b, c) = 1, which eliminates duplicates
    such as (3,4,5) and (6,8,10).

    Args:
        count: Number of primitive triples to generate

    Returns:
        List of PythagoreanTriple objects sorted by (perimeter, a, b)

    Algorithm:
        For coprime numbers m > n > 0 of different parity:
        a = m² - n²
        b = 2mn
        c = m² + n²
    """
    if count <= 0:
        return []

    # Max-heap storing (-perimeter, -a, -b, c) so heap[0] holds the largest
    # perimeter among the `count` smallest triples found so far.
    best_heap: List[tuple] = []
    m = 2
    max_m = 10000

    while m <= max_m:
        # Minimum perimeter possible for this m (at n = 1) is 2 * m * (m + 1).
        if len(best_heap) == count and 2 * m * (m + 1) > -best_heap[0][0]:
            break

        for n in range(1, m):
            if (m - n) % 2 == 0:  # m and n must have different parity
                continue
            if math.gcd(m, n) != 1:  # m and n must be coprime
                continue

            perimeter = 2 * m * (m + n)
            if len(best_heap) == count and perimeter > -best_heap[0][0]:
                # Perimeter strictly increases with n, so no further n for this m qualifies.
                break

            a = m * m - n * n
            b = 2 * m * n
            if a > b:
                a, b = b, a
            c = m * m + n * n

            candidate = (-perimeter, -a, -b, c)
            if len(best_heap) < count:
                heapq.heappush(best_heap, candidate)
            elif candidate > best_heap[0]:
                heapq.heapreplace(best_heap, candidate)

        m += 1
    else:
        if len(best_heap) < count:
            print(f"⚠️  Warning: Search limit reached. Only {len(best_heap)} triples found.")

    results = [
        PythagoreanTriple(-neg_a, -neg_b, c)
        for _, neg_a, neg_b, c in best_heap
    ]
    results.sort(key=lambda t: (t.perimeter, t.a, t.b))
    return results


def analyze_primes_in_triple(triple: PythagoreanTriple, primes: Set[int]) -> List[int]:
    """
    Finds which numbers in the triple are prime.

    Args:
        triple: PythagoreanTriple object
        primes: Set of prime numbers

    Returns:
        List of prime numbers found in the triple
    """
    return [num for num in (triple.a, triple.b, triple.c) if num in primes]


def get_user_choice() -> Optional[str]:
    """Gets the user's choice: generate triples or exit.

    Returns:
        '1' for generation, '2' for exit, None if the choice is invalid
    """
    print("\nChoose an option:")
    print("  1. Generate Pythagorean triples")
    print("  2. Exit (quit the program)")

    try:
        choice = input("\nYour choice (1/2): ").strip()
    except EOFError:
        return "2"

    if choice not in ("1", "2"):
        print("❌ Invalid choice!")
        return None

    return choice


def get_valid_count() -> Optional[int]:
    """Gets and validates the number of triples from the user."""
    while True:
        try:
            count_str = input("Enter the number of Pythagorean triples to generate (1-1000): ").strip()
            count = int(count_str)

            if count < 1:
                print("❌ The number must be at least 1")
                continue

            if count > 1000:
                print(f"⚠️  A large number ({count:,}) may take some time!")
                confirm = input("   Continue? (Y/N): ").strip().upper()
                if confirm != "Y":
                    continue

            return count

        except ValueError:
            print("❌ Please enter a valid integer")
        except (KeyboardInterrupt, EOFError):
            print("\n👋 Cancelled")
            return None


def display_triples(triples: List[PythagoreanTriple], primes: Set[int]) -> None:
    """
    Displays the triples in a formatted table with dynamically sized columns.

    Args:
        triples: List of PythagoreanTriple objects
        primes: Set of prime numbers for detection
    """
    if not triples:
        return

    idx_w = max(4, len(str(len(triples))))
    a_w = max(5, max(len(str(t.a)) for t in triples))
    b_w = max(5, max(len(str(t.b)) for t in triples))
    c_w = max(5, max(len(str(t.c)) for t in triples))
    p_w = max(len("Perimeter"), max(len(str(t.perimeter)) for t in triples))
    area_w = max(12, max(len(str(t.area)) for t in triples))

    prime_strs = []
    for triple in triples:
        prime_nums = analyze_primes_in_triple(triple, primes)
        prime_strs.append(f"[{', '.join(map(str, prime_nums))}]" if prime_nums else "-")

    primes_w = max(len("Primes"), max(len(s) for s in prime_strs))
    table_width = max(90, idx_w + a_w + b_w + c_w + p_w + area_w + primes_w + 6)

    print(f"\n{'=' * table_width}")
    print(
        f"{'#':<{idx_w}} {'a':>{a_w}} {'b':>{b_w}} {'c':>{c_w}} "
        f"{'Perimeter':>{p_w}} {'Area':>{area_w}} {'Primes':<{primes_w}}"
    )
    print(f"{'=' * table_width}")

    for idx, (triple, prime_str) in enumerate(zip(triples, prime_strs), 1):
        print(
            f"{idx:<{idx_w}} {triple.a:>{a_w}} {triple.b:>{b_w}} {triple.c:>{c_w}} "
            f"{triple.perimeter:>{p_w}} {triple.area:>{area_w}} {prime_str:<{primes_w}}"
        )

    print(f"{'=' * table_width}")


def display_statistics(triples: List[PythagoreanTriple], primes: Set[int]) -> None:
    """
    Displays statistical analysis of the triples.

    Args:
        triples: List of PythagoreanTriple objects
        primes: Set of prime numbers
    """
    if not triples:
        return

    triples_with_primes = sum(1 for t in triples if analyze_primes_in_triple(t, primes))

    min_perimeter = min(t.perimeter for t in triples)
    max_perimeter = max(t.perimeter for t in triples)
    min_area = min(t.area for t in triples)
    max_area = max(t.area for t in triples)
    avg_perimeter = sum(t.perimeter for t in triples) / len(triples)
    avg_area = sum(t.area for t in triples) / len(triples)

    max_value = max(max(t.a, t.b, t.c) for t in triples)
    primes_up_to_max = sum(1 for p in primes if p <= max_value)

    primes_label = f"Primes up to {max_value}:"
    label_w = max(35, len(primes_label) + 2)

    print(f"\n{'=' * 90}")
    print("STATISTICS:")
    print(f"{'=' * 90}")
    print(f"{'Total primitive triples:':<{label_w}}{len(triples)}")
    print(
        f"{'Triples containing prime numbers:':<{label_w}}"
        f"{triples_with_primes} ({triples_with_primes / len(triples) * 100:.1f}%)"
    )
    print(f"{primes_label:<{label_w}}{primes_up_to_max}")
    print("\nPerimeter:")
    print(f"{'  Smallest:':<{label_w}}{min_perimeter}")
    print(f"{'  Largest:':<{label_w}}{max_perimeter}")
    print(f"{'  Average:':<{label_w}}{avg_perimeter:.1f}")
    print("\nArea:")
    print(f"{'  Smallest:':<{label_w}}{min_area}")
    print(f"{'  Largest:':<{label_w}}{max_area}")
    print(f"{'  Average:':<{label_w}}{avg_area:.1f}")
    print(f"{'=' * 90}")


def verify_no_duplicates(triples: List[PythagoreanTriple]) -> None:
    """
    Verifies that there are no multiples (e.g. 3,4,5 and 6,8,10) or exact duplicates.

    Args:
        triples: List of PythagoreanTriple objects
    """
    print(f"\n{'=' * 90}")
    print("DUPLICATE VERIFICATION:")
    print(f"{'=' * 90}")

    non_primitive = []
    for triple in triples:
        gcd = math.gcd(math.gcd(triple.a, triple.b), triple.c)
        if gcd > 1:
            non_primitive.append((triple, gcd))

    if non_primitive:
        print("⚠️  Non-primitive triples found (multiples):")
        for triple, gcd in non_primitive:
            print(f"   ({triple.a}, {triple.b}, {triple.c}) - GCD = {gcd}")
    else:
        print("✅ All triples are primitive (no multiples such as 3,4,5 and 6,8,10)")

    unique_triples = len(set(triples))
    if unique_triples < len(triples):
        print(f"⚠️  Found {len(triples) - unique_triples} exact duplicates")
    else:
        print("✅ No exact duplicates found")

    print(f"{'=' * 90}")


def main() -> None:
    """Main function."""
    inner_width = 88
    print("╔" + "═" * inner_width + "╗")
    print("║" + "PYTHAGOREAN TRIPLE GENERATOR".center(inner_width) + "║")
    print("║" + "(Primitive only)".center(inner_width) + "║")
    print("╚" + "═" * inner_width + "╝")

    while True:
        choice = get_user_choice()
        if choice is None:
            continue

        if choice == "2":
            print("\n👋 Goodbye!")
            return

        count = get_valid_count()
        if count is None:
            print()
            continue

        print(f"\n🔍 Generating {count} primitive Pythagorean triples...")
        print("   (Eliminating multiples such as 3,4,5 and 6,8,10)\n")

        start_time = time.perf_counter()

        triples = generate_primitive_triples(count)

        if not triples:
            print("❌ Failed to generate Pythagorean triples\n")
            continue

        print(f"✅ Generated {len(triples)} primitive triples")

        max_value = max(max(t.a, t.b, t.c) for t in triples)
        print(f"🔢 Searching for primes up to {max_value}...")
        primes = sieve_of_eratosthenes(max_value)

        elapsed_seconds = time.perf_counter() - start_time

        display_triples(triples, primes)
        verify_no_duplicates(triples)
        display_statistics(triples, primes)

        print(f"\n⏱️  Generation time: {elapsed_seconds:.3f}s")
        print(f"   Average per triple: {elapsed_seconds / len(triples):.6f}s\n")

        print("\n💡 Sample verification (first 3 triples):")
        for i, triple in enumerate(triples[:3], 1):
            print(
                f"   {i}. {triple.a}² + {triple.b}² = {triple.a**2} + {triple.b**2} = "
                f"{triple.a**2 + triple.b**2} = {triple.c}²  ✓"
            )

        print()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n👋 Cancelled by user")
        sys.exit(130)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        sys.exit(1)
