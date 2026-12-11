"""사용자 원문과 에이전트가 채운 칸에서 품목과 사실을 뽑는다.

원칙
- 원문이 먼저다. 에이전트가 채운 칸은 원문에 없는 사실만 메운다.
- 품목 이름이 함축하는 사실도 쓴다(고춧가루 → 분쇄).
- "안 빻고", "빻지 않고"처럼 부정된 말은 버린다.
- 손댄 정도(processing)처럼 combine: max인 사실은 나온 값 중 가장 많이 손댄 값을 쓴다.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass, field

from .tables import Fact, Item, Tables, Wording, particle

# 품목 이름 뒤에 붙어도 되는 말(조사·어미). 이것 말고 다른 글자가 붙으면 다른 물건이다.
# 한국어 합성어는 뒤가 머리라서 "오이소박이"는 오이가 아니라 소박이, "반찬가게"는 가게다.
_ENDING = re.compile(
    r"(?:이랑|하고|으로|에서|까지|처럼|이나|이라|이고|이에요|예요|이요|인데|을|를|이|가|은|는|도|만|랑|로|에|의|와|과|나|고|요|들)*"
)
_PUNCT = re.compile(r"^[^\w]+|[^\w]+$")


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


@dataclass(frozen=True)
class Hit:
    start: int
    end: int
    key: str  # 값 이름, 품목 별칭, 인증 이름 등


# "집에서 만든 거 아니고"처럼 별칭 뒤에 짧은 말(만든·키운 등) 하나를 두고 부정하는 경우
# "소고기 육포"의 소고기는 재료다. 물건이 정한 축산물 종류(육포=육가공품)가 문장의 재료 이름을 이긴다
_ITEM_FIRST = ("meat_kind",)
_NOT_OWN_WORK = ("위탁판매", "사입", "브랜드 공식 판매", "해외 구매대행", "해외 직접 수입", "직구한 물건", "내가 쓰던 물건", "위탁 제조(OEM)")
_NOT_THAT = re.compile(r"^[가-힣]{1,3}?(?:거|건|게|것은|것이)아니")
# 표시·인증·허락 단서 바로 뒤의 부정·모름("KC 마크가 안 보여요", "신고번호는 안 받았어요",
# "허락받았는지는 모르겠어요", "정품 아닐 수도"): 있다고 읽지 않고 되묻게 한다
_UNSURE_AFTER = re.compile(
    r"^(?:번호|마크|표시|인증|글자)?(?:은|는|이|가|도|을|를)?"
    r"(?:안(?:보|붙|찍|적|받|돼있|되어)|못(?:받|봤|찾)|모르|몰라|몰랐|지워|"
    r"있었나|있었는지|있는지|붙어있는지|받았는지|받았나|았는지|었는지|뭔지|아닐|"
    r"확인안|확인못|확인은아직|기억이안|기억안|확인이안|잘안|미부착|미표시|안달|분실|떨어|닳|해당없|있나|가물|맞나|같긴|확실하지|확실치|확실하진|확실히는|건지|붙일|붙이려|진행중|위조|가짜|직접붙|찢어|훼손|흐려|"
    r"아직(?:안|못|없|전|준비|미|확인|모르|몰)|(?:(?![어아해예]요|[습입]니다|[았었했겠]다)[가-힣]){0,6}?(?:지|지도|지는)않|(?:(?![어아해예]요|[습입]니다|[았었했겠]다)[가-힣]){0,6}?(?:은|본|한|인|진|단|낸)적(?:이|은|도)?없|(?:인증)?서(?:를|가|는|도)?(?:없|분실|잃)|신청중|신청했|신청해|신청할|만료|기간이지|기간지|취소됐|취소된|준비중|받을예정|예정)"
)


# 부정·모름 어미(_UNSURE_AFTER)는 표시·인증·허락처럼 '있다/받았다'를 묻는 사실에만 쓴다.
# 광고 문구·품목·작업장·기한에 쓰면 "면역력 확실히 높아져요"의 금지 표현까지 지워진다.
UNSURE_FACTS = frozenset({"kc", "chem_no", "food_mark", "rights", "permit", "supplier_docs"})
# 모름 어미가 섞였어도 끝내 있다/받았다고 말한 문장만 긍정으로 본다(짧은 정해진 꼴만)
_SURE = re.compile(
    r"^(?:은|는|이|가|도|을|를)?(?:신청해서|신청했고|신청했더니|신청해)받았|^(?:가|이|은|는)?있나봤더니있|"
    r"^(?:가|이|은|는)?있는지확인했(?:어요|고|는데|더니)?있|^(?:가|이|은|는)?확실히있|^(?:은|는)?가짜아니고진짜"
    r"|^(?:(?!안|못|없|않|아니|미|모르|분실|위조|가짜)[가-힣]){0,5}?(?:잊|빠뜨리|빼먹|변하|떨어지|지워지|훼손되|바래|흐려지|가리)지(?:는|도)?않|^(?:(?!안|못|없|않|아니|미|모르|분실|위조|가짜)[가-힣]){0,5}?(?:문제된|문제가된|문제있었던|걸린|지적받은)적(?:이|은)?없"
)


def _negated(t: Tables, norm: str, start: int, end: int, unsure: bool = False) -> bool:
    if unsure and _SURE.search(norm[end : end + 16]):
        return False  # "KC 마크 있는지 확인했어요 있어요", "확실히 있어요", "신청해서 받았어요"
    before = norm[max(0, start - 2) : start]
    after = norm[end : end + 4]
    after2 = norm[end + 1 : end + 5] if norm[end : end + 1] in ("은", "는", "을", "를", "도") else ""  # "허락을 못 받았어요"
    return (
        any(before.endswith(n) for n in t.negations_before)
        or any(after.startswith(n) or (after2 and after2.startswith(n)) for n in t.negations_after)
        or bool(_NOT_THAT.match(norm[end : end + 9]))
        or (unsure and not re.search(r"없|^미|안붙|안받|안돼|안된|짝퉁|가품|레플|이미테이션|무단|몰래|국유|위조|가짜|불법", norm[start:end]) and bool(_UNSURE_AFTER.match(norm[end : end + 12])))
    )


def _find(t: Tables, norm: str, pairs: list[tuple[str, str]], unsure: bool = False) -> list[Hit]:
    """pairs: (별칭, key). 부정되지 않은 모든 등장을 위치순으로."""
    hits: list[Hit] = []
    for alias, key in pairs:
        if not alias:
            continue
        i = norm.find(alias)
        while i >= 0:
            if not _negated(t, norm, i, i + len(alias), unsure):
                hits.append(Hit(i, i + len(alias), key))
            i = norm.find(alias, i + 1)
    hits.sort(key=lambda h: (h.start, -(h.end - h.start), h.key))
    return hits


def _token_hits(t: Tables, text: str, pairs: list[tuple[str, str]]) -> list[Hit]:
    """한 글자 별칭(잼, 꿀, 술 …)은 낱말 전체(조사 허용)로만 찾는다."""
    hits: list[Hit] = []
    norm = normalize(text)
    pos = 0
    for raw in re.split(r"\s+", (text or "").lower()):
        if not raw:
            continue
        tok = _PUNCT.sub("", raw)
        offset = pos + raw.find(tok) if tok else pos
        for alias, key in pairs:
            if tok.startswith(alias) and _ENDING.fullmatch(tok[len(alias) :]):
                if not _negated(t, norm, offset, offset + len(alias)):
                    hits.append(Hit(offset, offset + len(alias), key))
        pos += len(raw)
    return hits


@functools.lru_cache(maxsize=64)
def _kept(low: str) -> tuple[int, ...]:
    """띄어쓰기를 지운 문장의 글자마다 원문 위치(문장당 한 번만 만든다)."""
    return tuple(i for i, ch in enumerate(low) if not ch.isspace())


def _ends_word(text: str, end: int) -> bool:
    """띄어쓰기를 지운 위치 end(끝)가 원문에서 낱말 끝인지(뒤에 조사·어미만 붙었는지)."""
    low = (text or "").lower()
    kept = _kept(low)
    j = kept[end - 1] + 1
    suffix = []
    while j < len(low) and (low[j].isalnum()):
        suffix.append(low[j])
        j += 1
    return _ENDING.fullmatch("".join(suffix)) is not None


def item_hits(t: Tables, text: str) -> tuple[list[Item], list[str]]:
    """(낱말로 온전히 나온 품목들, 다른 낱말 안에 걸쳐 나온 별칭들)."""
    items, partial, _ = _item_hits(t, text)
    return items, partial


def mask_items(t: Tables, text: str) -> str:
    """품목 이름을 지운 정규화 문장. "통조림"의 "조림"을 조리로 읽지 않고,
    "산에서 고사리 뜯어서"처럼 품목이 끼어든 표현도 "산에서뜯어서"로 이어 읽는다."""
    norm = list(normalize(text))
    for h in _item_hits(t, text)[2]:
        for i in range(h.start, h.end):
            norm[i] = ""
    out = "".join(norm)
    for word in t.false_friends:  # "직접 만나서"·"나이키"·"아이 키운"은 직접 제조·생산이 아니다
        out = out.replace(word, "")
    return out


def _item_hits(t: Tables, text: str) -> tuple[list[Item], list[str], list[Hit]]:
    norm = normalize(text)
    long_pairs = [(it.alias, it.alias) for it in t.items if len(it.alias) > 1]
    short_pairs = [(it.alias, it.alias) for it in t.items if len(it.alias) == 1]
    raw = _find(t, norm, long_pairs)
    partial = [h.key for h in raw if not _ends_word(text, h.end)]
    hits = [h for h in raw if _ends_word(text, h.end)] + _token_hits(t, text, short_pairs)
    hits.sort(key=lambda h: (h.start, -(h.end - h.start), h.key))
    kept: list[Hit] = []
    for h in hits:  # 겹치면 긴 쪽만(고추가루 안의 고추 등)
        if not any(k.start <= h.start and h.end <= k.end for k in kept):
            kept.append(h)
    by_alias = {it.alias: it for it in t.items}
    return [by_alias[h.key] for h in kept], partial, kept


def _in_head(t: Tables, item: str, it: Item) -> bool:
    """품목 별칭이 이름의 마지막 낱말(머리 명사)에 걸렸는지. 이름에 그 품목이 없으면(문장에서 찾음) 참."""
    words = [w for w in re.split(r"\s+", (item or "").lower()) if w]
    if len(words) < 2 or it.alias not in normalize(item):
        return True
    norm = normalize(item)
    head_start = len(norm) - len(normalize(words[-1]))
    i = norm.find(it.alias)
    while i >= 0:  # "수제 비누"의 수제비누처럼 마지막 낱말까지 걸치면 머리 명사다
        if i + len(it.alias) > head_start:
            return True
        i = norm.find(it.alias, i + 1)
    return False


def find_item(t: Tables, text: str) -> Item | None:
    items, _ = item_hits(t, text)
    if not items:
        return None
    # "고추로 고춧가루 만들어" → 같은 분류면 더 많이 손댄 품목이 실제로 파는 물건이다
    levels = t.facts["processing"].values

    def level(it: Item) -> int:
        p = it.implied.get("processing")
        return levels.index(p) if p else -1

    first = best = items[0]
    for it in items[1:]:
        if it.category == first.category and level(it) > level(best):
            best = it
    return best


def _by_others(fact: Fact, norm: str, h: Hit) -> bool:
    """"공장에서 만든 소시지를 사입"처럼 남이 한 일을 꾸미는 말이면 참. "우리 공장에서 만든"은 거짓."""
    before = norm[: h.start]
    for marker in fact.others_before.get(h.key, ()):
        if before.endswith(marker):
            head = before[: len(before) - len(marker)]
            return not any(head.endswith(o) for o in fact.own_before)
    return False


OEM = "위탁 제조(OEM)"
_WAS = re.compile(r"^[가-힣]{0,5}?(?:던|다가|[었았였]는데(?:이제|지금|요즘)|[었았였]지만(?:이제|지금|요즘))")
_RESOLD = {"사입", "위탁판매", "내가 쓰던 물건"}
_GAVE_UP = ("비싸서", "비싸", "려다", "려고했", "할까", "포기", "돈이없", "대신직접")
def _drops(norm: str, h: Hit, k: Hit) -> bool:
    """직구한 물건은 뒤에 '수입해서'처럼 수입한다는 말이 올 때만 버린다('타오바오에서 샀어요'는 산 곳일 뿐)."""
    return not (h.key == "직구한 물건" and k.key == "해외 직접 수입" and "수입" not in norm[k.start : k.end])


_SELF_MADE = ("직접", "집에서", "혼자", "손수", "제가만", "제가구", "내가만", "내가구")  # 이런 말이 있으면 약한 별칭(우리 브랜드)을 맡겨 만든 것으로 보지 않는다


# "소비기한 이틀 지난", "유통기한 3개월 넘긴", "기한이 어제 끝났어요": 기한과 동사 사이의 기간 말을 지워 별칭에 닿게 한다
_EXPIRY_GAP = re.compile(
    r"(기한|날짜)(?:이|가|은|는)?"
    r"(?:\d+(?:일|주|주일|개월|달|년)|하루|이틀|사흘|나흘|닷새|열흘|이레|며칠|몇일|몇주|몇달|일주일|한주|이주|일이주|보름|한달|한달반|한두달|두달|석달|반년|일년|어제|좀|조금|살짝|약간|벌써|이미|꽤|한참|많이|오래|오래전|오래전에|작년|작년에|지난달|지난주|진작|예전|예전에|아주|엄청|훨씬|한참전|며칠전|어제|어제로|어제까지)+"
    r"(?:이|가|정도|쯤|넘게|이상|에|에는|전에)?(?=지|넘|경과|끝|만료)"
)


# "중국에서 과자 사와서", "베트남에서 들여온": 나라 이름+에서 뒤의 사 오기는 국내 사입이 아니라 해외에서 들여오는 것
_ABROAD_BUY = re.compile(
    r"(?:중국|일본|베트남|태국|대만|홍콩|미국|캐나다|호주|유럽|독일|프랑스|이탈리아|영국|스페인|필리핀|인도네시아|말레이시아|"
    r"싱가포르|인도|몽골|러시아|동남아|해외|외국|현지|노르웨이|칠레|뉴질랜드|페루|멕시코|브라질|라쿠텐|큐텐|아이허브)(?:에서|거|꺼|것)"
    r"[가-힣a-z0-9]{0,8}?(?:들여|사와|사온|사왔|떼와|떼온|떼왔|떼다|사다가|사서|주문|보내준|보내온)"
    r"|(?:해외|외국)(?:여행|출장)(?:가서|갔다가|때|에서|중에)?[가-힣a-z0-9]{0,8}?(?:사와|사온|사왔|들여)"
    r"|(?:수입산|외국산|중국산|일본산|베트남산|태국산|미국산|칠레산|노르웨이산|호주산|뉴질랜드산|필리핀산|페루산|러시아산)"
    r"[가-힣a-z0-9]{0,8}?(?:들여|직수입|직접수입|수입해)"
    r"|(?:필리핀|태국|베트남|중국|일본|미국|칠레|노르웨이)[가-힣a-z0-9]{0,8}?(?:들여와|들여온|직수입|대량수입)"
    r"|(?:중국|일본|베트남|태국|미국|칠레|노르웨이|뉴질랜드|호주|필리핀|현지)(?:업체|농가|공장|시장|거래처|도매상)(?:에서|한테)[가-힣a-z0-9]{0,8}?(?:떼와|떼온|사와|사온|들여)"
)
# "유통기한 지나기 전에", "끝나려면 한 달 남았어요": 아직 안 지난 임박 처분
_EXPIRY_SOON = re.compile(r"기한(?:이|은|가)?(?:지나|넘기|끝나)(?=기전|기까지|려면|면|기직전)")


def _rewrite(norm: str) -> str:
    dur = r"(?:\d+(?:일|주|주일|개월|달|년)|하루|이틀|사흘|닷새|열흘|며칠|몇일|몇주|몇달|일주일|한주|보름|한달|한두달|두달|석달|반년|일년|한참|꽤|많이|넉넉히|어제)"
    norm = re.sub(r"기한(?:이|은|가)?" + dur + r"(?:이상|넘게)남", "기한남은", norm)  # "소비기한 한 달 넘게 남았어요"
    norm = _EXPIRY_GAP.sub(r"\1", norm)  # 기간 낱말을 먼저 지워야 "오래전에 지난 건 폐기" 치환이 맞는다
    later = lambda m: re.search(r"(?<!안)지났|(?<!안)지난거(?!아니)|팔아요지난|(?<!안)넘었|(?<!안)넘겼", m.string[m.end():])
    norm = re.sub(r"기한(?:이)?지난(?:건|거|것은|건은|거는)(?:폐기|버려|버리|반품)(?=요|해요|했어요|했고|했습니다|하고|합니다|립니다|렸어요|렸고)", lambda m: m.group(0) if later(m) else "기한안지난것만", norm)
    norm = re.sub(r"(?:이건|이거|이것은|이번건|이번거|얘는|지금파는건)(?:이미|벌써)?" + dur + r"?(?:전에|전)?(?:이|가)?(?=지났(?!나)|지난거(?!아니)|지난건데|넘었|넘겼|만료(?!안|되지|까지|전|일|임박|가안|는안))", "기한", norm)  # "이건 하루 지났어요"
    norm = re.sub(r"기한(?:이)?지난(?:건|거|것은|건은|거는)안(?=팔(?:아요|지|기로|거)|팝니|올려요|올리지)", lambda m: m.group(0) if later(m) else "기한안지난것만", norm)  # "기한 지난 건 안 팔아요"
    norm = _EXPIRY_GAP.sub(r"\1", norm)
    norm = _EXPIRY_SOON.sub("기한임박", norm)
    return _ABROAD_BUY.sub(lambda m: m.group(0) + "해외에서사입", norm)


def fact_values(t: Tables, fact: Fact, text: str) -> list[str]:
    """원문에서 이 사실의 값들을 위치순(중복 없이)으로."""
    norm = _rewrite(normalize(text))
    pairs = [(normalize(a), v) for v in fact.values for a in fact.aliases[v]]
    hits = [h for h in _find(t, norm, pairs, fact.name in UNSURE_FACTS) if not _by_others(fact, norm, h)]
    hits = [h for h in hits if not any(k.start > h.start and k.key in fact.dropped_if_later.get(h.key, ()) and _drops(norm, h, k) for k in hits)]
    if not hits and fact.weak and not any(w in norm for w in _SELF_MADE):  # 다른 별칭이 하나도 없고 곁말(맡긴다는 뜻의 말)이 있을 때만 약한 별칭을 본다
        weak = [
            (normalize(a), v)
            for v, aliases in fact.weak.items()
            if not fact.weak_cues.get(v) or any(normalize(c) in norm for c in fact.weak_cues[v])
            for a in aliases
        ]
        hits = [h for h in _find(t, norm, weak) if not _by_others(fact, norm, h)]
    keys = {h.key for h in hits}
    if len(keys) > 1:  # "공유주방에서 만들던 반찬을 집에서": 하던 것(~던·~다가)은 버리고 바꾸려는 새 상태로 판정한다
        now = [h for h in hits if not _WAS.match(norm[h.end : h.end + 10])]
        if now and len({h.key for h in now}) < len(keys):
            hits, keys = now, {h.key for h in now}
    brand = any(normalize(a) in norm for a in fact.weak.get(OEM, ()))
    if OEM in keys and ((keys & _RESOLD and not brand) or (any(w in norm for w in _SELF_MADE) and any(w in norm for w in _GAVE_UP))):
        hits = [h for h in hits if h.key != OEM]  # "OEM으로 만든 제품을 사입", "맡기면 비싸서 집에서 직접"
    out: list[str] = []
    for h in hits:
        if h.key not in out:
            out.append(h.key)
    return out


def labeled_answers(t: Tables, message: str) -> tuple[dict[str, str], str]:
    """질문이 알려 준 형식("원래 문장 / 칸 이름: 값")의 답을 칸별로 읽고, 그 조각을 뺀 문장을 돌려준다.
    값은 그 칸 안에서만 찾는다("식품용 표시: 없음"의 '식품용 표시'를 '있음' 별칭으로 읽지 않게)."""
    by_label = {normalize(f.label): f for f in t.facts.values()}
    found: dict[str, str] = {}
    rest: list[str] = []
    for seg in re.split(r"[/\n]", message or ""):
        m = re.match(r"^\s*([^:：]{1,20}?)\s*[:：]\s*(.+?)\s*$", seg)
        fact = by_label.get(normalize(m.group(1))) if m else None
        if fact is None:
            # 되물음에 짧게 한 답("… / 집이요"): 첫 조각(원래 문장)이 아니고 조각 전체가 짧은 답일 때만
            shorts = [(f.name, v) for f in t.facts.values() if rest and (v := short_value(f, seg))] if not m else []
            if len(shorts) == 1:
                found[shorts[0][0]] = shorts[0][1]
                continue
            rest.append(seg)
            continue
        raw = normalize(m.group(2))
        exact = [v for v in fact.values if normalize(v) == raw]
        sv = short_value(fact, m.group(2))
        vals = exact or ([sv] if sv else []) or fact_values(t, fact, m.group(2)) or _loose_value(fact, raw, m.group(2))
        if vals:
            found[fact.name] = _combine(fact, vals)
        else:  # 못 읽은 답은 값만 남긴다(칸 이름 "산 주인 허락"을 '허락 받음'으로 읽지 않게)
            rest.append(m.group(2))
    return found, "/".join(rest)


_YES = ("있어요", "있음", "있습니다", "있어", "네", "예", "응", "ㅇㅇ", "붙어있어요", "붙어있음", "받았어요", "받았음", "받았습니다")
_NO = ("없어요", "없음", "없습니다", "없어", "아니요", "아뇨", "아니", "아니오", "안", "못")


_UNSURE = ("모르", "모름", "몰라", "못했", "못함", "같은데", "같아", "듯", "확실", "아마도", "글쎄", "봤", "확인", "찾았", "근데", "일부", "보여", "보이")


def _loose_value(fact: Fact, raw: str, raw_text: str = "") -> list[str]:
    """되물음 답이 값 이름과 딱 맞지 않을 때: "있어요"/"없어요", 또는 값 이름 한 개에만 들어 있는 말("직구")."""
    names = list(fact.values)
    if any(u in raw for u in _UNSURE):
        return []
    first = normalize((raw_text or "").split()[0]) if (raw_text or "").split() else raw
    for words, keys in ((_YES, ("있음", "받음")), (_NO, ("없음",))):
        if first.rstrip(".!~,") in words:
            hit = [v for v in names if normalize(v).endswith(keys)]
            if len(hit) == 1:
                return hit
    hit = [v for v in names if len(raw) >= 2 and raw in normalize(v)]
    return hit if len(hit) == 1 else []


_SHORT_END = re.compile(r"(?:에서요|에서|이에요|예요|이요|요|입니다|이다|임|[.!~ ])*$")


def short_value(fact: Fact, text: str) -> str | None:
    """조각 전체가 짧은 답("집이요", "가게")이면 그 값."""
    raw = _SHORT_END.sub("", normalize(text))
    for v, words in fact.short.items():
        if raw in words:
            return v
    return None


def _param_values(t: Tables, fact: Fact, value: str) -> list[str]:
    value = (value or "").strip()
    if not value:
        return []
    if value in fact.values:
        return [value]
    sv = short_value(fact, value)
    return [sv] if sv else fact_values(t, fact, value)


def _combine(fact: Fact, values: list[str]) -> str | None:
    if not values:
        return None
    if fact.combine == "max":
        return max(values, key=fact.values.index)
    for v in fact.prefer:
        if v in values:
            return v
    return values[0]


def _as_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    return str(v)


@dataclass
class Parsed:
    message: str
    item: Item | None
    category: str | None  # 판정에 쓸 분류
    name: str  # 출력에 쓸 물건 이름
    confirm: tuple[str, ...]  # 분류가 엇갈려 되물어야 하면 (표 분류, 에이전트 분류)
    facts: dict[str, str]  # 원문·칸·품목에서 확인된 사실
    assumed: dict[str, str]  # 기본값으로 둔 사실
    certs: tuple[str, ...]
    claims: tuple[Wording, ...]
    notes: list[str] = field(default_factory=list)
    inferred: frozenset[str] = frozenset()  # 사용자가 말하지 않고 품목표·함축으로만 채운 사실


def find_certs(t: Tables, text: str) -> list[str]:
    norm = normalize(text)
    pairs = [(normalize(a), c) for c, aliases in t.certs.items() for a in aliases]
    out: list[str] = []
    for h in _find(t, norm, pairs, unsure=True):  # "인증 신청 중", "인증 만료"는 받은 게 아니다
        if h.key not in out:
            out.append(h.key)
    return [c for c in t.certs if c in out]


def find_claims(t: Tables, text: str, certs: tuple[str, ...], category: str | None) -> tuple[Wording, ...]:
    """그 분류에서 금지된 표현만 찾는다(같은 "치료"도 식품·화장품 근거가 다르다).
    "면.역.력"·"유·기·농"처럼 글자 사이에 점을 찍어 피하는 꼴도 잡는다(99.9%의 점은 숫자 사이라 둔다)."""
    norm = re.sub(r"(?<=[가-힣a-z])[.·ㆍ•‧_*~-]+(?=[가-힣a-z])", "", normalize(text))
    if category:
        table = [w for w in t.wording if category in w.categories]
    else:  # 분류를 모르면 표현마다 표의 첫 줄로 본다
        table = list({w.phrase: w for w in reversed(t.wording)}.values())[::-1]
    hits = _find(t, norm, [(w.phrase, w.phrase) for w in table])
    # 긴 표현에 포함된 짧은 표현은 따로 세지 않는다(유기재배 안의 유기 등)
    kept: list[Hit] = []
    for h in sorted(hits, key=lambda h: (h.start, -(h.end - h.start))):
        if any(k.start <= h.start and h.end <= k.end for k in kept):
            continue
        kept.append(h)
    found = {h.key for h in kept}
    return tuple(w for w in table if w.phrase in found and w.unless_cert not in certs)


def resolve_category(t: Tables, value: str) -> str | None:
    v = normalize(value).replace("·", "")
    for name in t.categories:
        if normalize(name).replace("·", "") == v:
            return name
    return None


def parse(
    t: Tables, message: str = "", item: str = "", category: str = "", claims=None, certs=None, **fields: str
) -> Parsed:
    notes: list[str] = []
    # 에이전트가 준 물건 이름이 먼저다("짠 우유로 치즈"의 물건은 치즈). 이름이 품목표에 없으면 문장에서 찾는다
    it = (find_item(t, item) if item else None) or find_item(t, message)
    if it is None:
        # "홍삼청"처럼 확인이 필요한 함정 품목이 다른 낱말 안에 있으면 그것도 본다
        by_alias = {x.alias: x for x in t.items}
        for alias in item_hits(t, message)[1] + (item_hits(t, item)[1] if item else []):
            if by_alias[alias].trap == "확인":
                it = by_alias[alias]
                break

    agent_cat = resolve_category(t, category) if category else None
    if category and not agent_cat:
        notes.append(particle(f"분류 '{category}'", "은", "는") + " 없는 분류라 뺐어요")
    confirm: tuple[str, ...] = ()
    if it is None:
        cat = agent_cat
    elif agent_cat is None or agent_cat == it.category:
        cat = it.category
        if it.trap:
            notes.append(it.note)
    elif it.trap == "고정" and item and not _in_head(t, item, it):
        # "콘택트렌즈 케이스"·"담배 케이스": 함정 품목이 앞 낱말(꾸미는 말)일 뿐이면 에이전트 분류를 따른다
        cat = agent_cat
        notes.append(f"'{item.strip()}'에서 " + particle(it.alias, "은", "는") + f" 꾸미는 말로 보고 {agent_cat} 분류로 봤어요. " + particle(it.alias, "을", "를") + " 파는 거라면 다시 알려 주세요")
    elif it.trap == "고정":
        cat = it.category
        notes.append(f"{it.note}. 그래서 {agent_cat} 대신 {it.category} 분류로 봤어요")
    elif it.trap == "확인":
        cat = None
        confirm = (it.category, agent_cat)
        notes.append(it.note)
    else:
        cat = agent_cat  # 품목표는 힌트일 뿐, 대화를 본 에이전트의 분류를 따른다
    name = (item or "").strip() or (it.name if it else "")
    if it and cat == it.category and not item:
        name = it.name

    facts: dict[str, str] = {}
    inferred: set[str] = set()
    answered, message_rest = labeled_answers(t, message)
    masked = mask_items(t, message_rest)
    # 에이전트가 준 물건 이름을 지운 문장도 읽는다("산에서 고사리 뜯어서" → 산에서뜯어서).
    # 이름 안의 사실("블루투스 이어폰", "화장품 샘플")을 잃지 않게 두 문장 결과를 합친다.
    joined = masked.replace(normalize(item), "") if normalize(item) else masked
    segs = [s for s in message_rest.split("/") if s.strip()]
    for fname in t.fact_order:
        fact = t.facts[fname]
        from_msg = fact_values(t, fact, masked)
        from_msg += [v for v in fact_values(t, fact, joined) if v not in from_msg]
        # "… / 집 주방이요 / 아 아니다 공유주방이요": 이어 붙인 답끼리 엇갈리면 뒤에 한 답(번복)이 앞선다
        if len(from_msg) > 1 and len(segs) > 1:
            for seg in reversed(segs[1:]):
                later = fact_values(t, fact, mask_items(t, seg))
                if later:
                    from_msg = later + [v for v in from_msg if v not in later]
                    break
        from_param = _param_values(t, fact, _as_text(fields.get(fname)))
        if fields.get(fname) and not from_param:
            notes.append(particle(f"{fact.label} '{_as_text(fields.get(fname))}'", "은", "는") + " 알아듣지 못해 뺐어요")
        implied = [it.implied[fname]] if it and fname in it.implied else []
        # 받아서 파는 물건(사입·위탁·구매대행·수입)의 "고춧가루=분쇄"는 남이 한 일이라 판매자의 손댐으로 보지 않는다
        if fname == "processing" and facts.get("source") in _NOT_OWN_WORK:
            implied = []
        if fact.combine == "max":
            cands = from_msg + from_param + implied
            # 분류가 가질 수 없는 값(가공식품 유통의 "장조림"→조리)이 말한 값("그대로")을 덮지 않게 한다
            pg = (t.categories[cat].get("processing_group") if cat else None) if fname == "processing" else None
            allowed = [v for v in cands if v in fact.groups.get(pg, ())] if pg else cands
            value = _combine(fact, allowed or cands)
        elif fname in _ITEM_FIRST and implied and not from_param:
            value = _combine(fact, implied)
        else:
            value = _combine(fact, from_msg) or _combine(fact, from_param) or _combine(fact, implied)
        if fname in answered:  # "칸 이름: 값"으로 직접 답한 것이 가장 앞선다
            value = answered[fname]
        if value:
            facts[fname] = value
            if not from_msg and not from_param and fname not in answered:
                inferred.add(fname)

    # 어떤 값이면 뜻이 없어지는 다른 사실은 버린다(공장에 맡겨 만든 물건의 '어디서 만드나')
    for fname, value in list(facts.items()):
        for f2 in t.facts[fname].drops.get(value, ()):
            if f2 in facts and f2 not in answered:
                del facts[f2]
                inferred.discard(f2)

    # 한 사실이 다른 사실을 함축하면 채운다(KC 표시가 있으면 KC 대상 제품이다)
    for fname, value in list(facts.items()):
        for f2, v2 in t.facts[fname].implies.get(value, {}).items():
            if f2 not in facts:
                facts[f2] = v2
                inferred.add(f2)

    # 분류가 값을 정해 둔 사실(어린이제품은 모두 KC 대상)은 말과 달라도 그 값으로 본다
    for f2, v2 in ((t.categories[cat].get("fixed") or {}).items() if cat else ()):
        if facts.get(f2) not in (None, v2):
            notes.append(particle(cat, "은", "는") + f" 모두 {particle(t.facts[f2].shown(v2), '이라', '라')} 그렇게 봤어요")
        facts[f2] = v2

    defaults = {f: t.facts[f].default for f in t.fact_order if t.facts[f].default}
    if cat:
        defaults.update(t.categories[cat].get("assume") or {})
    if cat in ("농산물", "수산물") and facts.get("source") == "직접 제조":
        defaults.pop("processing", None)  # 직접 만들었다면 '그대로'로 볼 수 없으니 얼마나 손댔는지 묻는다
    if facts.get("source") == "내가 쓰던 물건":  # 쓰던 걸 판다는 말은 거의 늘 한두 번 처분이다
        defaults.setdefault("repeat", "한두 번")
    assumed = {f: v for f, v in defaults.items() if f not in facts}

    cert_list = find_certs(t, message)
    for c in find_certs(t, _as_text(certs)) + [c for c in _as_text(certs).split(",") if c.strip() in t.certs]:
        c = c.strip()
        if c not in cert_list:
            cert_list.append(c)
    cert_tuple = tuple(c for c in t.certs if c in cert_list)
    claim_tuple = find_claims(t, message + "\n" + _as_text(claims), cert_tuple, cat)
    return Parsed(
        message, it, cat, name, confirm, facts, assumed, cert_tuple, claim_tuple, notes, frozenset(inferred)
    )
