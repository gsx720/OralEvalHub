# 面试：Redis / Kafka（结合 OralEval Hub）

## 总览

| 中间件 | 业务用途 | 本项目落点 |
|--------|----------|------------|
| Redis 锁 | 下单幂等窗口、扣次缩小并发 | `SimpleLockService` SET NX EX + Lua 校验 token 解锁 |
| Redis 缓存 | 套餐列表、用户额度 | Cache-Aside；写库后 DEL |
| Redis 幂等 | Kafka 重复投递不重复评分 | `oraleval:eval:done/inflight:{sessionId}` |
| Kafka | 评分长 IO 异步解耦 | `eval.requests`；生产 acks=all；消费手动 ack + 幂等 |

## Redis

### 1. 分布式锁（防误删）

```
加锁: SET key token NX EX ttl
解锁: Lua — GET==token 才 DEL
```

- **为什么要 token**：业务超时锁过期后，别的线程拿到新锁；旧线程 `DEL` 会误删新人的锁。
- **粒度**：`order:lock:{userId}:{idempotentKey}`、`quota:lock:{userId}`。
- **和 CAS**：锁降并发，DB `version`/`balance>=1` 保正确。

### 2. Cache-Aside

| Key | TTL | 读 | 写 |
|-----|-----|----|----|
| `oraleval:pkg:enabled` | 5min | 未命中查 DB 回填 | 套餐变更时 evict（演示以读为主） |
| `oraleval:quota:{userId}` | 60s | 未命中查 DB | 入账/扣次/退次后 **先 DB 再 DEL** |

面试点：旁路缓存、脏数据靠删除而非更新；穿透（空值/短 TTL）、雪崩（TTL 错开，本项目套餐单一 key 可接受）。

### 3. 消费幂等

- `done`：评分成功，TTL 7 天，再投递直接跳过。
- `inflight`：处理中 NX，防并发双消费；失败清 inflight 允许重试。
- 无 Redis（local）：依赖会话状态 `FINISHED` / `QUEUED`。

## Kafka

### 1. 投递语义

- Broker 侧：生产者 `acks=all` + `enable.idempotence=true` → 单会话内避免重复写入日志（网络重试）。
- 消费侧：**至少一次**（手动 ack 前崩溃会重投）→ 必须业务幂等（Redis + 状态机）。

### 2. 分区键 = userId

同一用户的评分消息进同一分区，分区内有序；不同用户可并行。Key 决定分区是高频考点。

### 3. Ack 策略取舍（必讲）

| 策略 | 优点 | 缺点 |
|------|------|------|
| 先业务后 ack | 不易丢 | 长 IO 占分区，lag 高 |
| **本项目：投线程池后立即 ack** | 消费快、lag 可控 | 进程崩溃可能丢未完成任务 → 靠重投 + 幂等 / 状态补偿 |

配合：`enable-auto-commit=false`，`ack-mode=manual_immediate`；`DefaultErrorHandler` FixedBackOff(1s, 2) 有限重试。

### 4. concurrency 与分区

`listener.concurrency=2`：并发度 **不超过分区数** 才有意义；真正调 Agent 在 `evalExecutor`，与消费线程分离。

## 和线程池 / 事务的衔接

1. 事务提交后 `afterCommit` 再 `KafkaTemplate.send(...).get()`，发送失败走退款。
2. Listener 只反序列化 + 幂等 + 丢池 + ack。
3. Worker 调 Agent，成功 `markDone`，失败清 inflight 并退额度。

## 代码索引

- 锁：`support/SimpleLockService`
- 缓存：`cache/PackageCacheService`、`cache/QuotaCacheService`
- 幂等：`cache/EvalIdempotentService`
- 生产/消费：`mq/EvalEventPublisher`、`mq/EvalEventListener`
- 错误处理：`config/KafkaConsumerConfig`
