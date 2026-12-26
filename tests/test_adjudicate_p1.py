# -*- coding: utf-8 -*-
"""test_adjudicate_p1.py — P-01 裁决器的口径锁。

裁决尚未发生（PR #70 未合并），所以这里锁的是**判据本身**：
封存指纹对得上、判据表四种情形各给各的结论、未合并/未跑完时拒绝产出、
产物内嵌 protocol_fp 以便日后发现改口径。
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import adjudicate_p1 as A      # noqa: E402

ART = os.path.join(ROOT, "ledger", "adjudication-P-2026-12-24-01.json")


def facts(conclusion="success", status="completed", followups=(), c1=True):
    return {"merge_sha": "m", "c1": c1, "c1_runs": [1] if c1 else [],
            "first_run": {"id": 1, "name": "ci", "created_at": "2026-12-26T00:00:00Z",
                          "updated_at": "2026-12-26T00:05:00Z", "status": status,
                          "conclusion": conclusion, "html_url": "u"},
            "c2": conclusion == "success", "c3": not followups,
            "followup_commits": list(followups)}


class TestSeal(unittest.TestCase):
    def test_statement_fingerprint_resolves(self):
        fp, claim = A.sealed_fp()
        self.assertTrue(fp.startswith("7cf1192b"), fp)
        self.assertIn("PR #70", claim)

    def test_tampered_claim_breaks_seal(self):
        """登记文本被改过就查不到封存记录——不能静默按新文本裁决。"""
        real = A.CLAIMS
        tmp = real + ".tamper"
        with open(real, encoding="utf-8") as fh:
            claims = json.load(fh)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump([dict(c, statement_fp="0" * 64) for c in claims], fh)
        try:
            A.CLAIMS = tmp
            with self.assertRaises(RuntimeError):
                A.sealed_fp()
        finally:
            A.CLAIMS = real
            os.remove(tmp)


class TestProtocol(unittest.TestCase):
    def test_fp_deterministic_and_three_criteria_declared(self):
        self.assertEqual(A.protocol_fp(), A.protocol_fp())
        self.assertEqual(64, len(A.protocol_fp()))
        for k in ("c1_existence", "c2_first_and_success", "c3_no_followup_fix", "verdict_rule"):
            self.assertIn(k, A.PROTOCOL)

    def test_first_run_not_latest(self):
        """'首个 run' 是本预言核心口径；改成'最后一次重跑'就是换命题。"""
        self.assertIn("min(created_at)", A.PROTOCOL["c2_first_and_success"])
        self.assertNotIn("max(created_at)", A.PROTOCOL["c2_first_and_success"])

    def test_declared_protocol_matches_implementation(self):
        """声明的 verdict_rule 必须覆盖实现里真会返回的结论。

        这条是补过的：实现曾返回 ambiguous 而 PROTOCOL 没写，
        等于判据表说一套、代码做一套 —— 正是本仓最反对的"文实不符"。
        """
        src = io.open(os.path.join(ROOT, "src", "adjudicate_p1.py"), encoding="utf-8").read()
        outcomes = {"supported", "not_supported", "blocked", "ambiguous"}
        rule = A.PROTOCOL["verdict_rule"]
        for o in outcomes:
            declared = o in rule
            implemented = ('"%s"' % o) in src or ("'%s'" % o) in src
            self.assertEqual(declared, implemented,
                             "%s 在实现与声明之间不一致（declared=%s implemented=%s）"
                             % (o, declared, implemented))

    def test_protocol_revisions_are_recorded(self):
        self.assertTrue(A.PROTOCOL_REVISIONS)
        self.assertIn("could_it_have_changed_the_outcome",
                      json.dumps(A.PROTOCOL_REVISIONS, ensure_ascii=False))

    def test_protocol_change_changes_fp(self):
        other = dict(A.PROTOCOL, c2_first_and_success="max(created_at)")
        self.assertNotEqual(A.protocol_fp(), A.protocol_fp(other))

    def test_pick_first_is_earliest_not_latest(self):
        """行为级锁：只查协议字符串是查不出实现被改成"取最后一次"的（实测漏抓过一次）。"""
        runs = [{"id": 1, "created_at": "2026-12-26T03:00:00Z", "conclusion": "failure"},
                {"id": 2, "created_at": "2026-12-26T01:00:00Z", "conclusion": "success"},
                {"id": 3, "created_at": "2026-12-26T02:00:00Z", "conclusion": "cancelled"}]
        self.assertEqual(2, A.pick_first(runs)["id"])

    def test_pick_first_order_independent(self):
        a = [{"id": 9, "created_at": "2026-12-26T09:00:00Z"},
             {"id": 1, "created_at": "2026-12-26T01:00:00Z"}]
        b = list(reversed(a))
        self.assertEqual(A.pick_first(a)["id"], A.pick_first(b)["id"])

    def test_pick_first_empty(self):
        self.assertIsNone(A.pick_first([]))

    def test_early_failure_is_not_rescued_by_later_success(self):
        """首跑 failure、重跑 success → 按口径必须算首跑那条（预言不支持）。"""
        runs = [{"id": 10, "created_at": "2026-12-26T01:00:00Z", "conclusion": "failure"},
                {"id": 11, "created_at": "2026-12-26T05:00:00Z", "conclusion": "success"}]
        self.assertEqual("failure", A.pick_first(runs)["conclusion"])


class TestDecideTable(unittest.TestCase):
    def test_all_three_hold_supported(self):
        kind, v, _r = A.decide(facts())
        self.assertEqual(("adjudicate", "supported"), (kind, v))

    def test_c2_fail_not_supported(self):
        """CI 首跑失败 → 不支持，即使后来重跑绿了也不改（那是另一个预言）。"""
        kind, v, _r = A.decide(facts(conclusion="failure"))
        self.assertEqual("not_supported", v)

    def test_c3_followup_fix_not_supported(self):
        kind, v, _r = A.decide(facts(followups=["abc"]))
        self.assertEqual("not_supported", v)

    def test_c1_missing_run_not_supported(self):
        kind, v, _r = A.decide(facts(c1=False))
        self.assertEqual("not_supported", v)

    def test_unmerged_blocked(self):
        kind, v, _r = A.decide(None)
        self.assertEqual(("blocked", None), (kind, v))

    def test_run_in_progress_blocked(self):
        kind, v, _r = A.decide(facts(status="in_progress", conclusion=None))
        self.assertEqual("blocked", kind)


class TestRefusalWritesNothing(unittest.TestCase):
    """注意：这些用例**只写临时目录**。

    曾经踩过一次：ART 指向真实 `ledger/`，用例结束时 os.remove() 把
    **已提交的**裁决件删掉，随后的 `git add -A` 把这个删除一起提交进仓库
    （见 heng 24b48fb 的 diff）。测试写进生产目录 = 测试有权破坏产物，
    所以 OUT_DIR 一律重定向到 tmp。
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="adjp1_")
        self.real_out = A.OUT_DIR
        A.OUT_DIR = self.tmp

    def tearDown(self):
        A.OUT_DIR = self.real_out
        shutil.rmtree(self.tmp, ignore_errors=True)

    @property
    def ART(self):
        return os.path.join(self.tmp, "adjudication-P-2026-12-24-01.json")

    def _run(self, injected, keep=False):
        if os.path.exists(self.ART):
            os.remove(self.ART)
        real_c, real_t, real_s = A.collect, A._token, A.sealed_fp
        A.collect = lambda tok: injected
        A._token = lambda: "x"
        A.sealed_fp = lambda: ("f" * 64, "stub claim")
        try:
            code = A.adjudicate()
        finally:
            A.collect, A._token, A.sealed_fp = real_c, real_t, real_s
        wrote = os.path.exists(self.ART)
        data = None
        if wrote:
            if keep:
                with open(self.ART, encoding="utf-8") as fh:
                    data = json.load(fh)
            else:
                os.remove(self.ART)
        return code, wrote, data

    def test_unmerged_exit3_no_artifact(self):
        code, wrote, _d = self._run(None)
        self.assertEqual(3, code)
        self.assertFalse(wrote, "未合并却写出了裁决文件")

    def test_in_progress_exit3_no_artifact(self):
        code, wrote, _d = self._run(facts(status="queued", conclusion=None))
        self.assertEqual(3, code)
        self.assertFalse(wrote, "run 没跑完就落盘了裁决")

    def test_completed_writes_artifact_with_protocol_fp(self):
        code, _w, out = self._run(facts(), keep=True)
        self.assertEqual(0, code)
        self.assertIsNotNone(out, "裁决文件不存在")
        self.assertEqual(A.protocol_fp(), out["protocol_fp"],
                         "产物里的口径指纹与代码不符（判据被改过）")
        self.assertEqual("supported", out["verdict"])
        self.assertTrue(out["adjudicated_after_seal"])

    def test_repo_ledger_untouched_by_tests(self):
        """回归锁：真实 ledger 里的裁决件不能被测试删掉。"""
        real = os.path.join(ROOT, "ledger", "adjudication-P-2026-12-24-01.json")
        self.assertTrue(os.path.isfile(real),
                        "真实裁决件缺失——测试又写到生产目录了")


if __name__ == "__main__":
    unittest.main()
