# 面试：事务 / 分表 / 联合查询（结合 OralEval Hub）

## 1. 事务（业务落地）

| 场景 | 代码 | 要点 |
|------|------|------|
| 注册 | `AuthService.register` | 用户 + 额度账户同事务，`rollbackFor = Exception.class` |
| 下单入账 | `OrderService.createAndPay` | `READ_COMMITTED`；插 `t_order` + `balance = balance + n`；幂等键 + 锁 |
| 提交评分 | `EvalSessionService.submitAndEvaluate` | 同事务：CAS 扣次 + 会话置 `QUEUED`；**提交后**再投递 Kafka/线程池 |
| 扣/退次 | `QuotaService` | 乐观锁 `version` + CAS SQL，防超卖 |

### CAS 扣次（防超卖话术）

```sql
UPDATE t_quota_account
SET balance = balance - 1, version = version + 1
WHERE user_id = ? AND balance >= 1 AND version = ?
```

影响行数 ≠ 1 → 并发冲突或余额不足。分布式锁缩小冲突窗口，**最终以 DB 条件更新为准**。

### 为何 afterCommit 再发消息

若事务未提交就发 Kafka，消费者可能读到旧状态。本项目用 `TransactionSynchronization.afterCommit` 再 `publish` / `evalExecutor.execute`。

## 2. 分表（评分会话）

**为什么分：** `t_eval_session` 含长文本与报告 JSON，随用户测评次数线性增长，是最适合水平拆分的表。

| 项 | 本项目 |
|----|--------|
| 策略 | 同库应用层分表（非 ShardingSphere，便于 H2/local） |
| 分片键 | `user_id` |
| 物理表 | `t_eval_session_0` / `t_eval_session_1`（`user_id % 2`） |
| 路由 | `EvalShardRouter.tableName(userId)` |
| 访问约束 | **必须带 userId**；按 id 查询也要 `id + user_id` |

生产可换 ShardingSphere-JDBC，算法与「禁止无分片键全表扫」不变。

### 分库怎么讲

演示是**分表**。真分库可把「账户域」（user/order/quota）与「评测域」（session）拆到不同库；跨库不用本地事务硬 JOIN，用最终一致或应用层组装。

## 3. 联合查询

| 接口 | SQL | 业务 |
|------|-----|------|
| `GET /api/orders/mine` | `t_order o JOIN t_package p` | 订单带套餐名 |
| `GET /api/dashboard/me` | 余额 + 上述订单 JOIN + 会话 JOIN | 首页看板 |
| `GET /api/sessions/joined` | `t_eval_session_x s JOIN t_user u` | **分片内** JOIN 维表 |

### 分片内 JOIN vs 跨分片 JOIN

- **允许**：已路由到 `t_eval_session_0`，再 `JOIN t_user`（维表未分片）。
- **禁止**：`UNION` 两片再跟用户乱 JOIN 做全局报表；跨用户统计应扫双表汇总或进数仓/ES。

## 4. 与锁、幂等的关系

- 下单：`uk_user_idempotent` + Redis/本地锁 + 事务 → 面试可讲「幂等三板斧」。
- 扣次：锁 + CAS → 锁降并发，CAS 保正确。
- 分表索引：`idx_user_created`、`idx_user_status` 支撑「我的会话」列表。

## 5. 相关代码索引

- 路由：`com.oraleval.hub.shard.EvalShardRouter`
- Mapper XML：`classpath:/mapper/EvalSessionMapper.xml`、`OrderRecordMapper.xml`
- CAS：`QuotaAccountMapper.casConsumeOne` / `casRefundOne`
- 文档姊妹篇：[`interview-concurrency.md`](interview-concurrency.md)（线程池 / JVM / GC）
