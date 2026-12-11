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
KEEP_MAX_DAYS = 400  # 다시 해야 할 기한이 있는 가게를 더 두는 한도(오늘부터)
MISS_LIMIT = 120  # 10분에 틀린 코드 120번. 잠금이 모든 사용자에게 걸리므로 여러 사람이 가끔 잘못 쳐도 닿지 않게 넉넉히(코드 6자는 추측 공간이 8억 개 남짓)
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
    # 할 일 안내 진행: (물건 이름, 할 일 id) → 완료일. 가게 단위 할 일은 물건 이름이 "".
    progress: dict[tuple[str, str], str] = field(default_factory=dict)
    # 사용자가 말한 연도별 통신판매 거래 횟수(통신판매업 신고 면제 기준 50회 알림용). 숫자만 둔다.
    orders: dict[int, int] = field(default_factory=dict)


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


_MEMORY = "file:paradodwae_store?mode=memory&cache=shared"
_chosen: dict[str, str] = {}  # 설정한 경로 → 실제로 쓰는 곳(쓸 수 없으면 다른 곳으로 옮긴다)
_keeper: sqlite3.Connection | None = None  # 메모리 DB는 연결이 하나라도 열려 있어야 남는다


def _open(target: str) -> sqlite3.Connection:
    if target == _MEMORY:
        return sqlite3.connect(target, timeout=5, uri=True, check_same_thread=False)
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(target, timeout=5)


def _target() -> str:
    """DB를 둘 곳. 설정한 경로에 쓸 수 없으면(읽기 전용 파일시스템 등) /tmp, 그래도 안 되면 메모리로 옮긴다."""
    global _keeper
    want = str(_db_path())
    if want in _chosen:
        return _chosen[want]
    import sys
    import tempfile

    for cand in (want, os.path.join(tempfile.gettempdir(), "paradodwae", "store.db"), _MEMORY):
        try:
            con = _open(cand)
            with con:
                con.execute("CREATE TABLE IF NOT EXISTS _probe(x INTEGER)")
                con.execute("INSERT INTO _probe VALUES (1)")
                con.execute("DELETE FROM _probe")
            if cand == _MEMORY:
                _keeper = con
            else:
                con.close()
            if cand != want:
                print(f"[paradodwae] DB 경로 {want}에 쓸 수 없어 {cand}를 씁니다", file=sys.stderr, flush=True)
            _chosen[want] = cand
            return cand
        except (sqlite3.Error, OSError) as e:
            print(f"[paradodwae] DB 후보 {cand} 실패: {e!r}", file=sys.stderr, flush=True)
    raise StoreError()


def _connect() -> sqlite3.Connection:
    try:
        con = _open(_target())
        con.execute(
            "CREATE TABLE IF NOT EXISTS stores(key TEXT PRIMARY KEY, created TEXT, baseline TEXT, checked_on TEXT, used_on TEXT)"
        )
        con.execute(
            "CREATE TABLE IF NOT EXISTS items(key TEXT, pos INTEGER, name TEXT, category TEXT, facts TEXT, certs TEXT,"
            " claims TEXT, PRIMARY KEY(key, name))"
        )
        con.execute(
            "CREATE TABLE IF NOT EXISTS progress(key TEXT, item TEXT, step TEXT, done_on TEXT, PRIMARY KEY(key, item, step))"
        )
        con.execute("CREATE TABLE IF NOT EXISTS orders(key TEXT, year INTEGER, count INTEGER, PRIMARY KEY(key, year))")
        # 옛 DB에는 keep_until 칸이 없다: 기한(보건증 1년 등)이 남은 가게는 이 날까지 지우지 않는다
        if "keep_until" not in {r[1] for r in con.execute("PRAGMA table_info(stores)")}:
            con.execute("ALTER TABLE stores ADD COLUMN keep_until TEXT")
        return con
    except (sqlite3.Error, OSError) as e:
        raise StoreError() from e


