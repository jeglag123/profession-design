# 去重分析报告：dataset

## 1. 概览

| 指标 | 数值 |
|---|---:|
| 输入记录 | 138 |
| 质量门保留 | 134 |
| 质量门过滤 | 4 |
| 合并组 | 43 |
| 疑似重复组 | 1 |
| 输出记录 | 81 |
| 记录压缩比 | 0.3955 |

## 2. 来源分布

| 来源 | 记录数 |
|---|---:|
| arxiv | 27 |
| crossref | 61 |
| openalex | 50 |

## 3. 质量门过滤原因

| 原因 | 次数 |
|---|---:|
| front_matter | 2 |
| non_research_type | 2 |

## 4. 去重规则命中

| 规则 | 次数 |
|---|---:|
| arxiv_exact | 14 |
| conflicting_doi | 4 |
| doi_exact | 47 |
| title_year_author | 2 |
| year_gap | 1 |

## 5. 合并组明细

| 组号 | 规则 | 成员数 | 题名 |
|---|---|---:|---|
| G-1d5d2fafa3 | arxiv_exact | 3 | Genes in Intelligent Agents |
| G-b61f88f231 | doi_exact | 4 | RS-Agent: Automating Remote Sensing Tasks through Intelligent Agent |
| G-8c93901528 | arxiv_exact;doi_exact | 3 | Exploring Large Language Model based Intelligent Agents: Definitions, Methods, and Prospects |
| G-5afb94a2b2 | arxiv_exact | 3 | Scaling Intelligent Agents in Combat Simulations for Wargaming |
| G-3930182fcc | arxiv_exact | 3 | SmartPlay: A Benchmark for LLMs as Intelligent Agents |
| G-d36a371ece | arxiv_exact;doi_exact;title_year_author | 4 | Intelligent Agents for Auction-based Federated Learning: A Survey |
| G-78f34a81b1 | arxiv_exact;doi_exact | 3 | Intelligent Virtual Assistants with LLM-based Process Automation |
| G-fa1006f63c | doi_exact | 2 | Task Automation Intelligent Agents: A Review |
| G-bf0e6ebb75 | doi_exact | 2 | Artificial Intelligent Agent Architecture and Clinical Decision-Making in the Healthcare Sector |
| G-1687a55e86 | doi_exact | 2 | Digital optics and optical intelligent agent |
| G-85455cea84 | doi_exact | 2 | Intelligent Agent for Roadway Data Analysis |
| G-4cb5d07384 | doi_exact | 2 | Testbed For Intelligent Agent: A survey |
| G-6b0752468d | doi_exact | 2 | Intelligent Agents and Supertools |
| G-a37d01f68c | doi_exact | 2 | Intelligent Agents for Diffused Cyber-Physical Museums |
| G-b1b3ff87d0 | doi_exact | 2 | Learngene: Inheritable "genes" in intelligent agents |
| G-d8abe37d2f | doi_exact | 2 | Continual Lifelong Learning for Intelligent Agents |
| G-17cfc36de0 | doi_exact | 2 | Intelligent Agents |
| G-f51176042a | doi_exact | 2 | Human trust and intention to use intelligent agents: the impact of intelligent agents' ability to understand human intentions and emotions |
| G-27209a86a9 | doi_exact | 2 | Intelligent Agents in Education as the New Frontier of Intelligent Computing |
| G-d1c95a9d6d | doi_exact | 2 | Explainability increases trust resilience in intelligent agents |
| G-b39a69c5a6 | doi_exact | 2 | Artificial Intelligent Agent |
| G-ceb18bdaa1 | doi_exact | 2 | Intelligent agents |
| G-17de462ff8 | doi_exact | 2 | Descartes' Intelligent Agent |
| G-735d4d478f | doi_exact | 2 | INTRODUCTION OF INTELLIGENT AGENTS |
| G-1ab5b7b741 | doi_exact | 2 | Intelligent Agents for Crowdsourced Software Engineering : A Survey |
| G-2a0a8202b8 | doi_exact | 2 | The Rise of Intelligent Agents |
| G-896d97189c | doi_exact | 2 | AI-BASED INTELLIGENT AGENT |
| G-8f219b95ca | doi_exact | 2 | Intelligent Agent and Multi-agent Systems in Augmented Reality |
| G-ba206e5303 | doi_exact | 3 | Anatomy of an Intelligent Agent |
| G-1485f51a6d | doi_exact | 2 | Legal adaptation of artificial intelligent agent |
| G-f30c027461 | doi_exact | 2 | Intelligent agent for underground engineering |
| G-f9808ef811 | doi_exact | 2 | Intelligent agents in educational technologies |
| G-a35ce4e7fa | doi_exact | 2 | A Mathematical Theory of Knowledge for Intelligent Agents |
| G-40dedd2886 | doi_exact | 2 | Intelligent Agents in Co-Evolving Knowledge Networks |
| G-cff02a54fe | doi_exact | 2 | An intelligent agent for E-government call center |
| G-99c3de49a4 | doi_exact | 2 | Prediction of Emotional Empathy in Intelligent Agents to Facilitate Precise Social Interaction |
| G-fef7d47c1e | doi_exact | 2 | Intelligent Agents in Digital Personality |
| G-3114b13c67 | doi_exact | 2 | Narrative Memory based Intelligent Agents |
| G-0ca8cd74e0 | doi_exact | 2 | RDguru: A Conversational Intelligent Agent for Rare Diseases |
| G-b650b5ee66 | doi_exact | 2 | Modeling adoption of intelligent agents in medical imaging |
| G-dcc4c10edf | doi_exact | 2 | Disaster Assistance Intelligent Agent |
| G-b808c561d4 | doi_exact | 2 | An intelligent agent-based architecture for resilient digital twins in manufacturing |
| G-1a1df52a39 | doi_exact | 2 | Large Language Models and Intelligent Agents in Education |

## 6. 疑似重复组

| 组号 | 规则 | 成员数 | 说明 |
|---|---|---:|---|
| S-17cfc36de0 | conflicting_doi | 4 | 存在不同 DOI，需要人工确认是否为同一文献的不同版本 |

## 7. 参数

```json
{
  "title_similarity_threshold": 0.85,
  "sequence_ratio_threshold": 0.92,
  "max_year_gap": 1,
  "short_title_tokens": 3,
  "short_title_chars": 20,
  "distinctive_tokens": 6,
  "distinctive_chars": 40,
  "identifier_title_floor": 0.3,
  "max_candidate_pairs": 200000
}
```
