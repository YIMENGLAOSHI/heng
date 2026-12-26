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
    def test_real_damage_set_equals_known_ledger(self):
        self.assertEqual(set(EI.KNOWN_DAMAGED), set(EI.scan()),
                         "受损集合与登记不一致：新增了，或修好了没删条目")

    def test_every_known_entry_explains_repair_path(self):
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
            _write(tmp, "newly_broken.json", b'{"msg": "\xef\xbf\xbd"}')
            EI.EVIDENCE_DIR = tmp
            self.assertEqual(1, EI.main(), "受损扩大却没让扫描失败")
        finally:
            EI.EVIDENCE_DIR = real
            shutil.rmtree(tmp, ignore_errors=True)

    def test_main_fails_when_repaired_entry_not_removed(self):
        """修好了但不删登记 → 也要失败（登记必须跟着事实走，不能只增不减）。"""
        real = EI.EVIDENCE_DIR
        tmp = tempfile.mkdtemp(prefix="evint_fixed_")
        try:
            _write(tmp, "clean.json", b'{"msg": "ok"}')
            EI.EVIDENCE_DIR = tmp
            self.assertEqual(1, EI.main())
        finally:
            EI.EVIDENCE_DIR = real
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
