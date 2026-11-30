#!/usr/bin/env python
"""缺陷注入演练：在临时副本里故意引入小错误，确认测试会失败；原代码不动。

用法（在仓库根目录执行）：

    python tools/defect_drill.py            # 跑全部注入点
    python tools/defect_drill.py -k 竖线     # 只跑名字含「竖线」的注入点
    python tools/defect_drill.py --keep     # 保留临时目录，便于查看注入后的代码

原理：把 `plugins/openconvert-md/` 复制到临时目录，**只改副本**，再用 PYTHONPATH
让测试优先加载副本里的 `openconvert_md`。因此仓库里的源码一个字节都不会变，
脚本结束时会用 SHA-256 复核这一点。

前置条件：已执行 `pip install -e .`（插件测试需要 `openconvert.exporter_api`）。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(REPO, "plugins", "openconvert-md")
EXPORTER_REL = os.path.join("src", "openconvert_md", "exporter.py")

# 每个注入点：把 old 换成 new，预期某个用例变红
INJECTIONS = [
    {
        "name": "竖线不转义",
        "why": "去掉 | → \\| 这一步，竖线会被当成列分隔符",
        "old": '.replace("|", "\\\\|")',
        "new": "",
        "expect": "test_竖线被转义",
    },
    {
        "name": "反斜杠不转义",
        "why": "去掉 \\ → \\\\ 这一步，x\\|y 会渲染成转义符 + 列分隔符",
        "old": '.replace("\\\\", "\\\\\\\\")',
        "new": "",
        "expect": "test_反斜杠加竖线不破表",
    },
    {
        "name": "换行不转 <br>",
        "why": "把 <br> 换成空格，单元格内的换行会把表格拆断",
        "old": '.replace("\\n", "<br>")',
        "new": '.replace("\\n", " ")',
        "expect": "test_换行转成_html_换行",
    },
]


def sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def run_pytest(cwd: str, src_path: str) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([src_path, env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q", "--tb=no", "-p", "no:cacheprovider"],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def copy_plugin(dst: str) -> str:
    shutil.copytree(PLUGIN, dst)
    return os.path.join(dst, EXPORTER_REL)


def main() -> int:
    parser = argparse.ArgumentParser(description="缺陷注入演练")
    parser.add_argument("-k", "--filter", default="", help="只跑名字包含该字符串的注入点")
    parser.add_argument("--keep", action="store_true", help="保留临时目录")
    args = parser.parse_args()

    if not os.path.isdir(PLUGIN):
        print(f"找不到插件目录：{PLUGIN}")
        return 2

    exporter = os.path.join(PLUGIN, EXPORTER_REL)
    before_hash = sha256(exporter)
    original = open(exporter, encoding="utf-8").read()

    try:
        import openconvert.exporter_api  # noqa: F401
    except ImportError:
        print("缺少契约包：请先在仓库根目录执行 `pip install -e .`")
        return 2

    tmp_root = tempfile.mkdtemp(prefix="oc-drill-")
    rows: list[tuple[str, str, str, bool]] = []
    exit_code = 0

    try:
        # 基线：未注入的副本应当全绿
        base_dir = os.path.join(tmp_root, "baseline")
        copy_plugin(base_dir)
        rc, out = run_pytest(base_dir, os.path.join(base_dir, "src"))
        ok = rc == 0
        rows.append(("基线（未注入）", "全部用例通过", "passed" if ok else "failed", ok))
        if not ok:
            print(out[-1500:])
            exit_code = 1

        for inj in INJECTIONS:
            if args.filter and args.filter not in inj["name"]:
                continue
            if inj["old"] not in original:
                rows.append((inj["name"], inj["expect"], "源码中找不到待替换片段", False))
                exit_code = 1
                continue

            work = os.path.join(tmp_root, "mut-" + str(len(rows)))
            target = copy_plugin(work)
            text = open(target, encoding="utf-8").read()
            open(target, "w", encoding="utf-8").write(text.replace(inj["old"], inj["new"], 1))

            rc, out = run_pytest(work, os.path.join(work, "src"))
            hit = inj["expect"] in out
            ok = rc != 0 and hit
            state = "failed" if rc != 0 else "passed"
            rows.append((inj["name"], inj["expect"], state + ("" if hit else "（未命中该用例）"), ok))
            if not ok:
                exit_code = 1
                print(out[-1500:])

        # 收尾：原代码必须仍然全绿
        rc, out = run_pytest(PLUGIN, os.path.join(PLUGIN, "src"))
        rows.append(("原代码（未改动）", "全部用例通过", "passed" if rc == 0 else "failed", rc == 0))
        if rc != 0:
            exit_code = 1
            print(out[-1500:])
    finally:
        after_hash = sha256(exporter)
        untouched = before_hash == after_hash
        if args.keep:
            print(f"\n临时目录已保留：{tmp_root}")
        else:
            shutil.rmtree(tmp_root, ignore_errors=True)

    width = max(len(r[0]) for r in rows) + 2
    print()
    print(f"{'注入点':<{width}}{'期望失败用例':<26}{'实际结果':<24}判定")
    print("-" * (width + 26 + 24 + 6))
    for name, expect, state, ok in rows:
        print(f"{name:<{width}}{expect:<26}{state:<24}{'OK' if ok else 'FAIL'}")
    print("-" * (width + 26 + 24 + 6))
    print(f"源码未被改动：{'是' if untouched else '否'}（SHA-256 {before_hash[:12]}）")
    if exit_code == 0:
        print("\n结论：每个注入点都让对应用例失败，原代码全部通过——测试确实能发现缺陷。")
    else:
        print("\n结论：演练未通过，检查上面的输出。")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