def _purge(con: sqlite3.Connection, today: date) -> None:
    cutoff = (today - timedelta(days=TTL_DAYS)).isoformat()
    old = [r[0] for r in con.execute(
        "SELECT key FROM stores WHERE used_on < ? AND (keep_until IS NULL OR keep_until < ?)", (cutoff, today.isoformat()))]
    for k in old:
        con.execute("DELETE FROM items WHERE key = ?", (k,))
        con.execute("DELETE FROM progress WHERE key = ?", (k,))
        con.execute("DELETE FROM orders WHERE key = ?", (k,))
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
            progress = {(i, s): d for i, s, d in con.execute(
                "SELECT item, step, done_on FROM progress WHERE key = ? ORDER BY item, step", (key,))}
            orders = dict(con.execute("SELECT year, count FROM orders WHERE key = ? ORDER BY year", (key,)).fetchall())
            return Store(key, *row, items=_load_items(con, key), progress=progress, orders=orders)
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
            con.execute("INSERT INTO stores(key, created, baseline, checked_on, used_on) VALUES (?, ?, ?, ?, ?)", (key, d, d, d, d))
            con.execute("DELETE FROM progress WHERE key = ?", (key,))  # 같은 키의 옛 기록이 남아 있지 않게
            con.execute("DELETE FROM orders WHERE key = ?", (key,))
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
                con.execute("DELETE FROM progress WHERE key = ?", (key,))
                con.execute("DELETE FROM orders WHERE key = ?", (key,))
                con.execute("DELETE FROM stores WHERE key = ?", (key,))
                return True
            items = _load_items(con, key)
            kept = [i for i in items if not _same(i.name, item)]
            if len(kept) == len(items):
                return False
            _write_items(con, key, kept)
            gone = [i.name for i in items if _same(i.name, item)]
            con.executemany("DELETE FROM progress WHERE key = ? AND item = ?", [(key, n) for n in gone])
            con.execute("UPDATE stores SET used_on = ? WHERE key = ?", (today.isoformat(), key))
            return True
    except sqlite3.Error as e:
        raise StoreError() from e
    finally:
        con.close()


def set_progress(store: Store, item: str, step: str, today: date, done: bool, renew: bool = False, on: date | None = None) -> None:
    """할 일 하나를 완료로 적거나(done) 지운다. item은 저장된 물건 이름 그대로, 가게 단위 할 일은 "".
    renew면 다시 한 날로 완료일을 바꾼다(보건증 다시 받기처럼 주기가 있는 할 일).
    on을 주면 완료일은 그 날로 적는다(같은 영업 물건에서 이어받을 때). 가게를 쓴 날은 today."""
    d = today.isoformat()
    when = (on or today).isoformat()
    con = _connect()
    try:
        with con:
            if done:
                verb = "REPLACE" if renew else "IGNORE"  # 보통은 첫 완료일 유지
                con.execute(f"INSERT OR {verb} INTO progress VALUES (?, ?, ?, ?)", (store.key, item, step, when))
            else:
                con.execute("DELETE FROM progress WHERE key = ? AND item = ? AND step = ?", (store.key, item, step))
            con.execute("UPDATE stores SET used_on = ? WHERE key = ?", (d, store.key))
    except sqlite3.Error as e:
        raise StoreError() from e
    finally:
        con.close()
    if done and renew:
        store.progress[(item, step)] = when
    elif done:
        store.progress.setdefault((item, step), when)
    else:
        store.progress.pop((item, step), None)
    store.used_on = d


def touch(store: Store, today: date) -> None:
    """안내만 보여 줄 때도 쓴 날로 친다(30일 삭제 기준)."""
    d = today.isoformat()
    con = _connect()
    try:
        with con:
            con.execute("UPDATE stores SET used_on = ? WHERE key = ?", (d, store.key))
    except sqlite3.Error as e:
        raise StoreError() from e
    finally:
        con.close()
    store.used_on = d


def set_orders(store: Store, year: int, count: int, today: date) -> None:
    """연도별 거래 횟수를 적는다(같은 해는 덮어쓴다)."""
    con = _connect()
    try:
        with con:
            con.execute("INSERT OR REPLACE INTO orders VALUES (?, ?, ?)", (store.key, year, count))
            con.execute("UPDATE stores SET used_on = ? WHERE key = ?", (today.isoformat(), store.key))
    except sqlite3.Error as e:
        raise StoreError() from e
    finally:
        con.close()
    store.orders[year] = count
    store.used_on = today.isoformat()


def set_keep_until(store: Store, until: date | None, today: date) -> None:
    """기한 알림을 위해 이 날까지 가게를 지우지 않는다(None이면 보통처럼 30일). 오늘부터 KEEP_MAX_DAYS를 넘지 않는다."""
    if until is not None:
        until = min(until, today + timedelta(days=KEEP_MAX_DAYS))
    con = _connect()
    try:
        with con:
            con.execute("UPDATE stores SET keep_until = ? WHERE key = ?", (until.isoformat() if until else None, store.key))
    except sqlite3.Error as e:
        raise StoreError() from e
    finally:
        con.close()
