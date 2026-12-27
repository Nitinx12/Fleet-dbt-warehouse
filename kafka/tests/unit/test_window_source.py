"""Verify that Spark's JDBC query applies the warehouse time bounds."""

from datetime import UTC, datetime
from unittest.mock import Mock, call

import pytest
from fleet_stream.job import windows


@pytest.mark.unit
def test_read_raw_sends_time_range_and_watermark_in_the_jdbc_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Filter the PostgreSQL result before aggregating windows or alerts."""
    spark = Mock()
    reader = spark.read.format.return_value
    reader.option.return_value = reader
    reader.options.return_value = reader
    monkeypatch.setattr(windows, "jdbc_url", lambda: "jdbc:postgresql://fixture/demo")
    monkeypatch.setattr(windows, "jdbc_properties", dict)

    result = windows.read_raw(
        spark,
        datetime(2022, 1, 2, 10, 0, tzinfo=UTC),
        datetime(2022, 1, 2, 10, 30, tzinfo=UTC),
        datetime(2022, 1, 2, 10, 5, tzinfo=UTC),
    )

    assert result is reader.load.return_value
    expected_query = (
        "SELECT * FROM realtime.delivery_events_raw "
        "WHERE event_time >= '2022-01-02T10:00:00+00:00' "
        "AND event_time < '2022-01-02T10:30:00+00:00' "
        "AND event_time >= '2022-01-02T10:05:00+00:00'"
    )
    assert call("query", expected_query) in reader.option.call_args_list
