# 面试：线程池 / JVM / GC（结合 OralEval Hub）

## 业务场景一句话

用户提交口语答案后，中台要调 Python Multi-Agent 做评分（HTTP、秒级～数十秒）。这是**长耗时 IO**，不能堵在 Tomcat 或 Kafka 消费线程里。

## 调用链

```
HTTP 提交 → Tomcat（短请求：扣额度、写 QUEUED）
         ├─ eval-async=true  → Kafka 生产 → Listener 反序列化 → evalExecutor → Agent
         └─ eval-async=false → 直接 evalExecutor → Agent
Agent 侧：asyncio.Semaphore(MAX_CONCURRENT_SCORING=10) 限流
```

入口线程尽快返回；真正调 Agent 的工作落在命名线程池 `eval-`。

## 自定义线程池参数（`app.eval-pool`）

| 参数 | 默认 | 业务含义 | 调大 / 调小 |
|------|------|----------|-------------|
| corePoolSize | 4 | 常态并发评分线程 | 太小：排队变长；太大：空闲占线程 |
| maxPoolSize | 8 | 峰值并发（应 ≤ Agent Semaphore 10） | 过大：压垮 Agent / 拖垮下游；过小：高峰排队或触发拒绝 |
| queueCapacity | 100 | 排队缓冲（会话状态多为 QUEUED） | 过大：内存与延迟上升；过小：易触发拒绝策略 |
| keepAliveSeconds | 60 | 非核心线程空闲回收 | 影响峰值回落速度 |
| threadNamePrefix | `eval-` | jstack / 日志定位 | — |
| RejectedExecutionHandler | CallerRunsPolicy | 队列满时调用方线程执行，形成背压 | AbortPolicy 需业务 FAILED+退款，本项目选背压不丢任务 |

对应代码：`EvalExecutorConfig`、`EvalWorker`、`EvalEventListener`、`EvalSessionService`。

## 配套池（整机资源预算）

| 组件 | 配置 | 为何这样配 |
|------|------|------------|
| Tomcat | max 50 / min-spare 5 | 只做登录、下单、提交、查详情；评分 IO 不占它 |
| HikariCP | maximum-pool-size 20 | 约覆盖 Tomcat 写库 + eval 并发写库，避免连接不够 |
| Kafka listener.concurrency | 2 | 多分区并行拉取；重活仍在 evalExecutor |

面试可讲：**池与池要对齐**——Java `maxPoolSize` ≤ Agent 并发上限；DB 连接 ≥（HTTP 并发写 + 评分写）量级。

## JVM（JDK 17）与 GC

Docker 默认：

```text
-Xms256m -Xmx512m
-XX:+UseG1GC -XX:MaxGCPauseMillis=200
-XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/tmp
-Xlog:gc*:file=/tmp/gc.log:time,uptime,level,tags
```

话术锚点：

1. **堆不大**：中台主要是转发与 JSON，不是大缓存；256～512m 够演示，线上按 QPS/报告体积再调。
2. **G1**：JDK17 服务端常用；中台更关心停顿（用户查报告/列表），用 `MaxGCPauseMillis` 表达目标，而不是 Parallel 堆吞吐。
3. **对象生命周期**：`RestClient` 响应、`JsonNode`、报告字符串多为短期对象 → Young GC 为主；会话持久化在 MySQL，不长期占堆。
4. **故障排查**：队列堆积或单份报告异常大可能导致堆涨 → OOM dump + GC 日志定位。

## 和「七大参数」对照（面试速记）

`ThreadPoolExecutor(core, max, keepAlive, unit, workQueue, threadFactory, handler)`  
本项目通过 `ThreadPoolTaskExecutor` 暴露前五项 + 拒绝策略；threadFactory 由 `threadNamePrefix` 体现。

## 不要踩的坑

- 在 `@KafkaListener` 线程里直接调 Agent → 消费 lag 飙升（改造前现状）。
- 线程池 max 远大于 Agent Semaphore → Java 侧“看起来并发很高”，实际全堵在 HTTP 等待上，浪费线程与连接。
- 只调大 Tomcat threads 却同步评测 → 连接打满、接口假死；应分离短请求池与评分池。
