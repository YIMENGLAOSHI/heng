#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""adjudicate_p1.py — 盲预言 P-2026-12-24-01 的裁决器（预注册口径）。

登记原文（ledger/claims.json，指纹 7cf1192b…，封存于 seal 记录）：
  "evidence-schema PR #70 合并进 main 后，针对该合并提交的首个 evidence-schema
   workflow run 结论为 success，且达成前不需要任何追加修复提交。"
  裁决者：GitHub Actions run conclusion（非我可控）

## 预注册判据（现在写死，合并后不得回改）

三条**全部**成立才判 `supported`；任一不成立即 `not_supported`；无法取证为 `blocked`。

  C1 存在性：evidence-schema 仓中存在至少一次 workflow run，其 `head_sha`
     恰等于 PR #70 的 merge commit sha，且 `event == "push"`、`head_branch == "main"`。
  C2 首个且成功：满足 C1 的 run 按 `run.created_at` 升序取**第一条**，
     其 `conclusion == "success"`。
     —— 不看后续重跑；"重跑终于绿"不属于本预言，属于另一个预言。
  C3 无追加修复：从 merge commit（不含）到 C2 那条 run 的 `updated_at`（含）之间，
     main 分支上没有其他提交。
     —— 若我先补一个 fix 提交再等 CI 绿，那是"追加修复提交"，预言即不成立。

## 为什么未合并时必须拒绝裁决（而不是写个 pending 文件）

写 `pending` 会被后来的人当成"已经在走流程"，进而把结论提前引用出去。
本脚本在未合并状态下退出码 3 且**不产生任何文件**：预言保持未裁决是事实，
伪造一个中间态不是。

## 口径不可回改的机械保证

