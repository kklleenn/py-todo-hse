from datetime import datetime

import pytest

from app.core.domain import SortOrder, duration_seconds, now_utc


def test_duration_seconds_returns_signed_elapsed_time():
    start = datetime(2026, 12, 3, 10)
    end = datetime(2026, 12, 3, 10, 2, 30)

    assert duration_seconds(start, end) == 150
    assert duration_seconds(end, start) == -150


def test_now_utc_returns_naive_utc_datetime():
    value = now_utc()

    assert value.tzinfo is None


def test_sort_order_contains_supported_values():
    assert [item.value for item in SortOrder] == [
        "newest",
        "priority",
        "due",
    ]


@pytest.mark.parametrize("value", ["unknown", "oldest"])
def test_sort_order_rejects_unsupported_value(value):
    with pytest.raises(ValueError):
        SortOrder(value)
