# -*- coding: utf-8 -*-
r"""blind.py — 「衡」盲登记状态机（docs/45 §9 阶段二；零第三方依赖）。

目的：把「我早就预测了 X」从**私下声称**变成**公开可核验的预登记测试**。
对应制度条 A（预登记裁决窗口把私有数据转成公共测试）与条 B（审计→结论必须
改变声称执照）。防的是「事后拟合」：看到结果后再改口径声称自己预测过。

可机械强制的核心不变量：
  1. COMMIT 只登记陈述指纹 statement_fp，**不含**裁决——登记时确实"不知道答案"。
  2. REVEAL 必须引用某个已存在 COMMIT 的 version_hash，并**再次给出**其陈述指纹。
     若两次指纹不一致 → 该声称在"看到结果"前后被改写 → 自动降级 POST_HOC。
  3. append-only 链：version_hash = sha256(prev_hash ‖ 规范化本条) ，编辑任一行都会
     断链（verify() 定位首处坏链）。
  4. 纯链可被"整文件重算"绕过（无密钥），故 SEAL 记录外部锚点（git HEAD / Zenodo DOI），
     其值含当时的链首 hash；重写历史会使链首偏离已密封值 → 对锚可检。

状态机（resolve() 派生，日志本身只存事实 commit/reveal/seal）：
  BLIND_COMMIT      已登记、裁决未出
  BLIND_SUPPORTED   commit 先于结果且结果证实（算真·盲预测）
  REFUTED_BLIND     commit 先于结果且结果证伪（§11：有效暴露错误，计入能力）
  BLIND_INCONCLUSIVE 结果无法判定
  POST_HOC          揭示时指纹漂移=事后拟合（不计入盲预测战绩）
  ORPHAN            reveal 指向不存在的 commit（记为账本异常）

用法::
    python src/blind.py selftest
    python src/blind.py demo <outdir>
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

GENESIS = "0" * 64


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _data_only(rec: dict) -> dict:
    # 参与 hash 的部分：剔除链式元字段与派生字段
    return {k: v for k, v in rec.items()
            if k not in ("seq", "prev_hash", "version_hash")}


class BlindLedger:
    def __init__(self, path: str):
        self.path = path
        self.records: list[dict] = []
        has_content = os.path.exists(path) and os.path.getsize(path) > 0
        if has_content:
            self._load_and_verify()
        else:
            self._genesis()

    # ---------- 落盘 ----------
    def _load_and_verify(self):
        with open(self.path, encoding="utf-8") as f:
            self.records = [json.loads(l) for l in f if l.strip()]
        ok, bad = self.verify()
        if not ok:
            raise ValueError("ledger chain broken at seq=%s (疑似篡改/截断)" % bad)

    def _genesis(self):
        self._append({"type": "genesis", "schema": "heng-blind/v0"})

    def _append(self, data: dict) -> str:
        if self.records:
            prev = self.records[-1]["version_hash"]
            seq = self.records[-1]["seq"] + 1
        else:
            prev = GENESIS
            seq = 0
        rec = dict(data)
        rec["seq"] = seq
        rec["prev_hash"] = prev
        rec["version_hash"] = _h(prev + _canon(_data_only(rec)))
        self.records.append(rec)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(_canon(rec) + "\n")
        return rec["version_hash"]

    # ---------- 状态机操作 ----------
    def commit(self, unit: str, statement_fp: str) -> str:
        """登记一个陈述指纹；此刻不含任何裁决（盲）。返回 commit 的 version_hash。"""
        return self._append({"type": "commit", "unit": unit,
                             "statement_fp": statement_fp})

    def reveal(self, commit_vh: str, statement_fp: str, verdict: str) -> str:
        """提交结果。verdict ∈ supported|refuted|inconclusive。
        揭示必须重述 statement_fp；与登记不符即视为口径漂移。"""
        if verdict not in ("supported", "refuted", "inconclusive"):
            raise ValueError("bad verdict %r" % verdict)
        if self._find("commit", commit_vh) is None:
            raise ValueError("reveal references unknown commit %s -> ORPHAN" % commit_vh)
        return self._append({"type": "reveal", "commit_ref": commit_vh,
                             "statement_fp": statement_fp, "verdict": verdict})

    def seal(self, anchor: str) -> str:
        """绑外部锚点（git HEAD / DOI / 时间戳签发服务回执），值须含当时链首。"""
        head = self.records[-1]["version_hash"]
        if anchor.strip() == "":
            raise ValueError("empty anchor")
        return self._append({"type": "seal", "anchor": anchor, "head_at_seal": head})

    # ---------- 查询 / 派生 ----------
    def _find(self, typ: str, vh: str):
        for r in self.records:
            if r["type"] == typ and r["version_hash"] == vh:
                return r
        return None

    def reveals_for(self, commit_vh: str):
        return [r for r in self.records
                if r["type"] == "reveal" and r.get("commit_ref") == commit_vh]

    def resolve(self) -> list[dict]:
        """把每个 commit 连同其首个 reveal 派生成状态；后续 reveal 记为 amendment。"""
        out = []
        for c in (r for r in self.records if r["type"] == "commit"):
            rv = self.reveals_for(c["version_hash"])
            first = rv[0] if rv else None
            if first is None:
                status = "BLIND_COMMIT"
            elif first["statement_fp"] != c["statement_fp"]:
                status = "POST_HOC"          # 口径漂移 = 事后拟合
            else:
                status = {"supported": "BLIND_SUPPORTED",
                          "refuted": "REFUTED_BLIND",
                          "inconclusive": "BLIND_INCONCLUSIVE"}[first["verdict"]]
            out.append({"commit": c["version_hash"], "unit": c["unit"],
                        "statement_fp": c["statement_fp"], "status": status,
                        "reveals": len(rv),
                        "amendments": [x["version_hash"] for x in rv[1:]]})
        # 孤儿 reveal（无对应 commit）——正常路径已在 reveal() 拦截，此处兜底
        for r in (x for x in self.records if x["type"] == "reveal"):
            if self._find("commit", r["commit_ref"]) is None:
                out.append({"commit": r["commit_ref"], "unit": "?",
                            "statement_fp": r["statement_fp"], "status": "ORPHAN",
                            "reveals": 0, "amendments": []})
        return out

    def verify(self):
        """重算整链。返回 (ok, first_bad_seq)。断链=编辑/插入/删除/重算历史。"""
        if not self.records:
            return True, None
        if self.records[0]["prev_hash"] != GENESIS:
            return False, 0
        for i, r in enumerate(self.records):
            if r["seq"] != i:
                return False, i
            expect = _h(r["prev_hash"] + _canon(_data_only(r)))
            if expect != r["version_hash"]:
                return False, i
            if i > 0 and r["prev_hash"] != self.records[i - 1]["version_hash"]:
                return False, i
        return True, None

    def verify_against_seals(self):
        """对每个 seal，检查链首在 seal 之后未被回退重写：seal.head_at_seal 必须
        仍出现在链中（append-only 下 seal 之前的 hash 不会被后续改变）。"""
        seen = {r["version_hash"] for r in self.records}
        bad = []
        for s in (r for r in self.records if r["type"] == "seal"):
            if s["head_at_seal"] not in seen:
                bad.append(s["seq"])
        return (not bad), bad

    def report(self) -> dict:
        st = [e["status"] for e in self.resolve()]
        from collections import Counter
        return dict(Counter(st))

    def head(self) -> str:
        return self.records[-1]["version_hash"]


# ---------------- 自检 ----------------
def _read_lines(path):
    return open(path, encoding="utf-8").read().splitlines(True)


def selftest() -> int:
    tmp = os.path.join(os.environ.get("TEMP", "."), "heng_blind_selftest.jsonl")
    if os.path.exists(tmp):
        os.remove(tmp)
    L = BlindLedger(tmp)
    n = 0
    # 1) 登记即盲：commit 只锁指纹，不含裁决
    c_ok = L.commit("add_zero", "fp-add0")
    r = {e["commit"]: e for e in L.resolve()}
    assert r[c_ok]["status"] == "BLIND_COMMIT"; n += 1
    # 2) 结果证实且指纹一致 → BLIND_SUPPORTED
    L.reveal(c_ok, "fp-add0", "supported")
    r = {e["commit"]: e for e in L.resolve()}
    assert r[c_ok]["status"] == "BLIND_SUPPORTED"; n += 1
    # 3) 事后拟合：揭示时换了口径 → POST_HOC
    c_drift = L.commit("cauchy_suc", "fp-v1")
    L.reveal(c_drift, "fp-v2-DIFFERENT", "supported")   # 声称被改写
    r = {e["commit"]: e for e in L.resolve()}
    assert r[c_drift]["status"] == "POST_HOC"; n += 1
    # 4) 有效证伪：盲预测被结果推翻 → REFUTED_BLIND（§11 计入暴露错误能力）
    c_bad = L.commit("bad_claim", "fp-bad")
    L.reveal(c_bad, "fp-bad", "refuted")
    r = {e["commit"]: e for e in L.resolve()}
    assert r[c_bad]["status"] == "REFUTED_BLIND"; n += 1
    # 5) 双揭示：首个裁决生效，其余记 amendment（不许用后续揭示翻案）
    L.reveal(c_bad, "fp-bad", "supported")
    r = {e["commit"]: e for e in L.resolve()}
    assert r[c_bad]["status"] == "REFUTED_BLIND" and r[c_bad]["reveals"] == 2 \
        and len(r[c_bad]["amendments"]) == 1; n += 1
    # 6) 孤儿揭示拦截
    orphan_caught = False
    try:
        L.reveal("f" * 64, "fp-x", "supported")
    except ValueError:
        orphan_caught = True
    assert orphan_caught; n += 1
    # 7) 链完整性：未篡改 verify 通过
    ok, bad = L.verify()
    assert ok and bad is None; n += 1
    # 8) 轻量篡改：改一行不重算 hash → 载入即断链
    lines = _read_lines(tmp)
    tampered = lines[3].replace("fp-v1", "fp-X1")      # 第 3 行 = commit cauchy_suc
    assert tampered != lines[3]
    with open(tmp, "w", encoding="utf-8") as f:
        f.writelines(lines[:3] + [tampered] + lines[4:])
    broke = False
    try:
        BlindLedger(tmp)
    except ValueError:
        broke = True
    assert broke; n += 1
    # 9) 重量伪造：改内容并**全链重算**（纯链无密钥必然可过）→ seal 对锚揭穿
    os.remove(tmp)
    S = BlindLedger(tmp)
    cs = S.commit("add_zero", "fp-add0")
    S.reveal(cs, "fp-add0", "supported")
    S.seal("git:c99954e-demo")
    sealed_head = S.head()
    ok_pre, _ = S.verify_against_seals()
    assert ok_pre; n += 1
    recs = [json.loads(l) for l in _read_lines(tmp)]
    recs[1]["statement_fp"] = "fp-EVIL"               # 篡改登记内容
    prev = GENESIS
    for i, rr in enumerate(recs):                     # 攻击者重算全链
        rr["seq"] = i
        rr["prev_hash"] = prev
        rr["version_hash"] = _h(prev + _canon(_data_only(rr)))
        prev = rr["version_hash"]
    with open(tmp, "w", encoding="utf-8") as f:
        f.writelines(_canon(x) + "\n" for x in recs)
    F = BlindLedger(tmp)                              # 链校验：通过（无密钥的宿命）
    ok_chain, _ = F.verify()
    assert ok_chain
    ok_seal, bad_seal = F.verify_against_seals()      # 对锚校验：揭穿
    assert (not ok_seal) and sealed_head not in {x["version_hash"] for x in F.records}
    n += 1
    os.remove(tmp)
    print("blind selftest: %d/%d PASS (盲锁 / POST_HOC 降级 / 首个裁决生效 / 孤儿拦截 / "
          "轻量断链定位 / 全链重算伪造被 seal 对锚揭穿)" % (n, 10))
    return 0


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    if sys.argv[1] == "selftest":
        return selftest()
    if sys.argv[1] == "demo" and len(sys.argv) >= 3:
        od = sys.argv[2]
        os.makedirs(od, exist_ok=True)
        p = os.path.join(od, "blind-ledger.jsonl")
        if os.path.exists(p):
            os.remove(p)
        L = BlindLedger(p)
        demo = os.path.join(ROOT_HENG, "units", "add_zero.evidence.json")
        c = L.commit("add_zero", _demo_fp(demo))
        L.reveal(c, _demo_fp(demo), "supported")
        L.seal("git:%s" % os.environ.get("HENG_HEAD", "local-selftest"))
        print(json.dumps(L.report(), ensure_ascii=False))
        return 0
    print(__doc__)
    return 2


def _demo_fp(ev_path):
    try:
        ev = json.load(open(ev_path, encoding="utf-8"))
        return ev.get("statement_fp", "n/a")
    except Exception:
        return "n/a"


ROOT_HENG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    sys.exit(main())
