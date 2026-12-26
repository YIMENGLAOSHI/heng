#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""evidence_integrity.py — 证据工件的字节完整性扫描。

起因：准备 P-01 裁决器时顺手扫了一遍 `units/evidence/*.json`，发现
`bad_claim.evidence.json` 含 **2 个 U+FFFD 替换字符**：Agda 报错原文里的 `≡`(U+2261)
在生成时被销毁，替换字符写进了**证据文件**并已提交。

两个根因（都已修在 `src/heng.py`，不是只修产物）：
  1. `compile_agda` 用 `text=True, encoding="utf-8", errors="replace"`。
     Agda 是 Haskell 程序，Windows 上按**活动代码页**写 stdout，`≡` 变成两个非 UTF-8
     字节 → 各替换为一个 U+FFFD（数目正好对得上）。
  2. `compile_lean` 用 `(p.stderr or p.stdout or "")`。
     Lean 把**编译错误写在 stdout**，而 elan 的 `warning: failed to query latest release`
     在 stderr → `or` 短路后证据里只剩那行警告，**真正的判定依据整段丢失**。
     这个比编码污染更危险：msg 看着有内容，实际不含任何结论。

**更正我自己的一个错误结论**：本文件初版写着"本机没有 Agda（不在 PATH），
无法逐字重跑修复"。**错了**——`src/heng.py` 的 `AGDA_CANDS` 里就明确列着
`D:\tools\agda\agda.exe`，只是不在 PATH 上。我当时只查了 PATH 就下了"修不了"的结论。
教训：断言"做不到"之前，先查仓库里已有的能力声明。

修复后（`python src/heng.py run units/*.json` 全量重生成）：
  5 个证据文件的 status/指纹/结论**均未变化**，只新增 `output_encoding` 审计字段，
  U+FFFD 归零。因此 `KNOWN_DAMAGED` 清空。

保留本扫描的意义在于**防回归**：
  · 若生成器再次引入替换字符，扫描会报"新增受损"而失败；
  · 若有人手工往证据里塞损坏文本，同样被抓；
  · 探测器自身有"植入必抓"的自证测试，否则它只是个装饰。
"""
from __future__ import annotations
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVIDENCE_DIR = os.path.join(ROOT, "units", "evidence")
REPLACEMENT = b"\xef\xbf\xbd"          # U+FFFD 的 UTF-8 编码

# 已知受损清单。修复后必须清空——留着过期登记同样是在误导读者。
KNOWN_DAMAGED = {}


def scan(evidence_dir=None):
    """返回 {文件名: U+FFFD 个数}，只含受损文件。"""
    d = evidence_dir or EVIDENCE_DIR
    out = {}
    for name in sorted(os.listdir(d)):
        if not name.endswith(".json"):
            continue
        with open(os.path.join(d, name), "rb") as fh:
            raw = fh.read()
        n = raw.count(REPLACEMENT)
        if n:
            out[name] = n
    return out


def main():
    damaged = scan()
    try:
        label = os.path.relpath(EVIDENCE_DIR, ROOT)
    except ValueError:      # 跨盘符（临时目录在 C: 而仓库在 D:）时 relpath 会抛
        label = EVIDENCE_DIR
    print("   扫描目录 =", label)
    for name in sorted(set(list(damaged) + list(KNOWN_DAMAGED))):
        got = damaged.get(name)
        known = name in KNOWN_DAMAGED
        if got and known:
            print("   [已知受损] %-32s U+FFFD=%d" % (name, got))
        elif got and not known:
            print("   [X 新增受损] %-30s U+FFFD=%d —— 不在清单内，必须修或说明" % (name, got))
        elif known and not got:
            print("   [X 已修复?] %-31s 清单里仍登记为受损，请删除条目" % name)
    if set(damaged) != set(KNOWN_DAMAGED):
        print("   结论：受损集合与登记清单不一致。")
        return 1
    if not damaged:
        print("   结论：未发现 U+FFFD，证据文本可视为工具原始输出。")
        print("       （清单已清空；若将来确有需要登记的已知受损，必须附修复路径。）")
        return 0
    print("   结论：与登记一致（%d 个已知受损，未扩大）。" % len(damaged))
    print("   说明：本仓不因为『已登记』而认为证据可信——这 %d 个文件的 msg 字段"
          "不是外部工具的原始输出。" % len(damaged))
    return 0


if __name__ == "__main__":
    sys.exit(main())
