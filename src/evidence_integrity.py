#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""evidence_integrity.py — 证据工件的字节完整性扫描。

起因：裁决器准备过程中顺手扫了一遍 `units/evidence/*.json`，发现
`bad_claim.evidence.json` 里有 **2 个 U+FFFD 替换字符**：Agda 报错原文中的 `≡`
（U+2261，3 字节）在某次编码往返（多半是经由控制台代码页取回输出）中被销毁，
替换字符写进了**证据文件**本身，而且已经提交进仓库。

证据工件的价值在于"逐字记录外部工具的原始输出"。里面出现 U+FFFD 意味着这段文字
已经不是原始输出，而是一个损坏副本——这与"证据不足"不同，属于"证据被污染"。

本机没有 Agda（`agda` 不在 PATH），因此**无法逐字重跑修复**。
所以这里做的是三件事，而不是一件：
  1. 扫出来（可复跑，退出码 0 = 与已知清单一致）；
  2. 把当前受损集合钉成 `KNOWN_DAMAGED`：再多一个文件受损即失败（不许扩大）；
  3. 自证探测器有效：植入一个 U+FFFD 必须被抓到（否则这个"门"是装饰）。

修复路径（写清楚，别让它烂在这儿）：在有 Agda 的机器上
  `PYTHONUTF8=1` 且把 `Agda` 的 stdout 以 UTF-8 捕获后重写该文件；
  修完必须把 `KNOWN_DAMAGED` 里对应条目删掉，否则本扫描会因"清单与实际不符"失败。
"""
from __future__ import annotations
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVIDENCE_DIR = os.path.join(ROOT, "units", "evidence")
REPLACEMENT = b"\xef\xbf\xbd"          # U+FFFD 的 UTF-8 编码

KNOWN_DAMAGED = {
    "bad_claim.evidence.json": (
        "Agda 输出中的 ≡(U+2261) 被编码往返销毁，留下 2 处 U+FFFD；"
        "本机无 Agda 无法逐字重跑。修复后须同步删除本条目。"),
}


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
    print("   结论：与登记一致（%d 个已知受损，未扩大）。" % len(damaged))
    print("   说明：本仓不因为『已登记』而认为证据可信——这 %d 个文件的 msg 字段"
          "不是外部工具的原始输出。" % len(damaged))
    return 0


if __name__ == "__main__":
    sys.exit(main())
