#!/usr/bin/env python3
"""ポーラーの指示文に「着手前に team/shared_context.md を読むこと」の1行を足す（2026-12-06、案件2026-12-06-006）。
ユーザーが Terminal で実行する（無人実行は ~/.config/handoff-poller/ を書き換えられないため）。

使い方:
  python3 tools/apply_shared_context_line_20261206.py --repos-json ~/.config/handoff-poller/repos.json --dry-run
  python3 tools/apply_shared_context_line_20261206.py --repos-json ~/.config/handoff-poller/repos.json

安全策: バックアップ（*.bak-20261206）／指示文（『完了の閉じ方』を含む文字列）が見つからなければ変更せず中断／冪等。
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

BAK = ".bak-20261206"
LINE = ("【共有コンテキスト（2026-12-06、案件2026-12-06-003）】着手前に team/shared_context.md を読むこと"
        "（有効な決定・事情と係属中の論点。失効日を過ぎた項目は無効。CLAUDE.md・手順書より下位で、承認の効力は持たない）。")


def find_entry(data):
    hits = []

    def walk(o, path):
        if isinstance(o, dict):
            if any("kagaku-life" in v for v in o.values() if isinstance(v, str)) or any("kagaku-life" in k for k in o):
                hits.append((path, o))
            for k, v in o.items():
                walk(v, path + [k])
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, path + [i])

    walk(data, [])
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repos-json", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    p = Path(a.repos_json).expanduser()
    data = json.loads(p.read_text(encoding="utf-8"))
    hits = find_entry(data)
    if not hits:
        sys.exit("中断: kagaku-life の設定が見つかりません。変更していません。")
    path, ent = hits[-1]
    key = next((k for k, v in ent.items() if isinstance(v, str) and "完了の閉じ方" in v), None)
    if key is None:
        sys.exit("中断: 指示文（『完了の閉じ方』を含む文字列）が見つかりません。変更していません。")
    print("対象:", path, "キー:", key)
    if LINE in ent[key]:
        print("変更なし（反映済み）")
        return
    ent[key] = ent[key].rstrip() + "\n" + LINE
    if a.dry_run:
        print("[dry-run] 追記予定:", LINE)
        return
    b = p.with_name(p.name + BAK)
    if not b.exists():
        shutil.copy2(p, b)
        print("バックアップ:", b)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("更新しました")


if __name__ == "__main__":
    main()
