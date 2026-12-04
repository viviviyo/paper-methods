---
name: paper-methods
description: 方法与实验章节写作的事实底座——从配置文件、运行日志和实验记录里抽参数并绑定来源，核对正文数值是否与材料一致，点出复现必需但缺失的项，再据此写方法章节。当用户要写方法与实验章节、整理实验设置、生成参数表、检查正文参数与配置是否对得上、或要求"别为了句子顺就补数值"时使用。触发词：方法章节、实验设置、参数表、可复现性、复现清单、method section、赛题 05。
---

# paper-methods · 方法与实验章节写作

## 平台评测怎么调用本 Skill（先读这一节）

官方题面（`task.md` 末节 Runtime contract）规定：

> The evaluator installs the actual Skill under **`/skills/weekly-skill`**, then runs official
> DeepSeek Harness on each fixed original case.
> At execution time original input is **`/input/case.json`** and task.md.
> Work under `/app/work`; final actual results and editable artifacts belong under
> **`/app/output`**, including result.json with all original output_contract fields and case_id.

```bash
python scripts/run_case.py            # 默认 /input → /app/output
```

产出 `result.json` 与 `params.md`。**先跑脚本，再动笔**：

1. 读 `params.md` 的参数表（每行都带来源文件与行号）；
2. 读 `result.json` 的 `gaps`（材料里缺的复现必需项）和 `draft_check.unbacked_numbers`（正文里没有材料支撑的数值）；
3. 再写方法章节：**参数只用表里的，缺口写成待作者确认，不要补数**。

## 核心立场

方法章节最严重的错误不是文笔，是**为了让段落顺畅而编出一个数值**。
一个假的 `lr=5e-5` 会让整段复现指引失效，而且读者看不出来。所以顺序必须是：

```
材料 → 参数表（带来源）→ 缺口清单 → 正文
```

反过来（先写正文再找依据）一定会补数。本 Skill 用脚本把前三步钉死，模型只做最后一步。

## 它抽什么、查什么

**抽参数**（`scripts/params.py`）：YAML/JSON 的 `key: value`、命令行 `--key value`、
等号赋值、日志里的 `key=value`。只抽字面赋值，不做语义猜测；抽不到就报抽不到。

**查三件事**（`scripts/run_case.py`）：

| 检查 | 判据 | 对应考点 |
| --- | --- | --- |
| 参数来源 | 每个参数都带 `source_file:source_line` | 写得准 |
| 无依据数值 | 正文出现的数字，若材料里找不到 → 列为 `unbacked_numbers` | 写得准 |
| 复现缺口 | 数据集/划分/种子/硬件/软件版本/重复次数/指标/基线 八项，缺哪项点名 | 写得全、做得着 |

八项检查用的是关键词命中，**命不中不算命中**——宁可报"缺失待确认"，也不替作者假定。
所以它会有误报（材料用词不同），这时应按 `evidence` 字段回看原文，不要直接照抄结论。

硬件项需要具体型号或明确的硬件名称，`device=cuda:0` 只说明设备序号；重复次数指独立运行或重复实验，
`epoch` 是训练轮次，不能替代重复次数。

## 输出字段

```jsonc
{
  "case_id": "…",
  "status": "ok|partial|failed",
  "params_table": [ { "name": "learning_rate", "value": "0.00002", "unit": null,
                      "source_file": "config.yaml", "source_line": 2, "context": "…" } ],
  "params_markdown": "| 参数 | 取值 | 单位 | 来源 | …",
  "repro_checklist": [ { "item": "随机种子", "found": true, "evidence": ["seed"] } ],
  "gaps": ["基线对照"],
  "draft_check": {
    "has_draft": true,
    "unbacked_numbers": ["93.5%"],       // 正文有、材料没有 → 疑似编造
    "params_not_mentioned": ["seed=42（config.yaml:5）"]   // 材料有、正文没写 → 复现读不到
  },
  "sources": [ { "kind": "param", "file": "config.yaml", "line": 2, "name": "learning_rate" } ],
  "uncertainty": ["…"]
}
```

## 写作时要守住的三条

1. **参数表是唯一事实源**。正文里的每个数值都应能在 `params_table` 里找到；找不到的，要么删，要么标成待确认。
2. **缺口不填补**。`gaps` 里的项如果材料确实没有，正文写成"（此处参数缺失，需作者补充）"，不要写一个"合理"的值。
3. **对照要说可比性**。写基线时必须交代基线版本与是否同预算，否则"优于基线"不成立。

## 边界

- 材料里没有键值对（纯散文的实验记录）：参数表为空，`status: partial`，并说明原因，不硬凑。
- 没有草稿文件：只产出材料侧事实（参数表 + 缺口），不代写正文。
- 数值可能是页数、年份等非实验数字：`unbacked_numbers` 会一并报出，属于提示而非定罪，需人工回看。

## 依赖

只用标准库（`re` / `json` / `pathlib`），无第三方依赖。

## 自测

```bash
python tests/test_methods.py     # 参数抽取、来源绑定、编造数值识别、缺口判定、失败路径
```
