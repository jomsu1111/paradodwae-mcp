"""시험마다 가게 DB·오늘 날짜·코드 시드를 따로 둔다(운영 DB를 건드리지 않고, 같은 글자가 나오게)."""

import pytest

from paradodwae import store


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    monkeypatch.setenv("PARADODWAE_DB", str(tmp_path / "store.db"))
    monkeypatch.setenv("PARADODWAE_TODAY", "2026-12-11")
    monkeypatch.setenv("PARADODWAE_CODE_SEED", "7")
    store.reset_guard()
    yield
    store.reset_guard()
