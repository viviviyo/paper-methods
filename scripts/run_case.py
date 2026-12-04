#!/usr/bin/env python3
"""run_case.py — 方法与实验章节写作的评测入口：/input → /app/output/result.json

脚本负责确定性工作：抽参数并绑来源、核对正文数值与材料是否一致、点出缺哪些复现必需项。
模型负责写作：把参数表与缺口清单变成一段能复现的方法章节。
顺序不能反——先让脚本把事实钉死，模型再动笔，才不会为了句子顺而补出数值。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import params as P  # noqa: E402
import verify  # noqa: E402

INPUT_ROOTS = ("/input", "/app/input", "/app/work", "/app/data", "/workspace/input", "/workspace")
OUTPUT_ROOTS = ("/app/output", "/app/outputs", "/workspace/outputs")


def _writable(p: Path) -> bool:
    try:
        p.mkdir(parents=True, exist_ok=True)
        probe = p / ".w"
        probe.write_text("1", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _pick_input(preferred: Path) -> Path:
    if preferred.is_dir():
        return preferred
    for cand in INPUT_ROOTS:
        d = Path(cand)
        if d.is_dir() and any(d.glob("*.json")):
            return d
    return preferred


def _pick_output(preferred: Path) -> Path:
    if _writable(preferred):
        return preferred
    for cand in OUTPUT_ROOTS:
        d = Path(cand)
        if _writable(d):
            return d
    return preferred


def _mirror(outdir: Path, names: tuple[str, ...], roots: tuple[str, ...] | None = None) -> list[str]:
    """把交付物镜像到其余候选输出根。

    平台验收侧实际扫的根是 /app/outputs 与 /workspace/outputs，不是 /app/output。
    只在父目录已存在时启用，避免 Windows 把 /app 解析成 C:/app 到处乱建目录。
    返回实际写入的目录列表（便于测试与日志）。
    """
    done: list[str] = []
    for cand in (roots if roots is not None else OUTPUT_ROOTS):
        d = Path(cand)
        if d == outdir or not d.parent.exists():
            continue
        try:
            d.mkdir(parents=True, exist_ok=True)
            for n in names:
                src = outdir / n
                if src.is_file():
                    (d / n).write_bytes(src.read_bytes())
            done.append(str(d))
        except OSError:
            continue
    return done


def _load_case(indir: Path) -> tuple[dict, str]:
    for name in ("case.json", "input.json", "task.json"):
        p = indir / name
        if p.is_file():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                return d, str(d.get("case_id") or p.stem)
            except (json.JSONDecodeError, OSError):
                continue
    return {}, "unknown"


def _draft_numbers(draft_text: str) -> list[str]:
    return sorted(verify.nums(draft_text))


def _loose_text(text: str) -> str:
    """忽略大小写与连接符，比较 bert-base / BERT-base、sst2 / SST-2。"""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", text.casefold())


def _value_mentioned(value: str, draft_text: str, draft_nums: set[str]) -> bool:
    if verify.NUM.fullmatch(value):
        return verify.norm_num(value) in draft_nums
    return bool(_loose_text(value)) and _loose_text(value) in _loose_text(draft_text)


def run(indir: Path, outdir: Path) -> dict:
    case, case_id = _load_case(indir)
    contract = case.get("output_contract") or {}
    if isinstance(contract, list):
        contract = {k: None for k in contract}

    materials, drafts = P.load_bundle(indir)
    rows = P.extract(materials)

    material_text = "\n".join(
        p.read_text(encoding="utf-8", errors="replace") for p in materials
    )
    draft_text = "\n".join(
        p.read_text(encoding="utf-8", errors="replace") for p in drafts
    )

    material_nums = set(verify.nums(material_text))
    draft_nums = set(_draft_numbers(draft_text))

    unbacked: list[str] = []
    missing_from_draft: list[str] = []
    if draft_text:
        # 正文里有、材料里没有 → 可能是编的
        unbacked = sorted(draft_nums - material_nums)
        # 参数表里有、正文没写 → 复现时读不到
        for r in rows:
            if not _value_mentioned(r["value"], draft_text, draft_nums):
                missing_from_draft.append(f"{r['name']}={r['value']}（{r['source_file']}:{r['source_line']}）")

    check = P.checklist(material_text)
    gaps = [c["item"] for c in check if not c["found"]]

    uncertainty: list[str] = []
    if not rows:
        uncertainty.append("材料里没有抽到任何键值形式的参数；如需参数表，请提供配置文件或运行日志。")
    if not drafts:
        uncertainty.append("没有识别到草稿文件（文件名含 draft/manuscript/section 等），本次只产出材料侧事实。")
    if gaps:
        uncertainty.append("以下复现必需项在材料中未出现，需作者确认后再写入正文：" + "、".join(gaps))

    if rows and draft_text and not unbacked:
        status = "ok"
    elif rows or draft_text or materials:
        status = "partial"
    else:
        status = "failed"

    res = {
        "case_id": case_id,
        "status": status,
        "params_table": rows,
        "params_markdown": P.to_markdown(rows),
        "repro_checklist": check,
        "gaps": gaps,
        "draft_check": {
            "has_draft": bool(draft_text),
            "numbers_in_draft": len(draft_nums),
            "unbacked_numbers": unbacked,
            "params_not_mentioned": missing_from_draft[:30],
        },
        "sources": [
            {"kind": "param", "file": r["source_file"], "line": r["source_line"], "name": r["name"]}
            for r in rows
        ],
        "uncertainty": uncertainty,
    }
    for k in contract:
        res.setdefault(k, None)
    if contract:
        res["output_contract_echo"] = list(contract.keys())

    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "result.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    (outdir / "params.md").write_text(
        "# 参数表（含来源）\n\n" + P.to_markdown(rows) + "\n", encoding="utf-8")
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="平台评测入口：/input → /app/output/result.json")
    ap.add_argument("--input", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    indir = Path(a.input) if a.input else _pick_input(Path("/input"))
    explicit_out = bool(a.out)
    outdir = Path(a.out) if explicit_out else _pick_output(Path("/app/output"))
    res = run(indir, outdir)
    if not explicit_out:
        _mirror(outdir, ("result.json", "params.md"))
    print(f"  输入 {indir}  →  输出 {outdir}")
    print(f"✓ status={res['status']}  参数 {len(res['params_table'])}  缺口 {len(res['gaps'])}  "
          f"无依据数值 {len(res['draft_check']['unbacked_numbers'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
