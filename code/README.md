# LitMerge

多源文献记录归一化与保守去重系统。输入 Crossref、OpenAlex、arXiv 的真实响应以及 CSV、BibTeX 文件，输出统一记录、合并组、疑似重复组与质量门过滤清单。分析过程只读取本地文件，不访问网络。

## 运行环境

- Python 3.12
- 运行依赖见 `requirements.txt`（FastAPI、Uvicorn、pydantic、httpx、pytest）
- 生成论文另需 `python-docx` 与 `Pillow`，两者只在 `doc/tools/` 的排版脚本中使用，不属于运行依赖

## 快速开始

```powershell
cd "G:\桌面\专项设计\code"
python -m pip install -r requirements.txt

# 命令行：分析内置真实数据集
python -m litmerge demo --out out

# 命令行：分析指定来源目录或文件
python -m litmerge run --input data/raw --out out --similarity 0.85 --year-gap 1

# Web：启动服务后打开 http://127.0.0.1:8000
.\start.ps1
```

`start.ps1` 默认监听 `127.0.0.1:8000`，可用 `-Port` 与 `-Host_` 参数修改；也可直接执行 `python -m uvicorn web.app:app --host 127.0.0.1 --port 8010`。

## 目录

| 路径 | 职责 |
|---|---|
| `litmerge/models.py` | 统一记录与四类判定对象 |
| `litmerge/normalize.py` | 文本、标识符、题名、作者名、年份与完整度归一化 |
| `litmerge/quality.py` | 质量门强规则与弱规则 |
| `litmerge/dedup.py` | 参数、候选对生成、特征、判定与分组 |
| `litmerge/merge.py` | 字段级合并、字段来源与冲突保留 |
| `litmerge/report.py` | JSON、CSV 与 Markdown 输出 |
| `litmerge/pipeline.py` | 质量门、去重、合并与统计的串联 |
| `litmerge/cli.py` | 命令行入口 |
| `litmerge/sources/` | 五类来源适配器与格式识别 |
| `web/` | FastAPI 服务与无构建单页前端 |
| `data/raw/` | 固化的真实上游响应与来源清单 |
| `data/labels.json` | 人工核查标注 |
| `scripts/fetch_dataset.py` | 一次性联网抓取（复现数据集时使用） |
| `scripts/evaluate.py` | 测试、接口冒烟与评估，生成测试报告 |
| `tests/` | 自动化测试 |
| `out/` | 分析与评估输出 |

## 接口

| 方法与路径 | 作用 |
|---|---|
| GET /api/health | 服务状态、版本与缓存结果数 |
| GET /api/datasets | 内置数据集的主题、年份跨度、文件数与构建时间 |
| POST /api/analyze | 执行分析；来源为内置数据集或粘贴文本；参数未知或越界返回 422 |
| GET /api/export/{编号}/{格式} | 导出 json、groups、filtered、merged、markdown；未知编号返回 404 |
| GET / | 前端页面 |

分析请求体示例：

```json
{
  "source": "builtin",
  "parameters": {
    "title_similarity_threshold": 0.85,
    "max_year_gap": 1,
    "identifier_title_floor": 0.3
  }
}
```

## 判定规则

自动合并只发生在两类情形：标识符一致（DOI 相同、arXiv 标识相同或互指）且题名与作者没有明显矛盾；题名完全一致且存在共同作者。其余情形降级为疑似重复并写明原因，包括数字标记冲突、DOI 冲突、年份差超限、缺少作者证据、题名高度相似但不一致、标识符一致但题名差异过大。

组内出现两个及以上不同的出版方 DOI 时，整组降级为疑似重复。

判定为不相关的记录对不写入结果文件，其数量可由候选对数减去合并与疑似记录对数得到。

## 参数

| 参数 | 默认值 | 含义 |
|---|---|---|
| title_similarity_threshold | 0.85 | 题名词项重合度阈值 |
| sequence_ratio_threshold | 0.92 | 题名序列相似度阈值 |
| max_year_gap | 1 | 允许的最大年份差 |
| identifier_title_floor | 0.3 | 标识符一致时题名重合度下限 |
| max_candidate_pairs | 200000 | 候选对上限 |

参数说明：命令行可调 title_similarity_threshold 与 max_year_gap，接口可调 title_similarity_threshold、sequence_ratio_threshold、max_year_gap 与 identifier_title_floor；短题名与高辨识度题名标志、候选对上限为代码层参数。阻塞阶段另有两个实现常量：共享词项数下限为 2，单个词项出现次数上限为 200。

## 输出文件

| 文件 | 内容 |
|---|---|
| `result.json` | 完整结果：记录、过滤决定、合并与疑似记录对判定、分组、合并记录、统计与参数；判定为不相关的记录对只统计数量 |
| `groups.csv` | 合并组与疑似重复组 |
| `filtered.csv` | 质量门过滤记录与原因 |
| `merged.csv` | 统一记录 |
| `report.md` | Markdown 报告 |
| `evaluation.json` | 评估脚本产出的全部指标 |

## 离线复现与测试

```powershell
python -m pytest -q
python scripts/evaluate.py
```

`evaluate.py` 在离线条件下重跑测试、接口冒烟、默认参数分析、人工核查对照、消融实验、参数敏感性与规则边界演示，并重写 `../doc/05_测试报告.md`。记录编号、组号与合并编号均由输入内容派生，重复运行得到相同结果。

## 数据来源与许可

内置数据来自 Crossref、OpenAlex 与 arXiv 的公开接口，一次性抓取后固化在 `data/raw/`，来源清单记录每个文件的校验值与失败请求。重新抓取需要联网，且不保证得到相同内容。
