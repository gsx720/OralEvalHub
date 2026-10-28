package com.oraleval.hub.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.oraleval.hub.common.BizException;
import com.oraleval.hub.common.ErrorCodes;
import com.oraleval.hub.config.AppProperties;
import com.oraleval.hub.domain.EvalOutbox;
import com.oraleval.hub.domain.EvalSession;
import com.oraleval.hub.mapper.EvalOutboxMapper;
import com.oraleval.hub.mapper.EvalSessionMapper;
import com.oraleval.hub.mq.EvalRequestMessage;
import com.oraleval.hub.shard.EvalShardRouter;
import com.oraleval.hub.support.AgentCircuitBreaker;
import com.oraleval.hub.web.dto.EvalSessionWithUserVO;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

import java.time.LocalDateTime;
import java.util.List;
import java.util.UUID;

@Service
public class EvalSessionService {

    private final EvalSessionMapper evalSessionMapper;
    private final EvalOutboxMapper evalOutboxMapper;
    private final QuotaService quotaService;
    private final AppProperties appProperties;
    private final EvalDispatchService evalDispatchService;
    private final AgentCircuitBreaker agentCircuitBreaker;
    private final ObjectMapper objectMapper;

    public EvalSessionService(EvalSessionMapper evalSessionMapper,
                              EvalOutboxMapper evalOutboxMapper,
                              QuotaService quotaService,
                              AppProperties appProperties,
                              EvalDispatchService evalDispatchService,
                              AgentCircuitBreaker agentCircuitBreaker,
                              ObjectMapper objectMapper) {
        this.evalSessionMapper = evalSessionMapper;
        this.evalOutboxMapper = evalOutboxMapper;
        this.quotaService = quotaService;
        this.appProperties = appProperties;
        this.evalDispatchService = evalDispatchService;
        this.agentCircuitBreaker = agentCircuitBreaker;
        this.objectMapper = objectMapper;
    }

    public EvalSession create(Long userId, String topicTitle) {
        String table = EvalShardRouter.tableName(userId);
        LocalDateTime now = LocalDateTime.now();
        EvalSession session = new EvalSession();
        session.setSessionNo("S" + System.currentTimeMillis() + UUID.randomUUID().toString().substring(0, 6));
        session.setUserId(userId);
        session.setTopicTitle(topicTitle == null || topicTitle.isBlank() ? "默认口语主题" : topicTitle);
        session.setStatus("CREATED");
        session.setRetryCount(0);
        session.setCreatedAt(now);
        session.setUpdatedAt(now);
        evalSessionMapper.insert(table, session);
        return session;
    }

    /**
     * 同事务：扣额度 + QUEUED + Outbox；提交后再投递（事务发件箱）。
     */
    @Transactional(rollbackFor = Exception.class)
    public EvalSession submitAndEvaluate(Long userId, Long sessionId, String part1, String part2, String part3) {
        String table = EvalShardRouter.tableName(userId);
        EvalSession session = evalSessionMapper.selectByIdForUser(table, sessionId, userId);
        if (session == null) {
            throw new BizException("会话不存在");
        }
        if ("FINISHED".equals(session.getStatus()) || "QUEUED".equals(session.getStatus())
                || "EVALUATING".equals(session.getStatus())) {
            return session;
        }

        if (agentCircuitBreaker.isOpen()) {
            // 仍允许入队：扣次 + Outbox，由补偿任务消化；对外提示排队
            // （熔断只挡即时 HTTP，不挡入队）
        }

        quotaService.consumeOne(userId);
        LocalDateTime now = LocalDateTime.now();
        session.setPart1Text(part1);
        session.setPart2Text(part2);
        session.setPart3Text(part3);
        session.setStatus("QUEUED");
        session.setRetryCount(session.getRetryCount() == null ? 0 : session.getRetryCount());
        session.setLastError(null);
        session.setUpdatedAt(now);
        evalSessionMapper.updateById(table, session);

        EvalRequestMessage msg = new EvalRequestMessage(
                session.getId(), userId, session.getTopicTitle(), part1, part2, part3);
        EvalOutbox outbox = new EvalOutbox();
        outbox.setSessionId(session.getId());
        outbox.setUserId(userId);
        try {
            outbox.setPayloadJson(objectMapper.writeValueAsString(msg));
        } catch (Exception e) {
            throw new BizException(ErrorCodes.SYSTEM, "构造评分任务失败");
        }
        outbox.setStatus(EvalOutbox.PENDING);
        outbox.setRetryCount(0);
        outbox.setNextRetryAt(now);
        outbox.setCreatedAt(now);
        outbox.setUpdatedAt(now);
        evalOutboxMapper.insert(outbox);

        Long outboxId = outbox.getId();
        runAfterCommit(() -> {
            EvalOutbox box = evalOutboxMapper.selectById(outboxId);
            if (box != null && EvalOutbox.PENDING.equals(box.getStatus())) {
                evalDispatchService.dispatch(box);
            }
        });

        if (agentCircuitBreaker.isOpen()) {
            session.setLastError("评分引擎繁忙，已入队排队处理");
        }
        return session;
    }

    private void runAfterCommit(Runnable action) {
        if (TransactionSynchronizationManager.isSynchronizationActive()) {
            TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
                @Override
                public void afterCommit() {
                    action.run();
                }
            });
        } else {
            action.run();
        }
    }

    public EvalSession detail(Long userId, Long sessionId) {
        String table = EvalShardRouter.tableName(userId);
        EvalSession session = evalSessionMapper.selectByIdForUser(table, sessionId, userId);
        if (session == null) {
            throw new BizException("会话不存在");
        }
        return session;
    }

    public List<EvalSession> listMine(Long userId) {
        return evalSessionMapper.listByUser(EvalShardRouter.tableName(userId), userId);
    }

    public List<EvalSessionWithUserVO> listMineWithUser(Long userId) {
        return evalSessionMapper.listMineWithUser(EvalShardRouter.tableName(userId), userId);
    }
}
