"""Dùng lại hạ tầng test của api/tests (Postgres + Valkey thật)."""
import os
import sys

TESTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tests")
sys.path.insert(0, os.path.abspath(TESTS))

from conftest import anyio_backend, database, harness  # noqa: E402,F401
