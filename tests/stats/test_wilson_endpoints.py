"""Wilson endpoints (review-14 final review, ruling 1), folded into loops (re-review of cd87abd, ruling 6).

Each loop covers every case it names and reports the failing n (and count) in its message, instead of one test per n.
- zero events: the lower bound is exactly 0.0, for every n from 1 to 3000
- every event: the upper bound is exactly 1.0, for every n from 1 to 3000
- every count at every n from 1 to 200: the point lies inside its own interval
- 3000 seeded random (n, count) pairs with n from 201 to 3000: the point lies inside its own interval
"""
import random

from triage.stats.intervals import wilson


def test_zero_events_lower_bound_is_exactly_zero_for_every_n_from_1_to_3000():
    failures = []
    for n in range(1, 3001):
        low, high = wilson(0, n)
        if low != 0.0 or not 0.0 < high < 1.0:
            failures.append((n, low, high))
    assert not failures, f"{len(failures)} of 3000 n values fail; first: {failures[:5]}"


def test_all_events_upper_bound_is_exactly_one_for_every_n_from_1_to_3000():
    failures = []
    for n in range(1, 3001):
        low, high = wilson(n, n)
        if high != 1.0 or not 0.0 < low < 1.0:
            failures.append((n, low, high))
    assert not failures, f"{len(failures)} of 3000 n values fail; first: {failures[:5]}"


def test_every_count_at_every_n_from_1_to_200_lies_inside_its_own_interval():
    failures = []
    cases = 0
    for n in range(1, 201):
        for k in range(n + 1):
            cases += 1
            low, high = wilson(k, n)
            if not (low <= k / n <= high) or not (0.0 <= low and high <= 1.0):
                failures.append((k, n, low, high))
    assert not failures, f"{len(failures)} of {cases} (count, n) cases fail; first: {failures[:5]}"


def test_3000_seeded_random_counts_with_n_from_201_to_3000_lie_inside_their_intervals():
    rng = random.Random(14)
    failures = []
    for _ in range(3000):
        n = rng.randint(201, 3000)
        k = rng.randint(0, n)
        low, high = wilson(k, n)
        if not (low <= k / n <= high):
            failures.append((k, n, low, high))
    assert not failures, f"{len(failures)} of 3000 random cases fail; first: {failures[:5]}"
