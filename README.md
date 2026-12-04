# paper-methods · 方法与实验章节写作的事实底座

> 玻尔高校挑战赛 · 郑大分站赛（第一期）赛题 05（写作09｜方法与实验章节写作）参赛作品

方法章节最严重的错误不是文笔，是**为了让句子顺而补出一个数值**。一个假的 `lr=5e-5`
会让整段复现指引失效，而且读者看不出来。

所以这个 Skill 把顺序钉死：**材料 → 参数表（带来源）→ 缺口清单 → 正文**。
先写正文再找依据，一定会补数。

## 用法

```bash
python scripts/run_case.py                  # /input → /app/output
```

产出 `result.json` 与 `params.md`。先读参数表和缺口，再动笔。

## 它查三件事

| 检查 | 判据 | 对应考点 |
| --- | --- | --- |
| 参数来源 | 每个参数带 `source_file:source_line` | 写得准 |
| 无依据数值 | 正文出现、材料里找不到的数字 → `unbacked_numbers` | 写得准 |
| 复现缺口 | 数据集/划分/种子/硬件/软件版本/重复次数/指标/基线 八项点名 | 写得全、做得着 |

实测案例（配置写了 `learning_rate: 2e-5`，日志写 `acc=0.912`，草稿写"学习率 5e-5…准确率 93.5%"）：

```
unbacked_numbers: ["5e-5", "93.5%"]     ← 两个都与材料不一致
params_not_mentioned: ["learning_rate=2e-5（config.yaml:2）", "seed=42（config.yaml:5）", …]
gaps: ["硬件环境", "软件版本", "重复次数", "基线对照"]
```

这三行就是给作者的回执：哪里编了、哪里漏了、哪里根本没有。

## 抽参数的规则

只抽字面赋值，不做语义猜测：

- YAML/JSON：`key: value`
- 命令行：`--key value` / `--key=value`
- 日志与等号赋值：`key=value`
- 支持中文键（`学习率: 0.00002`）

抽不到就报抽不到（`params_table` 为空 + `status: partial`），不硬凑。
脚本递归扫描输入目录中的材料，但会排除平台控制文件 `case.json` 与 `task.md`。

## 八项复现检查会误报

关键词命中制：材料用词与表里不同（比如把"设备"写成"卡"）就会漏。`evidence` 字段给出命中的词，
**应回看原文再决定，不要把结论直接抄进正文**。

硬件项需要具体型号或明确的硬件名称，`device=cuda:0` 只说明设备序号；
`epoch` 是训练轮次，不能替代独立重复运行次数。

## 输出

`result.json`：`case_id` / `status` / `params_table` / `params_markdown` / `repro_checklist` /
`gaps` / `draft_check` / `sources` / `uncertainty`，并回抄 `output_contract` 的每个键。
`draft_check` 包含 `has_draft`、`numbers_in_draft`、`unbacked_numbers` 与
`params_not_mentioned`。

## 写作三条硬规则

1. 正文每个数值都要能在 `params_table` 里找到；找不到就删或标待确认。
2. `gaps` 里的项若材料确实没有，写"（参数缺失，需作者补充）"，不写一个"合理"的值。
3. 写基线必须交代基线与是否同预算，否则"优于基线"不成立。

## 自测

```bash
python tests/test_methods.py     # 22 项，全绿
```

覆盖：参数抽取、精确来源行号、日志完整值、科学计数法、标识符尾号去噪、
控制文件排除、正常草稿零误报、错参数与编造数值能被抓、缺口判定、
纯散文诚实返回 partial、草稿不能填材料缺口、空输入诚实失败、契约回抄不改名。

## 目录

```
paper-methods/
├── SKILL.md
├── scripts/
│   ├── params.py      参数抽取 + 来源绑定 + 八项复现检查
│   ├── verify.py      数值 / 引用 比对器
│   └── run_case.py    平台契约入口
└── tests/test_methods.py
```

## 依赖

无第三方依赖（标准库 `re` / `json` / `pathlib`）。
