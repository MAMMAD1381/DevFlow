import pytest

from app.review.scheduler import Rating, next_interval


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
