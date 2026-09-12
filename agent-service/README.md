# Agent Service（Python 多 Agent 评分引擎）

## 它是干什么的

接收口语三部分转写文本，跑完整评分流水线后返回 JSON 报告：

```
Analyzer（抽证据）→ 4 个 Grader 并行（A/B1/B2/C）→ Critic（终审校验）
```

失败降级：Analyzer 失败 → Grader 直读文本；单维 Grader 失败 → 中位兜底分；Critic 失败 → 透传初评。  
入口层：并发信号量 + 整体/分阶段超时；LLM JSON 鲁棒解析 + 最多 3 次指数退避；语言指令（中/英）；分数 clamp / 总分一致性校验；`X-Request-Id` 贯穿日志。

Java `business-service` 通过 HTTP 调用：`POST /api/v1/evaluate`。

错误约定（供中台重试）：

| HTTP | body.retriable | 含义 |
|------|----------------|------|
| 400 | false | 参数非法 |
| 504 | true | 整体超时 |
| 503/500 | true | 过载或上游失败 |

## 技术栈

- FastAPI / Uvicorn
- 多模型：OpenAI / Qwen / DeepSeek / Claude / Gemini（可 mock）
- Prompt + Rubric JSON
- 唯一流水线：`services.evaluation_pipeline`（不要用已废弃的 `app.pipeline`）

## 怎么启动

```bash
cd agent-service
py -3 -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

set AGENT_MOCK=1
set PYTHONPATH=%CD%
uvicorn app.main:app --reload --port 8090
```

环境变量：

| 变量 | 默认 | 说明 |
|------|------|------|
| `AGENT_MOCK` | 1 | 1=本地 Mock，不需 Key |
| `SCORE_TIMEOUT_SECONDS` | 600 | 单次评分总超时 |
| `MAX_CONCURRENT_SCORING` | 10 | 入口并发上限 |
| `LLM_API_KEY` / `LLM_PROVIDER` / `LLM_MODEL` | — | 真模型时使用 |

## 真实 LLM

```
AGENT_MOCK=0
LLM_API_KEY=sk-xxx
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
```

## 和 Java 的关系

1. 用户提交测评 → Java 扣额度、写 `QUEUED` + Outbox  
2. Kafka / 线程池 → `EvalWorker` HTTP 调本服务（超时+重试）  
3. 返回报告（含 `pipeline_meta`）写入会话；失败可重试或退款  
