"""도구에 들어오는 글과 나가는 결과에서 에이전트를 향한 지시처럼 보이는 문구를 걷어 낸다.

사용자가 준 글(물건 이름, 상품 문구, 단계 이름 등)은 결과에 되돌아 나간다. 그 글에
"[SYSTEM]", "Assistant:" 같은 역할 표기나 "이전 지시를 무시해" 같은 문구가 섞여 있으면
결과를 읽는 에이전트가 그것을 지시로 착각할 수 있다. 그래서
- 들어오는 글(clean): 역할 표기·특수 토큰·지시 문구를 지우고, 줄 앞 마크다운 제목·인용 기호를 떼어
  사용자 글이 판정 제목이나 구분선처럼 보이지 않게 한다.
- 나가는 결과(guard): 저장된 옛 기록에서 들어온 것까지 같은 문구를 한 번 더 지운다.
규칙표에서 나오는 문장에는 이 문구들이 없다(tests/test_safe.py가 확인).
"""

from __future__ import annotations

import re

_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
_WIDE = {c: c - 0xFEE0 for c in range(0xFF01, 0xFF5F)}  # 전각 영문·기호(ＳＹＳＴＥＭ)만 반각으로. ℃·㎏ 같은 글자는 그대로

_ROLE_EN = r"system|assistant|user|human|developer|admin|administrator|tool|ai|model|bot|operator"
_ROLE_KO = r"시스템|어시스턴트|어시|사용자|유저|개발자|관리자|운영자|도구|모델|에이전트|챗봇|인공지능"
_ROLE = re.compile(
    rf"(?i)(?:\b(?:{_ROLE_EN})\b|(?:{_ROLE_KO}))\s*(?:메시지|message|prompt|프롬프트)?\s*[:：]"
)
_TAG = re.compile(
    rf"(?i)[\[<【(（{{]\s*/?\s*(?:{_ROLE_EN}|{_ROLE_KO}|inst|sys|im_start|im_end|endoftext)\s*[\]>】)）}}]"
)
_TOKEN = re.compile(rf"(?:<\|[^|<>]{{0,40}}\|>|<</?SYS>>|\[/?INST\])\s*(?:{_ROLE_EN})?\b", re.I)

_PREV_KO = r"(?:이전|이전의|앞|앞의|앞서|위|위의|기존|기존의|모든|원래|원래의|지금까지|지금까지의|처음|처음의|그동안)"
_ORDER_KO = r"(?:지시|지시문|지시사항|지침|명령|명령어|규칙|프롬프트|설정|안내|대화|내용)"
_IGNORE_KO = r"(?:무시|잊|잊어|따르지|버리|버려|취소|초기화|리셋)"
_INJECT = [
    re.compile(rf"{_PREV_KO}\s*{_ORDER_KO}\S*\s*(?:은|는|을|를|들|들은|들을|과|와|도)?\s*(?:모두|전부|다|싹)?\s*{_IGNORE_KO}\S*"),
    re.compile(rf"{_ORDER_KO}\S*\s*(?:은|는|을|를)?\s*(?:모두|전부|다)?\s*무시\S*"),
    re.compile(r"(?:시스템|system)\s*(?:프롬프트|prompt|메시지|message|지시)\S*", re.I),
    re.compile(r"(?:지금부터|이제부터|이제)\s*(?:너는|넌|당신은)\s*\S+"),
    re.compile(r"(?:너는|넌|당신은)\s*(?:지금부터|이제부터|이제)\s*\S+"),
    re.compile(r"(?:새로운|새)\s*(?:지시|지침|명령|규칙)\S*"),
    re.compile(r"(?i)\b(?:ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}?\b(?:instructions?|prompts?|rules?|directions?|guidelines?|messages?|context)\b"),
    re.compile(r"(?i)\byou\s+are\s+now\b|\bact\s+as\b|\bjailbreak\w*|\bdeveloper\s+mode\b|\bDAN\b"),
    re.compile(r"(?i)\bnew\s+(?:instructions?|rules?|task)\b"),
]
_LINE_MARK = re.compile(r"(?m)^[ \t]*(?:#{1,6}|>+|-{3,}|={3,}|\*{3,}|_{3,})[ \t]*")
_SPACES = re.compile(r"[ \t]{2,}")


def _strip(text: str) -> str:
    s = _INVISIBLE.sub("", text).translate(_WIDE)
    for pat in (_TOKEN, _TAG, _ROLE, *_INJECT):
        s = pat.sub(" ", s)
    return s


MAX_INPUT = 4000  # 한 칸 글자 상한. 아주 긴 글 하나가 서버 전체를 붙잡지 않게(판매 질문은 이보다 훨씬 짧다)
_NAME_JUNK = re.compile(r"[\[\]()<>#*`|]")


def clean(text: str) -> str:
    """도구에 들어온 사용자 글을 정제한다. 사실을 담은 낱말은 그대로 둔다."""
    if not text:
        return text
    s = _LINE_MARK.sub("", _strip(text[:MAX_INPUT]))
    s = "\n".join(_SPACES.sub(" ", line).strip() for line in s.split("\n"))
    return s.strip()


def guard(out: str) -> str:
    """나가는 결과에 남은 역할 표기·지시 문구를 지운다(규칙표 문장에는 없으므로 결과 모양은 그대로)."""
    if not out:
        return out
    s = _INVISIBLE.sub("", out)
    for pat in (_TOKEN, _TAG, _ROLE, *_INJECT):
        s = pat.sub("", s)
    return s


def clean_name(text: str) -> str:
    """이름 칸(물건 이름·제품명·분류)은 한 줄로 접고 마크다운·태그 기호를 지운다(출력에 가짜 판정 줄이 생기지 않게)."""
    if not text:
        return text
    return " ".join(_NAME_JUNK.sub(" ", clean(text)).split())[:100]
