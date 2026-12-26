# -*- coding: utf-8 -*-
"""test_evidence_integrity.py — 证据工件完整性扫描的自证锁。

两条都要：探测器必须抓得住植入的损坏（否则是装饰），
受损集合必须等于登记清单（否则"已知受损"会变成无限扩大的垃圾桶）。
"""
import io
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import evidence_integrity as EI      # noqa: E402


def _write(d, name, raw):
    with open(os.path.join(d, name), "wb") as fh:
        fh.write(raw)


class TestDetector(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="evint_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_finds_planted_replacement_chars(self):
        _write(self.tmp, "a.evidence.json", b'{"msg": "zero + zero \xef\xbf\xbd zero + 1"}')
        _write(self.tmp, "b.evidence.json", b'{"msg": "clean \xe2\x89\xa1 ok"}')
        got = EI.scan(self.tmp)
        self.assertEqual({"a.evidence.json": 1}, got,
                         "探测器没抓到植入的 U+FFFD —— 这个门是装饰")

    def test_clean_dir_reports_nothing(self):
        _write(self.tmp, "ok.evidence.json", b'{"msg": "\xe2\x89\xa1"}')
        self.assertEqual({}, EI.scan(self.tmp))

    def test_counts_multiple_occurrences(self):
        _write(self.tmp, "m.json", b"\xef\xbf\xbd x \xef\xbf\xbd y \xef\xbf\xbd")
        self.assertEqual({"m.json": 3}, EI.scan(self.tmp))


class TestLedgerAgreement(unittest.TestCase):
    def test_repo_currently_clean(self):
        """修复后的事实基线：仓库里不应再有任何 U+FFFD。"""
        self.assertEqual({}, EI.scan(), "证据文件重新出现替换字符")

    def test_real_damage_set_equals_known_ledger(self):
        self.assertEqual(set(EI.KNOWN_DAMAGED), set(EI.scan()),
                         "受损集合与登记不一致：新增了，或修好了没删条目")

    def test_known_entries_are_actionable(self):
        for name, why in EI.KNOWN_DAMAGED.items():
            self.assertIn("修复", why, "%s 的登记没写修复路径" % name)

    def test_main_fails_when_damage_grows(self):
        """新出现一个受损文件而清单没更新 → 必须失败，而不是继续静默。"""
        real = EI.EVIDENCE_DIR
        tmp = tempfile.mkdtemp(prefix="evint_grow_")
        try:
            for f in os.listdir(real):
                if f.endswith(".json"):
                    shutil.copyfile(os.path.join(real, f), os.path.join(tmp, f))
            with open(os.path.join(tmp, "newly_broken.json"), "wb") as fh:
                fh.write(b'{"msg": "\xef\xbf\xbd"}')
            EI.EVIDENCE_DIR = tmp
            self.assertEqual(1, EI.main(), "受损扩大却没让扫描失败")
        finally:
            EI.EVIDENCE_DIR = real
            shutil.rmtree(tmp, ignore_errors=True)

    def test_main_fails_when_repaired_entry_not_removed(self):
        """修好了但不删登记 → 也要失败（登记必须跟着事实走，不能只增不减）。"""
        saved = EI.KNOWN_DAMAGED
        try:
            EI.KNOWN_DAMAGED = {"ghost.json": "已修复但条目没删（修复路径：略）"}
            self.assertEqual(1, EI.main())
        finally:
            EI.KNOWN_DAMAGED = saved


class TestToolOutputCapture(unittest.TestCase):
    """生成器两个根因的行为锁：拆掉即挂，否则修好的产物下次重跑又烂。"""

    def setUp(self):
        sys.path.insert(0, os.path.join(ROOT, "src"))
        import heng
        self.heng = heng

    def test_decode_falls_back_off_utf8(self):
        raw = "zero + zero ≡ zero + 1".encode("cp936")
        self.assertRaises(UnicodeDecodeError, raw.decode, "utf-8")
        text, enc = self.heng.decode_tool_output(raw)
        self.assertIn("≡", text)
        self.assertNotIn("\ufffd", text)

    def test_decode_prefers_utf8_when_valid(self):
        text, enc = self.heng.decode_tool_output("≡ ok".encode("utf-8"))
        self.assertEqual("utf-8", enc)
        self.assertIn("≡", text)

    def test_lean_error_is_not_swallowed_by_stderr_warning(self):
        """Lean 把编译错误写在 stdout；若实现退回 `stderr or stdout`，
        证据里就只剩 elan 警告，判定依据整段消失。这条锁就是防它复发。"""
        import subprocess as sp
        real = self.heng.subprocess.run
        real_exists = os.path.exists

        class Fake:
            returncode = 1
            stderr = b"warning: failed to query latest release, using existing version\n"
            stdout = (b"bad_claim.lean:4:12: error: Tactic `rfl` failed: "
                      b"The left-hand side\n  0 + 0\nis not definitionally equal to"
                      b" the right-hand side\n  0 + 1\n")

        self.heng.subprocess.run = lambda *a, **k: Fake()
        self.heng.os.path.exists = lambda p: True
        try:
            rc, msg, enc = self.heng.compile_lean("x.lean")
        finally:
            self.heng.subprocess.run = real
            self.heng.os.path.exists = real_exists
        self.assertEqual(1, rc)
        self.assertIn("rfl", msg, "错误内容被 stderr 挤掉了（msg=%r）" % msg[:80])
        self.assertIn("warning", msg, "stderr 的警告也应保留，不能只挑一路")


if __name__ == "__main__":
    unittest.main()
