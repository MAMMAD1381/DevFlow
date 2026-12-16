from typing import Literal, get_args

Rating = Literal["again", "good", "easy"]

VALID_RATINGS = get_args(Rating)

# Cap intervals (~1,000 years) so repeated positive reviews cannot overflow
# Python datetime.max (year 9999) when computing datetime.now(UTC) + timedelta(days=...).
MAX_INTERVAL_DAYS = 365_000


def next_interval(current_interval: int, rating: Rating) -> int:
    """
    - "again" -> due immediately (0 days).
    - "good"  -> 1 day on the first success, then interval * 3 (capped).
    - "easy"  -> 4 days on the first success, then interval * 4 (capped).
    """
    if rating not in VALID_RATINGS:
        raise ValueError(f"rating must be one of {VALID_RATINGS}, got {rating!r}")

    if type(current_interval) is not int:
        raise TypeError(
            f"current_interval must be an int, got {type(current_interval).__name__}"
        )

    if current_interval < 0:
        raise ValueError("current_interval must be greater than or equal to 0")

    if rating == "again":
        return 0

    if current_interval == 0:
        return 1 if rating == "good" else 4

    multiplier = 3 if rating == "good" else 4
    return min(current_interval * multiplier, MAX_INTERVAL_DAYS)
