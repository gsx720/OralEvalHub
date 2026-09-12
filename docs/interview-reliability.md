# 面试：超时重试 / 一致性 / 异常降级（OralEval Hub）

## 一条链路

```
提交评分（事务）
  → 扣额度 CAS + 会话 QUEUED + Outbox PENDING
  → afterCommit 投递（Kafka / 本地线程池）
  → EvalWorker 调 Agent（HTTP 超时 + 有限重试）
  → 成功 FINISHED / 可重试回 QUEUED / 耗尽 FAILED+退款
  → 定时任务扫 Outbox 与超时卡单做补偿
```

## 1. 数据一致性：事务发件箱（Outbox）

- **问题**：先发 Kafka 再提交 DB → 可能发了但事务回滚；先提交再发 → 可能提交成功发送失败丢任务。
- **做法**：同事务写 `t_eval_outbox(PENDING)`；提交后再发；失败留 PENDING，由 [`EvalCompensationJob`](../business-service/src/main/java/com/oraleval/hub/job/EvalCompensationJob.java) 重试。
- **与幂等**：Kafka 至少一次 + Redis `done/inflight` + 会话状态机，避免重复扣费/重复终态。

## 2. 重试分类

| 类型 | 例子 | 行为 |
|------|------|------|
| 可重试 | 超时、网络、Agent 5xx、熔断开路 | 回 `QUEUED`，`retry_count++`，**不退款**，指数退避 |
| 不可重试 / 耗尽 | 4xx、超过 `eval-max-retry` | `FAILED` + 退款 |

HTTP：`AgentClient` 连接 3s / 读 120s，最多 2 次。会话级默认最多 3 次。

## 3. 超时扫单

| 状态 | 超时 | 补偿 |
|------|------|------|
| Outbox PENDING | `next_retry_at` | 重发 |
| QUEUED | 120s | 重投或失败退款 |
| EVALUATING | 300s | 同左（防 Worker 假死） |

## 4. 异常与降级

- 错误码：`0` 成功 / `40001` 业务 / `40002` 校验 / `50001` 系统 / `50301` Agent。
- 系统异常对外「系统繁忙」，日志打堆栈。
- **Agent 熔断**：连续失败 ≥5 → 开路 30s；提交仍可入队，提示排队，由补偿消化。
- **Agent 内降级**：Analyzer/Grader/Critic 阶段失败仍尽量出分，`pipeline_meta.stages` 可审计。

## 5. Redis TTL（已有）

套餐 5min、额度 60s、inflight 10min、done 7d、锁带 EX。写库后 DEL；TTL 防漏删。

## 6. Agent（AI 岗话术）

- 编排：Analyzer → 并行 Grader → Critic。
- 入口：`SCORE_SEMAPHORE` + `SCORE_TIMEOUT`；错误体带 `retriable`。
- LLM：`chat_json_with_retry`；结果 `normalize_report`（clamp + 总分一致）。

## 代码索引

- Outbox / 补偿：`EvalOutbox*`、`EvalCompensationJob`、`EvalDispatchService`
- Worker / Client：`EvalWorker`、`AgentClient`、`AgentCircuitBreaker`
- Agent：`app/main.py`、`services/agents/llm_retry.py`、`score_normalize.py`
