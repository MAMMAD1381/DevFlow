from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.review.scheduler import (
    MAX_INTERVAL_DAYS,
    VALID_RATINGS,
    Rating,
    next_interval,
)


@pytest.mark.parametrize(
    ("current_interval", "rating", "expected"),
    [
        (0, "again", 0),
        (0, "good", 1),
        (0, "easy", 4),
        (1, "again", 0),
        (1, "good", 3),
        (1, "easy", 4),
        (3, "good", 9),
        (3, "easy", 12),
        (9, "good", 27),
        (9, "easy", 36),
        (27, "easy", 108),
        (81, "again", 0),
    ],
)
def test_next_interval(current_interval: int, rating: Rating, expected: int):
    assert next_interval(current_interval, rating) == expected


@pytest.mark.parametrize("current_interval", [0, 1, 3, 9, 27, 81])
def test_again_always_lapses_to_zero(current_interval: int):
    assert next_interval(current_interval, "again") == 0


def test_good_walks_the_doubling_schedule():
    """A word rated good every time: 1 -> 3 -> 9 -> 27 -> 81 days."""
    interval = 0
    for expected in (1, 3, 9, 27, 81):
        interval = next_interval(interval, "good")
        assert interval == expected


def test_easy_walks_the_own_schedule():
    """A word rated easy every time: 4 -> 16 -> 64 days."""
    interval = 0
    for expected in (4, 16, 64):
        interval = next_interval(interval, "easy")
        assert interval == expected


def test_easy_is_always_longer_than_good():
    for current_interval in (0, 1, 3, 9, 27):
        assert next_interval(current_interval, "easy") > next_interval(
            current_interval, "good"
        )


def test_invalid_rating_raises_value_error():
    with pytest.raises(ValueError):
        next_interval(0, "perfect")


def test_negative_interval_raises_value_error():
    with pytest.raises(ValueError):
        next_interval(-1, "good")


def test_non_integer_interval_raises_type_error():
    with pytest.raises(TypeError):
        next_interval("1", "good")  # type: ignore[arg-type]


@given(current_interval=st.integers(min_value=0, max_value=10_000))
def test_property_again_always_resets_to_zero(current_interval: int):
    assert next_interval(current_interval, "again") == 0


@given(
    current_interval=st.integers(min_value=0, max_value=10_000),
    rating=st.sampled_from(VALID_RATINGS),
)
def test_property_next_interval_is_non_negative_int(
    current_interval: int, rating: Rating
):
    result = next_interval(current_interval, rating)
    assert type(result) is int
    assert result >= 0


@given(current_interval=st.integers(min_value=0, max_value=10_000))
def test_property_easy_strictly_exceeds_good_and_both_increase(
    current_interval: int,
):
    good = next_interval(current_interval, "good")
    easy = next_interval(current_interval, "easy")
    assert easy > good > current_interval


@given(
    a=st.integers(min_value=0, max_value=10_000),
    delta=st.integers(min_value=0, max_value=10_000),
    rating=st.sampled_from(["good", "easy"]),
)
def test_property_positive_ratings_are_monotonic(a: int, delta: int, rating: Rating):
    b = a + delta
    assert next_interval(b, rating) >= next_interval(a, rating)


@given(current_interval=st.integers(max_value=-1))
def test_property_negative_intervals_always_rejected(current_interval: int):
    with pytest.raises(ValueError):
        next_interval(current_interval, "good")


@given(flag=st.booleans())
def test_property_booleans_rejected_as_intervals(flag: bool):
    with pytest.raises(TypeError):
        next_interval(flag, "good")  # type: ignore[arg-type]


def test_repeated_easy_reviews_never_overflow_datetime():
    interval = 0
    for _ in range(50):
        interval = next_interval(interval, "easy")
        assert 0 <= interval <= MAX_INTERVAL_DAYS
        scheduled = datetime.now(UTC) + timedelta(days=interval)
        assert scheduled.year < 4000


def test_legacy_oversized_interval_clamped_to_max():
    assert next_interval(2_000_000, "good") == MAX_INTERVAL_DAYS
    assert next_interval(2_000_000, "easy") == MAX_INTERVAL_DAYS
    assert next_interval(2_000_000, "again") == 0
