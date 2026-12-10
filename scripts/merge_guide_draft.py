"""조사 초안 폴더(steps.yaml·sources.csv·laws.csv·docs.yaml)를 저장소 data/에 병합. 사용: python merge_guide.py <draft_dir> [STEP_ID ...(제외)]"""
import re, sys, csv, io
from pathlib import Path
import yaml
d = Path(sys.argv[1]); skip = set(sys.argv[2:])
data = Path("data")
steps_txt = (data / "steps.yaml").read_text()
draft = (d / "steps.yaml").read_text()
# 초안 블록을 들여쓰기 2칸 id 기준으로 나눈다
blocks = {}
cur = None
for line in draft.splitlines():
    m = re.match(r"^  ([A-Z0-9_]+):\s*$", line)
    if m: cur = m.group(1); blocks[cur] = []; continue
    if cur and line.startswith("    "): blocks[cur].append(line)
    elif cur and line.strip() and not line.startswith("#"): cur = None
existing = yaml.safe_load(steps_txt)["steps"]
added = []
for sid, lines in blocks.items():
    if sid in skip or not lines: continue
    assert sid in existing, sid
    have = set(existing[sid]) ; keys = {re.match(r"    ([a-z_]+):", l).group(1) for l in lines if re.match(r"    [a-z_]+:", l)}
    if keys & have: print("이미 있는 칸 건너뜀", sid, keys & have); lines = _filter = [l for l in lines]  # 단순화: 겹치면 통째로 건너뜀
    if keys & have: continue
    i = steps_txt.index(f"\n  {sid}:\n") + 1
    m = re.compile(r"\n  (?=[A-Za-z_])|\n(?=[a-z])").search(steps_txt, i + 1)
    j = m.start() + 1
    steps_txt = steps_txt[:j] + "\n".join(lines) + "\n" + steps_txt[j:]
    added.append(sid)
docs = d / "docs.yaml"
if docs.exists():
    for line in docs.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            did = line.strip().split(":")[0]
            if f"  {did}:" not in steps_txt: steps_txt = steps_txt.rstrip("\n") + "\n  " + line.strip() + "\n"
(data / "steps.yaml").write_text(steps_txt)
def append_csv(name, keycol):
    src = d / name
    if not src.exists() or not src.read_text().strip(): return 0
    p = data / name; b = p.read_bytes()
    have = {r[0] for r in csv.reader(io.StringIO(b.decode()))}
    n = 0; out = b if b.endswith(b"\n") else b + b"\n"
    for row in csv.reader(io.StringIO(src.read_text())):
        if not row or row[0] in have: continue
        s = io.StringIO(); csv.writer(s, lineterminator="\n").writerow(row); out += s.getvalue().encode(); n += 1
    p.write_bytes(out); return n
print("steps", len(added), added)
print("sources", append_csv("sources.csv", 0), "laws", append_csv("laws.csv", 0))
