#!/usr/bin/env python3
"""paper-methods 回归测试：参数抽取、来源绑定、编造数值识别、缺口判定。

    python tests/test_methods.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
sys.path.insert(0, str(_ROOT / "scripts"))

import params as P  # noqa: E402
import run_case  # noqa: E402
import verify  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="paper_methods_test_"))

CONFIG = """model: bert-base
learning_rate: 0.00002
batch_size: 32
seed: 42
"""
LOG = """[info] device=cuda:0
[info] dataset=sst2 split=train/valid/test
[info] epoch=10 acc=0.912
"""
GOOD_DRAFT = "采用 BERT-base，学习率 0.00002，批大小 32，随机种子 42，训练 10 个 epoch，准确率 0.912。"
BAD_DRAFT = "采用 BERT-base，学习率 5e-5，批大小 32，准确率 93.5%。"


class T1Extract(unittest.TestCase):
    def _mats(self) -> Path:
        d = Path(tempfile.mkdtemp(dir=_TMP))
        (d / "config.yaml").write_text(CONFIG, encoding="utf-8")
        (d / "train.log").write_text(LOG, encoding="utf-8")
        return d

    def test_params_found(self) -> None:
        d = self._mats()
        rows = P.extract(sorted(d.iterdir()))
        names = {r["name"].lower() for r in rows}
        self.assertIn("learning_rate", names)
        self.assertIn("batch_size", names)

    def test_source_binding(self) -> None:
        d = self._mats()
        rows = P.extract(sorted(d.iterdir()))
        for r in rows:
            self.assertTrue(r["source_file"])
            self.assertGreaterEqual(r["source_line"], 1)

    def test_log_kv_extracted(self) -> None:
        d = self._mats()
        rows = P.extract(sorted(d.iterdir()))
        device = next(r for r in rows if r["name"].lower() == "device")
        self.assertEqual(device["value"], "cuda:0")
        self.assertEqual(device["source_line"], 1)

    def test_scientific_notation_and_identifier_suffix(self) -> None:
        found = set(verify.nums("学习率 5e-5，数据集 SST-2，准确率 93.5%"))
        self.assertIn("5e-5", found)
        self.assertIn("93.5%", found)
        self.assertNotIn("2", found)

    def test_no_params_returns_empty(self) -> None:
        d = Path(tempfile.mkdtemp(dir=_TMP))
        (d / "note.md").write_text("这段文字里没有任何参数赋值。", encoding="utf-8")
        self.assertEqual(P.extract(sorted(d.iterdir())), [])


class T2Run(unittest.TestCase):
    def _case(self, draft: str | None) -> Path:
        d = Path(tempfile.mkdtemp(dir=_TMP))
        (d / "config.yaml").write_text(CONFIG, encoding="utf-8")
        (d / "train.log").write_text(LOG, encoding="utf-8")
        if draft is not None:
            (d / "draft.md").write_text(draft, encoding="utf-8")
        (d / "case.json").write_text(
            json.dumps({"case_id": "m-1", "output_contract": {"params_table": "", "gaps": ""}}),
            encoding="utf-8")
        return d

    def test_good_draft_no_unbacked(self) -> None:
        case = self._case(GOOD_DRAFT)
        res = run_case.run(case, case / "out")
        self.assertEqual(res["draft_check"]["unbacked_numbers"], [])

    def test_fabricated_number_caught(self) -> None:
        case = self._case(BAD_DRAFT)
        res = run_case.run(case, case / "out")
        self.assertEqual(
            res["draft_check"]["unbacked_numbers"],
            ["5e-5", "93.5%"],
        )

    def test_gaps_reported(self) -> None:
        case = self._case(GOOD_DRAFT)
        res = run_case.run(case, case / "out")
        self.assertIsInstance(res["gaps"], list)
        for item in ("硬件环境", "软件版本", "重复次数", "基线对照"):
            self.assertIn(item, res["gaps"])

    def test_draft_claims_do_not_fill_material_gaps(self) -> None:
        draft = GOOD_DRAFT + " 在 NVIDIA A100 上重复三次，使用 PyTorch 2.1，并设置 baseline。"
        case = self._case(draft)
        res = run_case.run(case, case / "out")
        for item in ("硬件环境", "软件版本", "重复次数", "基线对照"):
            self.assertIn(item, res["gaps"])

    def test_case_metadata_is_not_material(self) -> None:
        case = self._case("未报告比例 99%。")
        (case / "case.json").write_text(
            json.dumps({"case_id": "99", "output_contract": {}}),
            encoding="utf-8",
        )
        res = run_case.run(case, case / "out")
        self.assertIn("99%", res["draft_check"]["unbacked_numbers"])

    def test_mentioned_values_ignore_case_and_connectors(self) -> None:
        case = self._case(GOOD_DRAFT + " 使用 AdamW。")
        (case / "config.yaml").write_text(
            CONFIG + "optimizer: adamw\n",
            encoding="utf-8",
        )
        res = run_case.run(case, case / "out")
        mentioned = res["draft_check"]["params_not_mentioned"]
        self.assertFalse(any(item.startswith("model=") for item in mentioned))
        self.assertFalse(any(item.startswith("optimizer=") for item in mentioned))

    def test_params_md_written(self) -> None:
        case = self._case(GOOD_DRAFT)
        out = case / "out"
        run_case.run(case, out)
        self.assertTrue((out / "params.md").is_file())

    def test_no_draft_is_partial_with_reason(self) -> None:
        case = self._case(None)
        res = run_case.run(case, case / "out")
        self.assertEqual(res["status"], "partial")
        self.assertTrue(any("草稿" in u for u in res["uncertainty"]))

    def test_contract_echoed(self) -> None:
        case = self._case(GOOD_DRAFT)
        res = run_case.run(case, case / "out")
        self.assertIn("output_contract_echo", res)
        for k in ("params_table", "gaps"):
            self.assertIn(k, res["output_contract_echo"])

    def test_empty_input_fails(self) -> None:
        d = Path(tempfile.mkdtemp(dir=_TMP))
        (d / "case.json").write_text('{"case_id":"empty"}', encoding="utf-8")
        res = run_case.run(d, d / "out")
        self.assertEqual(res["status"], "failed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
