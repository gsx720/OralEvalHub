# OralEval Hub 项目经验全景（Java 中台 + Python Agent）

## 一、业务背景

口语考试/培训里，评分长期靠人工：慢、贵、尺度不统一；机构还要卖测评次数、管用户额度、记录每次测评会话与报告。若只做「调一下大模型出分」，缺少账号、套餐、扣次、异步履约和失败回收，很难形成可演示的商业闭环。

本项目定位是**智能口语评测中台**：用软件把「卖次数 → 提交答卷 → 自动评分 → 出分维报告」串成完整产品链路，而不是单点 Demo。

---

## 二、要解决什么问题

| 问题 | 项目怎么对上 |
|------|----------------|
| 人工评分慢、贵、尺度不一 | Python 多 Agent 按 Rubric/Prompt 自动出 A/B1/B2/C 分维报告 |
| 要卖测评、管额度，防超卖/重复扣 | 套餐下单入账 + CAS 扣次/退次 + 下单幂等 |
| 评分是长耗时 IO，不能堵在用户请求里 | HTTP 只负责扣次入队；Kafka/线程池异步调 Agent |
| 扣了次却没出结果 / 发了消息事务却回滚 | 同事务 Outbox；提交后再投递；补偿任务扫卡单 |
| Agent/LLM 抖动拖垮主站 | 超时重试分类、熔断、Agent 内阶段降级 |
| 会话文本/报告变大，查询要可扩展 | 评分会话按 `user_id` 应用层分表 |
| 要能演示、好讲清架构 | Gateway + 业务 + Agent + Vue；Docker Compose 一键起 |

**一句话：** 解决「口语自动评分」在工程上如何变成**可履约、可异步、可降级、可演示**的中台，而不只是一次 LLM 调用。

---

## 三、整体架构与用户闭环

```
Vue Web → Spring Cloud Gateway → business-service (Java)
                                      ├─ MySQL（用户/订单/额度/会话分表/Outbox）
                                      ├─ Redis（锁、缓存、消费幂等）
                                      ├─ Kafka（评测请求异步队列，可关则走本地线程池）
                                      └─ HTTP → agent-service (Python FastAPI)
                                                  Analyzer → 并行 Graders → Critic
```

**演示路径：** 注册/登录 → 买套餐加额度 → 创建/提交三部分口语转写 → 状态 `QUEUED → EVALUATING → FINISHED` → 看分维报告。

失败路径：可重试则回 `QUEUED`；不可重试或重试耗尽 → `FAILED` + 退次。

| 模块 | 职责 |
|------|------|
| `gateway-service` | 统一入口与路由 |
| `business-service` | 账号、订单、额度、会话、MQ、调 Agent、补偿 |
| `agent-service` | 多 Agent 评分引擎 |
| `web` | 登录、首页看板、提交测评、看报告 |

---

## 四、Java 后端（业务中台）细节

### 4.1 账号与鉴权

- 注册时同事务创建用户 + 额度账户。
- JWT + 拦截器做登录态；Gateway 把请求转到业务服务。

### 4.2 套餐订单与额度

- **下单**：幂等键 + 分布式锁缩小并发窗口；事务内写订单并给余额入账（演示级「支付」）。
- **扣次/退次**：`QuotaService` 用乐观锁 `version` + CAS SQL（`balance >= 1`），影响行数 ≠ 1 则失败，从根上防超卖。
- 锁降冲突、CAS 保正确——面试常讲的组合拳。

### 4.3 测评会话状态机

典型状态：`CREATED` → `QUEUED` → `EVALUATING` → `FINISHED` / `FAILED`。

提交时同事务：CAS 扣 1 次 + 会话置 `QUEUED` + 写 Outbox `PENDING`；**事务提交后**再投递 Kafka 或丢进评分线程池（`afterCommit`），避免「消息已发、库未提交」或消费者读到旧状态。

重复提交已在途/已完成的会话直接幂等返回，避免重复扣费。

### 4.4 数据库：事务、分表、联合查询

- **事务场景**：注册、下单入账、提交评分（扣次 + 会话 + Outbox）。隔离级别下单侧常用 `READ_COMMITTED`。
- **分表**：`t_eval_session_0/1`，`user_id % 2`；`EvalShardRouter` 路由。必须带 `userId` 访问；按 id 查也要 `id + user_id`。选会话表分表是因为长文本/报告 JSON 随测评量涨。
- **联合查询**：订单 JOIN 套餐；看板余额 + 订单 + 会话；分片内会话 JOIN 用户维表。跨分片全局乱 JOIN 不做，统计应双表汇总或进分析层。

### 4.5 Redis

- **锁**：`SET key token NX EX` + Lua 校验 token 再删，防误删别人的锁。粒度如 `order:lock:{userId}:{idempotentKey}`、`quota:lock:{userId}`。
- **Cache-Aside**：套餐列表、用户额度；写库后 DEL；TTL（套餐约 5min、额度约 60s）防漏删脏缓存。
- **消费幂等**：`done`（成功，TTL 较长）与 `inflight`（处理中 NX）；配合会话状态，扛 Kafka 至少一次重投。

### 4.6 Kafka 与线程池

