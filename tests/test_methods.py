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
_FIXTURE = _HERE / "fixtures" / "acceptance_case"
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

    def test_control_files_are_not_materials(self) -> None:
        materials, drafts = P.load_bundle(_FIXTURE)
        names = {p.name for p in materials}
        self.assertNotIn("case.json", names)
        self.assertNotIn("task.md", names)
        self.assertIn("config.yaml", names)
        self.assertEqual([p.name for p in drafts], ["draft.md"])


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

    def test_fixture_sources_bind_to_exact_lines(self) -> None:
        res = run_case.run(_FIXTURE, _TMP / "fixture_sources_out")
        expected = {
            ("model", "config.yaml", 1),
            ("learning_rate", "config.yaml", 2),
            ("batch_size", "config.yaml", 3),
            ("epochs", "config.yaml", 4),
            ("seed", "config.yaml", 5),
            ("optimizer", "config.yaml", 6),
            ("dataset", "train.log", 1),
            ("split", "train.log", 1),
            ("step", "train.log", 2),
            ("loss", "train.log", 2),
            ("acc", "train.log", 3),
            ("device", "train.log", 4),
        }
        actual = {
            (r["name"], r["source_file"], r["source_line"])
            for r in res["params_table"]
        }
        self.assertEqual(actual, expected)
        for row in res["params_table"]:
            self.assertTrue(row["source_file"])
            self.assertGreaterEqual(row["source_line"], 1)
            self.assertTrue(row["context"])

    def test_fixture_flags_wrong_parameter_and_fabricated_metric(self) -> None:
        res = run_case.run(_FIXTURE, _TMP / "fixture_numbers_out")
        self.assertEqual(
            res["draft_check"]["unbacked_numbers"],
            ["5e-5", "93.5%"],
        )
        self.assertIn(
            "learning_rate=2e-5（config.yaml:2）",
            res["draft_check"]["params_not_mentioned"],
        )

    def test_fixture_uses_material_only_for_gaps(self) -> None:
        res = run_case.run(_FIXTURE, _TMP / "fixture_gaps_out")
        self.assertEqual(
            res["gaps"],
            ["硬件环境", "软件版本", "重复次数", "基线对照"],
        )
        seed = next(c for c in res["repro_checklist"] if c["item"] == "随机种子")
        self.assertTrue(seed["found"])
        self.assertEqual(seed["evidence"], ["seed"])

    def test_prose_only_is_partial_without_inventing_params(self) -> None:
        d = Path(tempfile.mkdtemp(dir=_TMP))
        (d / "notes.md").write_text(
            "本次实验使用预训练语言模型完成文本分类训练。训练过程稳定，"
            "验证集上的分类表现达到预期，但这里只保留文字记录，"
            "没有重复誊写配置项和运行指标。",
            encoding="utf-8",
        )
        (d / "case.json").write_text(
            json.dumps({"case_id": "prose-only"}),
            encoding="utf-8",
        )
        res = run_case.run(d, d / "out")
        self.assertEqual(res["status"], "partial")
        self.assertEqual(res["params_table"], [])
        self.assertIn("评价指标", res["gaps"])
        self.assertIn("重复次数", res["gaps"])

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


class T3Mirror(unittest.TestCase):
    """平台扫的是 /app/outputs 与 /workspace/outputs，交付物必须镜像过去。"""

    def _roots(self) -> tuple[Path, Path, Path]:
        base = Path(tempfile.mkdtemp(dir=_TMP))
        main = base / "app" / "output"
        alt1 = base / "app" / "outputs"
        alt2 = base / "workspace" / "outputs"
        for d in (main, alt1.parent, alt2.parent):
            d.mkdir(parents=True, exist_ok=True)
        return main, alt1, alt2

    def test_mirrored_to_other_roots(self) -> None:
        main, alt1, alt2 = self._roots()
        main.mkdir(parents=True, exist_ok=True)
        (main / "result.json").write_text('{"status":"ok"}', encoding="utf-8")
        done = run_case._mirror(main, ("result.json",), (str(main), str(alt1), str(alt2)))
        self.assertEqual(len(done), 2)
        self.assertTrue((alt1 / "result.json").is_file())
        self.assertEqual((alt2 / "result.json").read_text(encoding="utf-8"), '{"status":"ok"}')

    def test_missing_parent_skipped(self) -> None:
        main, _, _ = self._roots()
        main.mkdir(parents=True, exist_ok=True)
        (main / "result.json").write_text("{}", encoding="utf-8")
        ghost = main.parent / "nodir" / "deep"
        self.assertEqual(run_case._mirror(main, ("result.json",), (str(ghost),)), [])
        self.assertFalse(ghost.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
