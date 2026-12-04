#!/usr/bin/env python3
"""params.py — 从实验材料里抽参数，并绑定来源（文件 + 行号）。

只抽「看起来像参数赋值」的东西，不做语义猜测：
YAML/JSON 的 key: value、命令行 --key value、等号赋值、日志里的 key=value。
抽不到就是抽不到，宁可少也不要编。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

# key = value / key: value，允许中文键
KV = re.compile(
    r"(?P<key>[A-Za-z][A-Za-z0-9_.\- ]{1,40}?|[一-龥]{2,12})"
    r"\s*(?P<sep>[:=])\s*"
    r"(?P<val>-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?\s*(?:%|ms|s|h|GB|MB|KB|M|K|epochs?|steps?|layers?|heads?)?"
    r"|true|false|True|False|\"[^\"]{0,60}\"|'[^']{0,60}'|[A-Za-z0-9_.\-/:]{1,60})"
)
CLI = re.compile(r"--(?P<key>[A-Za-z][A-Za-z0-9_\-]{1,30})[\s=]+(?P<val>-?\d+(?:\.\d+)?|\S{1,40})")

SKIP_KEYS = {
    "http", "https", "version", "date", "time", "id", "uuid", "path", "url",
    "email", "author", "title", "name",
}

TEXT_SUFFIX = {".md", ".txt", ".yaml", ".yml", ".json", ".log", ".cfg", ".conf", ".ini", ".csv"}
CONTROL_FILES = {"case.json", "input.json", "task.json", "task.md"}


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _unit_of(value: str) -> str | None:
    m = re.search(r"(%|ms|s|h|GB|MB|KB|M|K|epochs?|steps?|layers?|heads?)\s*$", value)
    if not m:
        return None
    u = m.group(1)
    return {"percent": "%", "epoch": "epoch", "step": "step", "layer": "layer", "head": "head"}.get(u, u)


def extract(materials: list[Path]) -> list[dict]:
    """返回去重后的参数表，每条都带来源文件与行号。"""
    seen: dict[tuple[str, str], dict] = {}
    for p in materials:
        if p.suffix.lower() not in TEXT_SUFFIX:
            continue
        for lineno, line in enumerate(_read(p).splitlines(), start=1):
            if len(line) > 500 or line.lstrip().startswith("#!"):
                continue
            for rx in (CLI, KV):
                for m in rx.finditer(line):
                    key = m.group("key").strip().strip("-").lower()
                    val = m.group("val").strip()
                    if key in SKIP_KEYS or len(key) < 2 or not val:
                        continue
                    if key.isdigit():
                        continue
                    dedup = (key, val)
                    if dedup in seen:
                        continue
                    seen[dedup] = {
                        "name": m.group("key").strip(),
                        "value": val,
                        "unit": _unit_of(val),
                        "source_file": p.name,
                        "source_line": lineno,
                        "context": line.strip()[:160],
                    }
    return sorted(seen.values(), key=lambda d: (d["source_file"], d["source_line"]))


#: 「写得全」的检查项：方法章节必须交代的东西，缺了就点名
ESSENTIALS = {
    "数据集与版本": ("dataset", "数据集", "corpus", "语料", "版本"),
    "数据划分": ("split", "划分", "train/valid", "训练集", "验证集", "测试集"),
    "随机种子": ("seed", "随机种子"),
    "硬件环境": ("a100", "v100", "h100", "rtx", "nvidia", "3090", "4090", "显卡", "显存"),
    "软件版本": ("torch", "pytorch", "tensorflow", "python", "软件版本", "框架版本"),
    "重复次数": ("repeat", "runs", "run_count", "重复实验", "重复运行", "独立运行", "trials"),
    "评价指标": ("accuracy", "acc", "f1", "bleu", "rouge", "precision", "recall", "评价指标", "评测指标", "metric"),
    "基线对照": ("baseline", "基线", "对照", "compared"),
}


def checklist(text: str) -> list[dict]:
    """材料里出现了哪些必需品。命中靠关键词，命不中不算命中。"""
    low = text.lower()
    out = []
    for label, keys in ESSENTIALS.items():
        hit = [k for k in keys if k.lower() in low]
        out.append({"item": label, "found": bool(hit), "evidence": hit[:3]})
    return out


def load_bundle(target: Path) -> tuple[list[Path], list[Path]]:
    """把输入目录分成「材料」与「草稿」两类，按文件名猜，猜不出就都算材料。"""
    materials, drafts = [], []
    for p in sorted(target.rglob("*")):
        if (
            not p.is_file()
            or p.suffix.lower() not in TEXT_SUFFIX
            or p.name.casefold() in CONTROL_FILES
        ):
            continue
        name = p.stem.lower()
        if any(k in name for k in ("draft", "manuscript", "section", "method", "草稿", "正文")):
            drafts.append(p)
        else:
            materials.append(p)
    return materials, drafts


def to_markdown(rows: list[dict]) -> str:
    lines = ["| 参数 | 取值 | 单位 | 来源 |", "| --- | --- | --- | --- |"]
    for r in rows:
        lines.append(
            f"| `{r['name']}` | {r['value']} | {r['unit'] or '—'} | "
            f"{r['source_file']}:{r['source_line']} |"
        )
    return "\n".join(lines)


def main(argv=None) -> int:
    target = Path(argv[0]) if argv else Path(".")
    mats, _ = load_bundle(target)
    rows = extract(mats)
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv[1:]))