- Topic：`eval.requests`；生产 `acks=all` + 幂等生产者；分区键 `userId`（同用户有序、异用户可并行）。
- 消费：手动 ack；Listener 只做反序列化/幂等/丢线程池，**立刻 ack**，长 IO 不堵分区（靠重投 + 幂等 + 状态补偿兜底）。
- **`evalExecutor`**：核心/最大线程、队列、`CallerRunsPolicy` 背压；评分不占满 Tomcat。池大小与 Agent 并发上限、Hikari 连接数要对齐。
- `eval-async=false` 时可本地线程池直调，便于无 Kafka 环境。

### 4.7 Outbox、Worker、补偿、熔断

- **Outbox**：同事务落库；发送失败留 `PENDING`，定时扫 `next_retry_at` 重发。
- **EvalWorker + AgentClient**：HTTP 调 Python；连接/读超时；有限次重试。
  - 可重试（超时、5xx、熔断开路等）→ 回 `QUEUED`，`retry_count++`，**不退款**。
  - 不可重试或超过会话最大重试 → `FAILED` + 退次。
- **EvalCompensationJob**：扫超时 `QUEUED`/`EVALUATING` 与未发送 Outbox，防 Worker 假死、消息丢失导致「扣了次没下文」。
- **AgentCircuitBreaker**：连续失败达阈值开路一段时间；提交仍可入队，由补偿消化，避免同步打爆。
- 错误码分层：业务/校验/系统/Agent；系统异常对外「繁忙」，细节打日志。

### 4.8 并发与 JVM（和业务绑在一起的点）

- Tomcat 短请求；评分在 `eval-*` 池；Agent 侧还有 Semaphore。
- Docker 演示堆不大、G1、关心停顿；报告 JSON 多为短生命周期对象。

---

## 五、Python Agent（评分引擎）细节

### 5.1 定位与接口

- FastAPI + Uvicorn；Java `POST /api/v1/evaluate` 传入三部分转写（及可选参数）。
- 返回结构化分维报告 + `pipeline_meta`（各阶段成败、耗时，便于审计）。
- 错误体带 `retriable`，与中台「退款 vs 重试」对齐：400 不可重试；504/503/500 等可重试。

### 5.2 多 Agent 流水线

```
Analyzer（只抽证据、不打分）
    → 4 个 Grader 并行（维度 A / B1 / B2 / C，按 Rubric）
    → Critic（跨维终审、校验修正）
```

编排在 `services/evaluation_pipeline.py`；Prompt 与 Rubric 外置（如 `prompts/agents/*.md` + rubric 服务），便于改评分标准而不改编排骨架。

### 5.3 LLM 工程化

- 多模型适配层：OpenAI / Qwen / DeepSeek / Claude / Gemini 等；`AGENT_MOCK=1` 本地 Mock，无 Key 也能跑通联调。
- `chat_json_with_retry`：JSON 鲁棒解析 + 指数退避有限重试。
- `normalize_report`：分数 clamp、总分与分维一致性校验。
- 支持语言指令（中/英）、课程 level 等校准尺度（有则用）。

### 5.4 稳定性与降级

- 入口：`asyncio.Semaphore` 限制并发；整体超时 + Analyzer/Graders/Critic **分阶段超时**。
- 阶段降级：Analyzer 失败 → Grader 直读原文；单维 Grader 失败 → 中位/兜底分；Critic 失败 → 透传初评。目标是「尽量给出可用报告」，而不是整请求直接 500。
- `X-Request-Id` 贯穿日志，方便和 Java 侧会话对账。

### 5.5 和 Java 的协作关系

Java 负责**钱和履约状态**（扣次、会话、退款、重试预算）；Agent 负责**评分质量与阶段韧性**。二者用 HTTP 契约 + 可重试语义解耦，中间用 Kafka/线程池吸收长耗时。

---

## 六、前端与交付

- Vue3：登录、首页（额度/订单/会话看板）、提交三部分文本、轮询/查看报告。
- Docker Compose：网关、业务、Agent、依赖中间件、前端一键起；另有 cloud 相关编排文件。
- 演示账号等见仓库根目录 `README.md`；Agent 可单独 `uvicorn` 本地起。

---

## 七、刻意没做成「完整商业产品」的部分（心里有数）

- 不是真实支付清算/发票；套餐入账偏演示。
- 输入是**转写文本**，不是完整 ASR 录音链路（可讲「ASR 可前置接入」）。
- 分表是同库应用层路由，不是 ShardingSphere/海量分库生产平台。
- 无 Dubbo/Nacos 全家桶：Agent 是 Python，服务间 HTTP 更合适；个人项目静态路由够用。
- 未宣称线上 QPS/准确率；价值在**闭环架构与可靠性设计**，可用 Docker 演示。

---

## 八、用一条链路串起来（讲故事用）

用户买套餐 → 余额增加 → 提交口语三部分文本 → **同事务** CAS 扣 1 次、会话 `QUEUED`、Outbox 落库 → 提交后 Kafka/线程池异步 → Worker 调 FastAPI → Analyzer 抽证据 → 四维 Grader 并行 → Critic 终审 → 报告写回 `FINISHED`；中途超时/5xx 则按策略重试或最终 `FAILED` 退次；Outbox 与超时扫单保证「扣了次不会石沉大海」；Agent 内部阶段失败仍尽量降级出分。

---

## 相关文档

- [面试：线程池 / JVM / GC](interview-concurrency.md)
- [面试：事务 / 分表 / 联合查询](interview-database.md)
- [面试：Redis / Kafka](interview-middleware.md)
- [面试：超时重试 / 一致性 / 异常降级](interview-reliability.md)
