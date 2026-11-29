#!/usr/bin/env python3
"""kl_report_selftest.py — 失敗報告・状態の一元化の自己テスト（ダミーのみ。実状態・Slack・制作には触らない）。

状態ファイルは一時ファイルに差し替え、投稿は KL_REPORT_DRY=1（標準エラーに出すだけ）で行う。
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
tmp = tempfile.mkdtemp(prefix="kl_report_selftest_")
STATE = Path(tmp) / "session_state.json"
os.environ["KL_STATE_PATH"] = str(STATE)
os.environ["KL_REPORT_DRY"] = "1"
sys.path.insert(0, str(ROOT))
import kl_report  # noqa: E402

fails = []


def check(name, cond):
    print(("OK  " if cond else "NG  ") + name)
    if not cond:
        fails.append(name)


def st():
    return json.loads(STATE.read_text(encoding="utf-8"))


# 1. 直接記録
msg, ok = kl_report.record_failure("klTEST", "8 音声生成", "TTS API が5回失敗", "kl_tts_gen.py")
s = st()
check("fail: state=failed", s["state"] == "failed")
check("fail: 理由・時刻・スクリプトが記録される", s["failure"]["reason"] == "TTS API が5回失敗"
      and s["failure"]["at"] > 0 and s["failure"]["script"] == "kl_tts_gen.py")
check("fail: 報告は1行で event=step_failed", "\n" not in msg and "event=step_failed" in msg and "case=klTEST" in msg)
check("fail: 報告の理由と状態の理由が一致", f"reason={s['failure']['reason']}" in msg)
check("fail: 報告フォーマットが既存と同じ接頭辞", msg.startswith("from=claude-code / project=KL / case=klTEST / event="))

# 2. 成功(step)で解除
subprocess.run([sys.executable, str(ROOT / "kl_report.py"), "step", "--case", "klTEST", "--step", "8 音声生成",
                "--next", "STEP9", "--waiting", "bg"], capture_output=True, text=True, check=True)
s = st()
check("step: failed が解除される", s["state"] == "ok" and "failure" not in s)

# 3. run_guarded: 例外
try:
    kl_report.run_guarded("dummy.py", lambda: 1 / 0, case="klTEST2")
    check("guarded: 例外が再送出される", False)
except ZeroDivisionError:
    check("guarded: 例外が再送出される", True)
s = st()
check("guarded: 例外が failed として記録", s["state"] == "failed" and "ZeroDivisionError" in s["failure"]["reason"])


# 4. run_guarded: 非0終了 / 0終了 / 戻り値
def _exit3():
    sys.exit(3)


code = None
try:
    kl_report.run_guarded("dummy.py", _exit3, case="klTEST2")
except SystemExit as e:
    code = e.code
check("guarded: 終了コードが保たれる", code == 3)
check("guarded: 非0終了が記録される", "exit=3" in st()["failure"]["reason"])
kl_report.run_guarded("dummy.py", lambda: None, case="klTEST2")
try:
    kl_report.run_guarded("dummy.py", lambda: sys.exit(0), case="klTEST2")
except SystemExit:
    pass
check("guarded: 成功・exit(0) では状態を変えない", "exit=3" in st()["failure"]["reason"])

# 5. Stop フックが failed を理由に止めない（waiting=none・pending_next 空）
r = subprocess.run([sys.executable, str(ROOT / "kl_stop_check.py")], input="{}", capture_output=True, text=True,
                   env={**os.environ, "KL_STATE_PATH": str(STATE)})
check("stop_check: failed 状態で誤って block しない", r.stdout.strip() == "" and r.returncode == 0)

# 6. CLI fail → done で解除
subprocess.run([sys.executable, str(ROOT / "kl_report.py"), "fail", "--case", "klTEST2", "--step", "x",
                "--reason", "cli テスト", "--no-post"], capture_output=True, text=True, check=True)
check("cli fail: 状態に記録", st()["failure"]["reason"] == "cli テスト")
subprocess.run([sys.executable, str(ROOT / "kl_report.py"), "done", "--case", "klTEST2"], capture_output=True,
               text=True, check=True)
check("done: failed が解除", st()["state"] == "ok" and "failure" not in st())

# 6b. 案件なし状態で失敗しても Stop フックの判定材料を変えない
import time  # noqa: E402
STATE.write_text(json.dumps({"active_case": "", "waiting": "none", "pending_next": "", "last_step": "完了",
                             "updated_at": 1000.0}), encoding="utf-8")
kl_report.record_failure("klX", "s", "r", "dummy.py")
s = st()
check("fail: active_case を立てない", s["active_case"] == "")
check("fail: updated_at を変えない", s["updated_at"] == 1000.0)
check("fail: posted が記録される（DRY は True）", s["failure"]["posted"] is True and s["failure"]["case"] == "klX")

# 6c. 投稿できないとき posted=false で、文面が標準エラーに出る
os.environ.pop("KL_REPORT_DRY")
kl_report.SLACK_CONFIG = Path(tmp) / "none.json"   # 存在しない設定 → 投稿不可
r = subprocess.run([sys.executable, str(ROOT / "kl_report.py"), "fail", "--case", "klY", "--step", "s",
                    "--reason", "r2"], capture_output=True, text=True,
                   env={k: v for k, v in os.environ.items() if k != "HOME"} | {"HOME": tmp})
check("fail: 投稿不可なら failure.posted=false", st()["failure"]["posted"] is False)
check("fail: 投稿不可なら文面が標準エラーに出る", "event=step_failed" in r.stderr)
os.environ["KL_REPORT_DRY"] = "1"

# 6d. step の解除条件
STATE.write_text(json.dumps({"active_case": "klA", "waiting": "bg", "pending_next": "n"}), encoding="utf-8")
kl_report.record_failure("klA", "s", "r", "dummy.py")
subprocess.run([sys.executable, str(ROOT / "kl_report.py"), "step", "--case", "klA", "--step", "t", "--next", "n",
                "--state", "warn", "--waiting", "bg"], capture_output=True, text=True, check=True)
check("step: --state ok 以外では failed を残す", st()["state"] == "failed")
STATE.write_text(json.dumps({"active_case": "klB", "waiting": "bg", "pending_next": "n"}), encoding="utf-8")
kl_report.record_failure("klA", "s", "r", "dummy.py")
subprocess.run([sys.executable, str(ROOT / "kl_report.py"), "step", "--case", "klB", "--step", "t", "--next", "n",
                "--waiting", "bg"], capture_output=True, text=True, check=True)
check("step: 別案件の成功では failed を解除しない", st()["state"] == "failed")

# 6e. 原子的な書き込み（一時ファイルが残らない）
check("save: 一時ファイルが残らない", not list(Path(tmp).glob("*.tmp*")))

# 7. 案件IDの推定
check("case 推定: --episode", kl_report._guess_case(["x.py", "--episode", "kl099"]) == "kl099")
check("case 推定: --episode=", kl_report._guess_case(["x.py", "--episode=kl098"]) == "kl098")

print("\n結果:", "全て合格" if not fails else f"不合格 {len(fails)} 件: {fails}")
sys.exit(1 if fails else 0)
