"""가게 저장소(SQLite). 판매자가 파는 물건의 판정용 사실만 6자 가게 코드로 보관한다.

- 저장하는 것: 물건 이름·분류·사용자가 말한 사실 값·인증 이름·걸린 금지 표현·날짜. 원래 문장은 저장하지 않는다.
- DB 키는 코드의 SHA-256이다(코드 원문은 DB에 없다).
- 30일 동안 쓰지 않은 가게는 지운다. 가게당 물건 10개, 가게 2,000개까지.
- 못 찾은 조회가 10분에 30번을 넘으면 10분 동안 코드 조회를 멈춘다(코드 찍어 맞히기 막기).
- 로그를 남기지 않는다. 오류는 StoreError 하나로 바꿔 올린다(인자·코드를 메시지에 넣지 않는다).
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import secrets
import sqlite3
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 0·O·1·I·L 뺌
CODE_LEN = 6
MAX_ITEMS = 10
MAX_STORES = 2000
TTL_DAYS = 30
MISS_LIMIT = 30
MISS_WINDOW = 600.0  # 초
DEFAULT_DB = Path(__file__).resolve().parent.parent / "var" / "store.db"

_misses: deque[float] = deque()
_locked_until = 0.0
_lock = threading.Lock()


class StoreError(Exception):
    """저장소를 쓰지 못함(디스크·잠금 등)."""


class Locked(Exception):
    """못 찾은 조회가 너무 많아 잠시 멈춤."""


@dataclass
class StoredItem:
    name: str
    category: str = ""
    facts: dict[str, str] = field(default_factory=dict)
    certs: tuple[str, ...] = ()
    claims: tuple[str, ...] = ()  # 금지 표현(표의 display)


@dataclass
class Store:
    key: str
    created: str
    baseline: str
    checked_on: str
    used_on: str
    items: list[StoredItem]


# ---- 코드 ----

def normalize_code(text: str) -> str | None:
    """'abc-234' → 'ABC234'. 모양이 다르면 None."""
    code = re.sub(r"[\s\-]", "", text or "").upper()
    if len(code) != CODE_LEN or any(ch not in ALPHABET for ch in code):
        return None
    return code


_CODE_IN_TEXT = re.compile(r"(?<![A-Za-z0-9])[A-Za-z2-9]{3}-?[A-Za-z2-9]{3}(?![A-Za-z0-9])")


def find_code(text: str) -> str | None:
    """문장 속 가게 코드(영문 대문자가 섞인 6자). 영어 낱말을 코드로 오인하지 않게 숫자나 대문자가 있어야 한다."""
    for m in _CODE_IN_TEXT.finditer(text or ""):
        raw = m.group(0)
        if not any(ch.isdigit() or ch.isupper() for ch in raw):
            continue
        code = normalize_code(raw)
        if code:
            return code
    return None


def _new_code(rng) -> str:
    return "".join(rng.choice(ALPHABET) for _ in range(CODE_LEN))


def _rng():
    seed = os.environ.get("PARADODWAE_CODE_SEED", "").strip()
    return random.Random(int(seed)) if seed else secrets.SystemRandom()


def key_of(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


# ---- 추측 막기 ----

def reset_guard() -> None:
    global _locked_until
    with _lock:
        _misses.clear()
        _locked_until = 0.0


def _guard_check() -> None:
    if time.monotonic() < _locked_until:
        raise Locked()


def _guard_miss() -> None:
    global _locked_until
    now = time.monotonic()
    with _lock:
        _misses.append(now)
        while _misses and now - _misses[0] > MISS_WINDOW:
            _misses.popleft()
        if len(_misses) > MISS_LIMIT:
            _locked_until = now + MISS_WINDOW
            _misses.clear()


# ---- DB ----

def _db_path() -> Path:
    return Path(os.environ.get("PARADODWAE_DB", "").strip() or DEFAULT_DB)


def _connect() -> sqlite3.Connection:
    try:
        path = _db_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(path, timeout=5)
        con.execute(
            "CREATE TABLE IF NOT EXISTS stores(key TEXT PRIMARY KEY, created TEXT, baseline TEXT, checked_on TEXT, used_on TEXT)"
        )
        con.execute(
            "CREATE TABLE IF NOT EXISTS items(key TEXT, pos INTEGER, name TEXT, category TEXT, facts TEXT, certs TEXT,"
            " claims TEXT, PRIMARY KEY(key, name))"
        )
        return con
    except (sqlite3.Error, OSError) as e:
        raise StoreError() from e


def _purge(con: sqlite3.Connection, today: date) -> None:
    cutoff = (today - timedelta(days=TTL_DAYS)).isoformat()
    old = [r[0] for r in con.execute("SELECT key FROM stores WHERE used_on < ?", (cutoff,))]
    for k in old:
        con.execute("DELETE FROM items WHERE key = ?", (k,))
        con.execute("DELETE FROM stores WHERE key = ?", (k,))


def _same(a: str, b: str) -> bool:
    return re.sub(r"\s+", "", a) == re.sub(r"\s+", "", b)


def _load_items(con, key: str) -> list[StoredItem]:
    rows = con.execute(
        "SELECT name, category, facts, certs, claims FROM items WHERE key = ? ORDER BY pos", (key,)
    ).fetchall()
    return [StoredItem(n, c or "", json.loads(f), tuple(json.loads(ce)), tuple(json.loads(cl))) for n, c, f, ce, cl in rows]


def _write_items(con, key: str, items: list[StoredItem]) -> None:
    con.execute("DELETE FROM items WHERE key = ?", (key,))
    for pos, it in enumerate(items):
        con.execute(
            "INSERT INTO items VALUES (?, ?, ?, ?, ?, ?, ?)",
            (key, pos, it.name, it.category, json.dumps(it.facts, ensure_ascii=False, sort_keys=True),
             json.dumps(list(it.certs), ensure_ascii=False), json.dumps(list(it.claims), ensure_ascii=False)),
        )


def merge(items: list[StoredItem], new: list[StoredItem]) -> tuple[list[StoredItem], list[str]]:
    """같은 이름(공백 무시)이면 합친다: 새로 말한 사실이 이기고 인증·금지 표현은 합집합.
    한도(10개)를 넘는 새 물건은 넣지 않고 이름을 돌려준다."""
    out = [StoredItem(i.name, i.category, dict(i.facts), i.certs, i.claims) for i in items]
    over: list[str] = []
    for n in new:
        old = next((i for i in out if _same(i.name, n.name)), None)
        if old:
            old.category = n.category or old.category
            old.facts.update(n.facts)
            old.certs = tuple(dict.fromkeys(old.certs + n.certs))
            old.claims = tuple(dict.fromkeys(old.claims + n.claims))
        elif len(out) < MAX_ITEMS:
            out.append(StoredItem(n.name, n.category, dict(n.facts), n.certs, n.claims))
        else:
            over.append(n.name)
    return out, over


def load_store(code: str, today: date) -> Store | None:
    """코드로 가게를 읽는다. 없으면 None(그리고 추측 카운터 +1). 잠겨 있으면 Locked."""
    _guard_check()
    con = _connect()
    try:
        with con:
            _purge(con, today)
            key = key_of(code)
            row = con.execute("SELECT created, baseline, checked_on, used_on FROM stores WHERE key = ?", (key,)).fetchone()
            if not row:
                _guard_miss()
                return None
            return Store(key, *row, items=_load_items(con, key))
    except sqlite3.Error as e:
        raise StoreError() from e
    finally:
        con.close()


def create_store(items: list[StoredItem], today: date) -> tuple[str | None, list[str]]:
    """새 가게. 가득 찼으면 (None, [])."""
    con = _connect()
    rng = _rng()
    try:
        with con:
            _purge(con, today)
            if con.execute("SELECT COUNT(*) FROM stores").fetchone()[0] >= MAX_STORES:
                return None, []
            for _ in range(5):
                code = _new_code(rng)
                key = key_of(code)
                if not con.execute("SELECT 1 FROM stores WHERE key = ?", (key,)).fetchone():
                    break
            else:
                raise StoreError()
            d = today.isoformat()
            con.execute("INSERT INTO stores VALUES (?, ?, ?, ?, ?)", (key, d, d, d, d))
            merged, over = merge([], items)
            _write_items(con, key, merged)
            return code, over
    except sqlite3.Error as e:
        raise StoreError() from e
    finally:
        con.close()


def save_items(code: str, items: list[StoredItem], today: date) -> tuple[bool, list[str]]:
    """있는 가게에 물건을 합쳐 넣는다. (찾았나, 한도로 못 넣은 이름)."""
    _guard_check()
    con = _connect()
    try:
        with con:
            _purge(con, today)
            key = key_of(code)
            if not con.execute("SELECT 1 FROM stores WHERE key = ?", (key,)).fetchone():
                _guard_miss()
                return False, []
            merged, over = merge(_load_items(con, key), items)
            _write_items(con, key, merged)
            con.execute("UPDATE stores SET used_on = ? WHERE key = ?", (today.isoformat(), key))
            return True, over
    except sqlite3.Error as e:
        raise StoreError() from e
    finally:
        con.close()


def mark_checked(store: Store, today: date) -> str:
    """점검 기록. 날짜가 바뀌었을 때만 baseline을 지난 점검일로 옮긴다(같은 날 몇 번이든 같은 글자).
    돌려주는 값은 이번 점검의 기준일(이 날 뒤에 시행된 법을 '바뀐 법'으로 본다)."""
    d = today.isoformat()
    baseline, checked = store.baseline, store.checked_on
    if d > checked:
        baseline, checked = checked, d
    con = _connect()
    try:
        with con:
            con.execute(
                "UPDATE stores SET baseline = ?, checked_on = ?, used_on = ? WHERE key = ?",
                (baseline, checked, d, store.key),
            )
    except sqlite3.Error as e:
        raise StoreError() from e
    finally:
        con.close()
    store.baseline, store.checked_on, store.used_on = baseline, checked, d
    return baseline


def delete(code: str, item: str, today: date) -> bool:
    """item이 비면 가게 전체, 있으면 그 물건만. 지운 것이 있으면 True."""
    _guard_check()
    con = _connect()
    try:
        with con:
            _purge(con, today)
            key = key_of(code)
            if not con.execute("SELECT 1 FROM stores WHERE key = ?", (key,)).fetchone():
                _guard_miss()
                return False
            if not item.strip():
                con.execute("DELETE FROM items WHERE key = ?", (key,))
                con.execute("DELETE FROM stores WHERE key = ?", (key,))
                return True
            items = _load_items(con, key)
            kept = [i for i in items if not _same(i.name, item)]
            if len(kept) == len(items):
                return False
            _write_items(con, key, kept)
            con.execute("UPDATE stores SET used_on = ? WHERE key = ?", (today.isoformat(), key))
            return True
    except sqlite3.Error as e:
        raise StoreError() from e
    finally:
        con.close()
