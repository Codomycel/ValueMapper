"""Shared pytest fixtures: temp DB, frozen clock."""
import contextlib
import datetime
import os
import sys
import unittest.mock

import pytest

# Make the .automation package importable from tests/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.db import get_connection, init_schema

_IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def ist_dt(year, month, day, hour=0, minute=0, second=0):
    return datetime.datetime(year, month, day, hour, minute, second, tzinfo=_IST)


@pytest.fixture
def db_path(tmp_path):
    return str(tmp_path / "test_state.db")


@pytest.fixture
def db_conn(db_path):
    conn = get_connection(db_path)
    init_schema(conn)
    yield conn
    conn.close()


@pytest.fixture
def freeze_time():
    @contextlib.contextmanager
    def _freeze(dt: datetime.datetime):
        with unittest.mock.patch("core.quota._now_ist", return_value=dt):
            yield
    return _freeze
