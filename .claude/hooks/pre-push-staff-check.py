#!/usr/bin/env python3
"""PreToolUse hook：Claude 執行 git push 之前，先跑員工敏感資料閘門（院長 2026-11-14 裁示：
員工個資、薪資、出勤、人事事件只放私人 repo lhclinic-work，本 repo 任何分支都不放）。

CI `staff-data-gate` 在 push 之後才跑，只能事後發現；本 hook 在推上公開 GitHub 之前，用
internal/tools/check_staff_data.py --range 掃這次要推的 commit（merge-base(HEAD, origin/main)..HEAD），
發現就以 exit 2 擋下 push，訊息回給 Claude。

判斷在哪個 repo 推：`git -C <dir> push` 或 push 前最後一個 `cd <dir>`，否則用 hook 給的 cwd。
該處不是本 repo 的 checkout（沒有 check_staff_data.py）就放行。檢查本身出錯時放行並提示，
由 CI 把關，不讓工具故障卡住工作。

只在本 repo 是 session 主目錄時載入；多 repo 雲端 session 不會跑，push 前要自己跑同一支腳本
（見 CLAUDE.md〈這個 repo 的陷阱〉）。2026-12-18 新增。
"""
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKER = Path("internal") / "tools" / "check_staff_data.py"
PUSH = re.compile(r"\bgit((?:\s+(?:-C|-c)\s+(?:\"[^\"]*\"|'[^']*'|\S+)|\s+--[\w-]+(?:=\S+)?)*)\s+push\b")
SEP = re.compile(r"&&|\|\||[;|()\n]|\bdo\b|\bthen\b")


def unquote(arg: str) -> str:
    try:
        parts = shlex.split(arg)
    except ValueError:
        return arg
    return parts[0] if parts else arg


def resolve(base: Path, arg: str):
    arg = unquote(arg)
    if not arg or "$" in arg or "`" in arg:
        return None  # 變數展開猜不到
    p = Path(arg).expanduser()
    return p if p.is_absolute() else base / p


def push_dir(cmd: str, cwd: Path):
    m = PUSH.search(cmd)
    if not m:
        return None
    here = cwd
    for seg in SEP.split(cmd[: m.start()]):
        seg = seg.strip()
        if seg.startswith("cd ") or seg == "cd":
            nxt = resolve(here, seg[3:].strip()) if seg != "cd" else Path.home()
            here = nxt if nxt else ROOT
    opts = re.findall(r"-C\s+(\"[^\"]*\"|'[^']*'|\S+)", m.group(1))
    for opt in opts:
        nxt = resolve(here, opt)
        here = nxt if nxt else ROOT
    return here


def git(where: Path, *args):
    return subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True)


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    if payload.get("tool_name") != "Bash":
        return 0
    cmd = (payload.get("tool_input") or {}).get("command") or ""
    if "push" not in cmd or "git" not in cmd:
        return 0
    cwd = Path(payload.get("cwd") or ROOT)
    where = push_dir(cmd, cwd)
    if where is None or re.search(r"\bpush\b[^;&|\n]*\s(--delete|-d)\b", cmd):
        return 0
    top = git(where, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        return 0
    repo = Path(top.stdout.strip())
    if not (repo / CHECKER).exists():
        return 0  # 不是本 repo 的 checkout
    base = None
    for ref in ("origin/main", "@{upstream}"):
        mb = git(repo, "merge-base", "HEAD", ref)
        if mb.returncode == 0 and mb.stdout.strip():
            base = mb.stdout.strip()
            break
    if base is None:
        print("⚠️ 推送前員工資料檢查：找不到 origin/main 的共同祖先，本次未檢查（CI staff-data-gate 仍會跑）。"
              f"可先 git fetch origin main，或手動跑 python3 {CHECKER} --range origin/main HEAD", file=sys.stderr)
        return 1
    res = subprocess.run([sys.executable, str(CHECKER), "--range", base, "HEAD"],
                         cwd=repo, capture_output=True, text=True, timeout=25)
    if res.returncode == 0:
        return 0
    if res.returncode == 1:
        print("✗ 已擋下 git push：這次要推的 commit 疑似含員工敏感資料。本 repo 在 GitHub 是公開的，"
              "這類資料只放私人 repo lhclinic-work（院長 2026-11-14 裁示）。\n"
              + res.stdout.strip() +
              "\n處理方式：把資料移出本 repo，改寫這幾個還沒推的 commit 後再推。", file=sys.stderr)
        return 2
    print("⚠️ 推送前員工資料檢查執行失敗，本次放行（CI staff-data-gate 仍會跑）：\n"
          + (res.stderr or res.stdout).strip()[-600:], file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
