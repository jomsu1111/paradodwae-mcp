"""판매 앱의 자체 정책(법과 별개). 앱 공식 정책 페이지에서 옮긴 data/platforms.csv · platform_rules.csv만 쓴다.

법으로는 팔 수 있어도 앱 정책으로 글이 내려갈 수 있는 경우를 판정과 따로 보인다(판정 결과는 바꾸지 않는다).
표에 없는 앱은 짐작하지 않고 "확인하지 못한 앱"이라고 말한다."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from functools import lru_cache

from .formatting import josa
from .parse import Parsed, normalize
from .tables import DATA_DIR, Tables

VERDICTS = ("제한", "금지")  # 뒤로 갈수록 무거움
ICON = {"금지": "⛔", "제한": "⚠️"}


@dataclass(frozen=True)
class Platform:
    name: str
    aliases: tuple[str, ...]
    url: str
    checked: str
    title: str


@dataclass(frozen=True)
class PlatformRule:
    platform: str
    when: dict[str, tuple[str, ...]]
    verdict: str
    policy: str
    why: str
    # "liquor_kind!=전통주"처럼 적은 조건: 그 값이 아니면(모르면 포함) 맞는다
    unless: dict[str, tuple[str, ...]] = field(default_factory=dict)


def _conditions(when: str, negated: bool) -> dict[str, tuple[str, ...]]:
    out: dict[str, tuple[str, ...]] = {}
    for kv in (x for x in when.split(";") if x):
        k, v = kv.split("=", 1)
        if k.endswith("!") == negated:
            out[k.rstrip("!")] = tuple(v.split("|"))
    return out


def _read(name: str) -> list[dict[str, str]]:
    with open(DATA_DIR / name, encoding="utf-8", newline="") as f:
        return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


@lru_cache(maxsize=1)
def tables() -> tuple[dict[str, Platform], tuple[PlatformRule, ...]]:
    platforms = {
        r["platform"]: Platform(r["platform"], tuple(normalize(a) for a in r["aliases"].split("|") if a), r["url"], r["checked"], r["title"])
        for r in _read("platforms.csv")
    }
    rules = tuple(
        PlatformRule(
            r["platform"],
            _conditions(r["when"], negated=False),
            r["verdict"],
            r["policy"],
            r["why"],
            _conditions(r["when"], negated=True),
        )
        for r in _read("platform_rules.csv")
    )
    return platforms, rules


def check(t: Tables) -> list[str]:
    """앱 정책 표의 앱 이름·조건 사실·값이 규칙표와 맞는지."""
    platforms, rules = tables()
    errors: list[str] = check_wordings(t) + check_docs(t)
    for p in platforms.values():
        if not p.url.startswith("https://") or len(p.checked) != 10:
            errors.append(f"platform {p.name}: 주소·확인일")
    for r in rules:
        if r.platform not in platforms:
            errors.append(f"platform rule: 모르는 앱 {r.platform}")
        if r.verdict not in VERDICTS:
            errors.append(f"platform rule {r.platform}: verdict {r.verdict!r}")
        errors += _check_conditions(t, f"platform rule {r.platform}", r.when, r.unless)
    return errors


def _check_conditions(t: Tables, who: str, when: dict[str, tuple[str, ...]], unless: dict[str, tuple[str, ...]]) -> list[str]:
    errors = []
    for k, vs in [*when.items(), *unless.items()]:
        allowed = tuple(t.categories) if k == "category" else (t.facts[k].values if k in t.facts else None)
        if allowed is None:
            errors.append(f"{who}: 모르는 조건 {k}")
            continue
        errors += [f"{who}: {k}={v!r}" for v in vs if v not in allowed]
    return errors


@dataclass(frozen=True)
class PlatformWording:
    """앱 정책이 막는 상품명·상세페이지 표현(법 문구 검사 wording.csv와 따로). 예: 스마트스토어의 'A급·이미테이션'."""
    platform: str
    phrase: str  # 정규화한 글자
    display: str
    policy: str
    why: str
    url: str
    checked: str
    categories: tuple[str, ...] = ()  # 비면 모든 분류. 'A급 감귤'처럼 다른 뜻으로 쓰이는 분류를 빼려고 둔다


@lru_cache(maxsize=1)
def wordings() -> tuple[PlatformWording, ...]:
    if not (DATA_DIR / "platform_wording.csv").exists():
        return ()
    return tuple(PlatformWording(r["platform"], normalize(r["phrase"]), r["display"], r["policy"], r["why"], r["url"], r["checked"],
                                 tuple(c for c in r.get("categories", "").split("|") if c))
                 for r in _read("platform_wording.csv"))


def check_wordings(t: Tables | None = None) -> list[str]:
    platforms, _ = tables()
    errors = []
    for w in wordings():
        if t is not None:
            errors += [f"platform wording {w.display}: 분류 {c}" for c in w.categories if c not in t.categories]
        if w.platform not in platforms:
            errors.append(f"platform wording: 모르는 앱 {w.platform}")
        if not w.phrase or not w.url.startswith("https://") or len(w.checked) != 10:
            errors.append(f"platform wording {w.platform} {w.display}: 글자·주소·확인일")
    return errors


@dataclass(frozen=True)
class PlatformDoc:
    """앱이 이 물건을 올리기 전에 내라고 한 서류(platform_docs.csv). 조건 쓰는 법은 platform_rules.csv와 같다."""
    platform: str
    when: dict[str, tuple[str, ...]]
    unless: dict[str, tuple[str, ...]]
    docs: str
    url: str
    checked: str
    title: str


@lru_cache(maxsize=1)
def docs() -> tuple[PlatformDoc, ...]:
    if not (DATA_DIR / "platform_docs.csv").exists():
        return ()
    return tuple(PlatformDoc(r["platform"], _conditions(r["when"], negated=False), _conditions(r["when"], negated=True),
                             r["docs"], r["url"], r["checked"], r["title"])
                 for r in _read("platform_docs.csv"))


def check_docs(t: Tables | None = None) -> list[str]:
    platforms, _ = tables()
    errors = []
    for d in docs():
        who = f"platform docs {d.platform}"
        if d.platform not in platforms:
            errors.append(f"platform docs: 모르는 앱 {d.platform}")
        if not d.when or not d.docs or not d.url.startswith("https://") or len(d.checked) != 10:
            errors.append(f"{who}: 조건·서류·주소·확인일")
        if t is not None:
            errors += _check_conditions(t, who, d.when, d.unless)
    return errors


NEGATIONS_AFTER = ("아님", "아니", "아닙", "절대아", "없")


def wording_hits(platform: str, copy: str, category: str | None = None) -> list[PlatformWording]:
    """분류가 정해져 있으면 그 분류에 걸리는 표현만. '특A급'처럼 긴 표현이 걸리면 그 안의 'A급'은 따로 세지 않는다."""
    norm = normalize(copy or "")

    def used(ph: str) -> bool:  # '가품 아님'·'이미테이션 아니에요'처럼 바로 뒤에서 부정하면 쓴 것으로 치지 않는다
        i = norm.find(ph)
        while i >= 0:
            if not norm.startswith(NEGATIONS_AFTER, i + len(ph)):
                return True
            i = norm.find(ph, i + 1)
        return False

    cands = [w for w in wordings() if w.platform == platform and used(w.phrase)
             and (not w.categories or category is None or category in w.categories)]
    cands.sort(key=lambda w: -len(w.phrase))
    out: list[PlatformWording] = []
    for w in cands:
        if all(w.phrase not in o.phrase for o in out) and w.phrase not in {o.phrase for o in out}:
            out.append(w)
    return sorted(out, key=lambda w: norm.index(w.phrase))


def render_wording(platform_text: str, copy: str, category: str | None = None) -> str:
    """앱 정책 문구 문단. 앱이 표에 없거나 걸린 표현이 없으면 빈 문자열."""
    name, _ = find_platform(platform_text or "")
    hits = wording_hits(name, copy, category) if name else []
    if not hits:
        return ""
    lines = [f"- **\"{w.display}\"** — {w.policy} · {w.why} · 📚 [정책]({w.url}) (확인 {w.checked})" for w in hits]
    return f"### 🚫 {name} 정책상 쓰면 안 되는 표현 {len(hits)}개\n법과 따로 {name}가 막는 표현이에요. 빼고 올려 주세요.\n" + "\n".join(lines)


def find_platform(text: str) -> tuple[str | None, str]:
    """(표에 있는 앱 이름, 사용자가 적은 앱 이름). 표에 없으면 (None, 적은 이름)."""
    platforms, _ = tables()
    norm = normalize(text)
    for p in platforms.values():
        if any(a and a in norm for a in p.aliases):
            return p.name, p.name
    return None, (text or "").strip()


def _facts(p: Parsed) -> dict[str, str]:
    return {**p.facts, **({"category": p.category} if p.category else {})}


def _applies(facts: dict[str, str], r: PlatformRule | PlatformDoc) -> bool:
    return all(facts.get(k) in vs for k, vs in r.when.items()) and all(facts.get(k) not in vs for k, vs in r.unless.items())


def matches(p: Parsed, platform: str) -> list[PlatformRule]:
    _, rules = tables()
    facts = _facts(p)
    return [r for r in rules if r.platform == platform and _applies(facts, r)]


def doc_matches(p: Parsed, platform: str) -> list[PlatformDoc]:
    """이 물건을 올리려면 그 앱에 내야 하는 서류. 표에 없으면 빈 목록(서류가 필요 없다는 뜻이 아니다)."""
    facts = _facts(p)
    return [d for d in docs() if d.platform == platform and _applies(facts, d)]


def render(p: Parsed, platform_text: str) -> str:
    """앱 정책 문단(마크다운). platform_text가 비면 빈 문자열."""
    if not (platform_text or "").strip():
        return ""
    name, said = find_platform(platform_text)
    if name is None:
        known = "·".join(tables()[0])
        return (f"### ❔ {said} 판매 정책: 규칙표에 없어요\n"
                f"앱 자체 판매 금지 품목은 {known}만 공식 정책 페이지에서 옮겨 두었어요. {josa(said, '은', '는')} 앱 고객센터의 판매 금지 품목 안내를 확인해 주세요.")
    plat = tables()[0][name]
    hits = matches(p, name)
    source = f"📚 [{plat.title}]({plat.url}) (확인 {plat.checked})"
    if not hits:
        return (f"### ✅ {name} 판매 정책: 걸리는 항목이 없어요\n"
                f"{name} 공식 정책의 판매 금지·제한 목록에서 이 물건에 걸리는 항목을 찾지 못했어요. 법으로 팔 수 있는지는 판정을 따로 확인하세요.\n\n{source}")
    worst = max(hits, key=lambda r: VERDICTS.index(r.verdict)).verdict
    head = f"### {ICON[worst]} {name} 판매 정책: " + ("올릴 수 없어요" if worst == "금지" else "제한될 수 있어요")
    lines = [f"- {ICON[r.verdict]} **{r.policy}** — {r.why}" for r in hits]
    return f"{head}\n" + "\n".join(lines) + f"\n\n{source}"