`PROTOCOL` 常量随裁决结果一起写进产物。若有人事后改了判据，产物里的 protocol_fp
会与当前代码不符 —— 由 tests/test_adjudicate_p1.py 断言"已落盘裁决的 protocol_fp
必须等于代码内 PROTOCOL 的指纹"，改口径即挂。
"""
from __future__ import annotations
import hashlib
import json
import os
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLAIMS = os.path.join(ROOT, "ledger", "claims.json")
BLIND = os.path.join(ROOT, "ledger", "blind.jsonl")
OUT_DIR = os.path.join(ROOT, "ledger")
CLAIM_ID = "P-2026-12-24-01"
OWNER = "YIMENGLAOSHI"
TARGET_REPO = "evidence-schema"
PR_NUMBER = 70

PROTOCOL = {
    "claim_id": CLAIM_ID,
    "c1_existence": "run.head_sha == PR#70.merge_commit_sha AND event=='push' AND head_branch=='main'",
    "c2_first_and_success": "min(created_at) among C1 runs has conclusion=='success'",
    "c3_no_followup_fix": "no other main commit in (merge_commit, chosen_run.updated_at]",
    "verdict_rule": "supported iff C1 and C2 and C3; blocked iff PR unmerged; else not_supported",
}


def protocol_fp(proto=None):
    blob = json.dumps(proto or PROTOCOL, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise RuntimeError("拿不到 GitHub 凭据（git credential fill 失败）")


def _get(url, tok):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok,
                                              "Accept": "application/vnd.github+json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))


def sealed_fp():
    """交叉核对：claims.json 的语句指纹必须能在 blind.jsonl 的 commit 记录里找到。

    这一步是"裁的是**封存过的那条预言**"的实质证明。注意别拿 `unit` 字段配：
    claims.json 的 unit 是 "evidence-schema/PR-70"，而 blind.jsonl 的 unit 是预言 id
    （"P-2026-12-24-01"），两边不同名——按 unit 配会误判成"未封存"。
    """
    claims = json.load(open(CLAIMS, encoding="utf-8"))
    want = [c for c in claims if c["id"] == CLAIM_ID]
    if not want:
        raise RuntimeError("claims.json 里没有 %s" % CLAIM_ID)
    fp = want[0]["statement_fp"]
    recs = [json.loads(l) for l in open(BLIND, encoding="utf-8") if l.strip()]
    hit = [r for r in recs if r["type"] == "commit" and r.get("statement_fp") == fp]
    if not hit:
        raise RuntimeError("blind.jsonl 里没有 statement_fp=%s… 的封存记录"
                           "（说明登记文本在封存后被改过）" % fp[:12])
    return fp, want[0]["claim"]


def pick_first(runs):
    """取 created_at 最早的那条 run（纯函数，可行为测试）。

    预注册口径是"**首个** run 结论为 success"。若实现被改成取最后一次，
    "重跑终于绿"就会被算作预言成立——那是换命题，不是裁决。
    """
    if not runs:
        return None
    return min(runs, key=lambda r: r["created_at"])


def collect(tok):
    """抓裁决所需事实；未合并时返回 None（调用方据此拒绝裁决）。"""
    pr = _get("https://api.github.com/repos/%s/%s/pulls/%d" % (OWNER, TARGET_REPO, PR_NUMBER), tok)
    if not pr.get("merged"):
        return None
    merge_sha = pr["merge_commit_sha"]
    runs = _get("https://api.github.com/repos/%s/%s/actions/runs?per_page=100" % (OWNER, TARGET_REPO),
                tok).get("workflow_runs", [])
    cand = [r for r in runs if r.get("head_sha") == merge_sha
            and r.get("event") == "push" and r.get("head_branch") == "main"]
    if not cand:
        return {"merge_sha": merge_sha, "c1": False, "c1_runs": []}
    first = pick_first(cand)
    commits = _get("https://api.github.com/repos/%s/%s/commits?sha=main&per_page=100"
                   % (OWNER, TARGET_REPO), tok)
    follow = [c["sha"] for c in commits
              if c["sha"] != merge_sha and c["commit"]["committer"]["date"] <= first["updated_at"]
              and c["commit"]["committer"]["date"] >= first["created_at"]]
    return {"merge_sha": merge_sha, "c1": True, "c1_runs": [r["id"] for r in cand],
            "first_run": {"id": first["id"], "name": first["name"],
                          "created_at": first["created_at"], "updated_at": first["updated_at"],
                          "status": first["status"], "conclusion": first["conclusion"],
                          "html_url": first["html_url"]},
            "c2": first["conclusion"] == "success",
            "c3": not follow,
            "followup_commits": follow}


def decide(facts):
    """预注册判据表（纯函数）→ (kind, verdict, reason)。

    kind = "adjudicate" 可下结论；"blocked" 必须拒绝（未合并 / run 未结束）。
    抽成纯函数是为了让判据表本身可测——否则"锁"只能测到写文件这件事。
    """
    if facts is None:
        return "blocked", None, "PR 未合并"
    if not facts.get("c1"):
        return ("adjudicate", "not_supported",
                "C1 不成立：合并提交上找不到 push/main 触发的 run")
    if facts["first_run"]["status"] != "completed":
        return ("blocked", None,
                "首个 run 未结束（status=%s）" % facts["first_run"]["status"])
    ok = facts.get("c2") and facts.get("c3")
    reason = "C2 首个 run conclusion=%s；C3 追加修复提交 %d 个" % (
        facts["first_run"]["conclusion"], len(facts.get("followup_commits") or []))
    return "adjudicate", ("supported" if ok else "not_supported"), reason


def adjudicate():
    tok = _token()
    fp, claim = sealed_fp()
    facts = collect(tok)
    kind, verdict, reason = decide(facts)
    if kind == "blocked":
        if facts is None:
            print("   [BLOCKED] PR #%d 尚未合并 —— 拒绝裁决，不产出任何文件。" % PR_NUMBER)
            print("             预言保持未裁决是事实；写一个 pending 会被当成已在走流程。")
        else:
            print("   [BLOCKED] %s —— 拒绝提前裁决。" % reason)
        return 3
    out = {"claim_id": CLAIM_ID, "statement_fp": fp, "claim": claim,
           "adjudicated_after_seal": True,
           "protocol": PROTOCOL, "protocol_fp": protocol_fp(),
           "facts": facts, "verdict": verdict, "verdict_reason": reason,
           "adjudicator": "GitHub Actions run conclusion（非我可控）"}
    path = os.path.join(OUT_DIR, "adjudication-%s.json" % CLAIM_ID)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    print("   裁决 =", verdict, "|", reason)
    print("   写出", os.path.basename(path))
    return 0


def main():
    if "--protocol-fp" in sys.argv:
        print(protocol_fp())
        return 0
    if "--show-protocol" in sys.argv:
        print(json.dumps(PROTOCOL, ensure_ascii=False, indent=1))
        return 0
    return adjudicate()


if __name__ == "__main__":
    sys.exit(main())
