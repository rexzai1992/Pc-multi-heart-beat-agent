from __future__ import annotations

from datetime import datetime

from shared.config import NodeConfig, OffHours
from shared.rules import is_off_hours


def test_off_hours_window_crosses_midnight():
    node = NodeConfig(
        role="worker",
        display_name="Worker",
        address="127.0.0.1",
        off_hours=OffHours(start="22:00", end="08:00"),
    )

    assert is_off_hours(node, datetime(2026, 1, 1, 23, 0))
    assert is_off_hours(node, datetime(2026, 1, 2, 7, 59))
    assert not is_off_hours(node, datetime(2026, 1, 2, 8, 0))
    assert not is_off_hours(node, datetime(2026, 1, 2, 12, 0))

