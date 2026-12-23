#!/usr/bin/env python3
"""掲示板（team/bulletin/）への転記・記録・転記漏れの確認（KL 専用。2026-12-23、案件 2026-12-23-009）。

team_log.py は3リポジトリ共通のため、KL の掲示板の処理はここに分けた。規則は team/bulletin/README.md。

  python3 kl_bulletin.py add --episode kl072 --agent kl-writer --notice "原文" [--idea "原文"] [--measure "原文"]
      今月のファイルの「書き込み」に1ブロック追記する（同じ回・同じ担当の2回目は止まる）
  python3 kl_bulletin.py record --episode kl072 [--upload]
      転記漏れが無いことを確かめて、team_log.py add（step=bulletin。--upload は bulletin-upload）で記録する
  python3 kl_bulletin.py check [--month 2027-01]
      開始日以降に始めた回の転記漏れを出す（漏れがあれば終了コード1）。--month はその月の書き込み数・気づきなしの数も出す
"""
import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import team_log

ROOT = Path(__file__).resolve().parent
BULLETIN = ROOT / "team" / "bulletin"
START = "2026-12-29"  # この日以降に最初の作業記録がある回から対象
MAKERS = ("kl-planner", "kl-writer", "kl-script-reviewer", "kl-first-viewer", "kl-art-director", "kl-coordinator")
UPLOADER = "kl-community"
SECTIONS = ("書き込み", "読み合わせ", "取りまとめ")
HEAD = re.compile(r"^### (\S+) (\S+) (\d{4}-\d{2}-\d{2})\s*$", re.M)


def display(agent: str) -> str:
    return team_log.load_roster()[agent]["display_name"]


def template(month: str) -> str:
    return f"# 掲示板 {month}\n\n規則と書式は `team/bulletin/README.md`。\n\n" + "\n\n".join(f"## {s}" for s in SECTIONS) + "\n"


def written() -> set:
    return {(e, n) for p in BULLETIN.glob("20??-??.md") for e, n, _ in HEAD.findall(p.read_text(encoding="utf-8"))}


def work() -> list:
    return [r for r in team_log.read_jsonl(team_log.WORK_LOG) if r.get("kind") == "work" and r.get("episode")]


def missing(ep: str, upload: bool) -> list:
    """その回で働いたのに書き込みが無い担当。制作側は進行担当を必ず含む。"""
    worked = {r["agent"] for r in work() if r["episode"] == ep}
    need = [UPLOADER] if upload and UPLOADER in worked else [] if upload else \
        [a for a in MAKERS if a in worked or a == "kl-coordinator"]
    done = written()
    return [a for a in need if (ep, display(a)) not in done]


def cmd_add(a) -> None:
    today = datetime.now(team_log.JST).strftime("%Y-%m-%d")
    name = display(a.agent)
    if (a.episode, name) in written():
        sys.exit(f"{a.episode} {name} の書き込みは既にあります（追記のみ。重複させない）")
    path = BULLETIN / f"{today[:7]}.md"
    text = path.read_text(encoding="utf-8") if path.exists() else template(today[:7])
    block = (f"### {a.episode} {name} {today}\n- 気づき: {a.notice.strip() or '気づきなし'}\n"
             f"- 改善策: {a.idea.strip() or '（なし）'}\n- 数える材料: {a.measure.strip() or '（未記入）'}\n")
    mark = f"\n## {SECTIONS[1]}"
    if mark not in text:
        sys.exit(f"{path} に「## {SECTIONS[1]}」の節がありません")
    before, after = text.split(mark, 1)
    path.write_text(before.rstrip("\n") + "\n\n" + block + mark + after, encoding="utf-8")
    print(f"転記: {path.relative_to(ROOT)} ← {a.episode} {name}")


def cmd_record(a) -> None:
    lack = missing(a.episode, a.upload)
    if lack:
        sys.exit("転記漏れ: " + "、".join(display(x) for x in lack) + "（気づきが無い担当も「気づきなし」で転記する）")
    names = [n for e, n in sorted(written()) if e == a.episode and (n == display(UPLOADER)) == a.upload]
    if not names:
        sys.exit(f"{a.episode} の書き込みがありません")
    subprocess.run([sys.executable, str(ROOT / "team_log.py"), "add", "--agent", "kl-coordinator", "--episode", a.episode,
                    "--step", "bulletin-upload" if a.upload else "bulletin", "--result", "ok",
                    "--note", "転記:" + "・".join(names)], check=True)


def cmd_check(a) -> None:
    first = {}
    for r in work():
        first.setdefault(r["episode"], str(r["ts"])[:10])
    queue = json.loads((ROOT / "topics_queue.json").read_text(encoding="utf-8"))["queue"]
    made = {e["episode_id"] for e in queue if e.get("status") in ("produced", "published")}
    bad = 0
    for ep in sorted(e for e, d in first.items() if d >= START and e in made):
        for upload in (False, True):
            lack = missing(ep, upload)
            if lack:
                bad += 1
                print(f"⚠ {ep}: 転記漏れ {'、'.join(display(x) for x in lack)}")
    if a.month:
        path = BULLETIN / f"{a.month}.md"
        body = path.read_text(encoding="utf-8").split(f"\n## {SECTIONS[1]}")[0] if path.exists() else ""
        print(f"{a.month}: 書き込み {len(HEAD.findall(body))} 件（うち気づきなし {body.count('- 気づき: 気づきなし')} 件）")
    print("転記漏れなし" if not bad else "担当メモの原文を kl_bulletin.py add で転記する")
    sys.exit(1 if bad else 0)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    q = s.add_parser("add")
    q.add_argument("--episode", required=True)
    q.add_argument("--agent", required=True, choices=MAKERS + (UPLOADER,))
    q.add_argument("--notice", required=True)
    q.add_argument("--idea", default="")
    q.add_argument("--measure", default="")
    q.set_defaults(func=cmd_add)
    q = s.add_parser("record")
    q.add_argument("--episode", required=True)
    q.add_argument("--upload", action="store_true")
    q.set_defaults(func=cmd_record)
    q = s.add_parser("check")
    q.add_argument("--month")
    q.set_defaults(func=cmd_check)
    a = p.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
