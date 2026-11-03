package com.oraleval.hub.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.oraleval.hub.cache.EvalIdempotentService;
import com.oraleval.hub.client.AgentClient;
import com.oraleval.hub.common.AgentInvokeException;
import com.oraleval.hub.config.AppProperties;
import com.oraleval.hub.domain.EvalOutbox;
import com.oraleval.hub.domain.EvalSession;
import com.oraleval.hub.mapper.EvalOutboxMapper;
import com.oraleval.hub.mapper.EvalSessionMapper;
import com.oraleval.hub.shard.EvalShardRouter;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.time.LocalDateTime;

/**
 * 在 evalExecutor 线程中执行：EVALUATING → 调 Agent → FINISHED / 可重试回队 / FAILED。
 * 终态写入使用 CAS（期望状态），避免与超时补偿并发写坏。
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class EvalWorker {

    private final EvalSessionMapper evalSessionMapper;
    private final EvalOutboxMapper evalOutboxMapper;
    private final AgentClient agentClient;
    private final QuotaService quotaService;
    private final EvalIdempotentService evalIdempotentService;
    private final AppProperties appProperties;
    private final ObjectMapper objectMapper;

    public void process(Long sessionId, Long userId, String topicTitle,
                        String part1, String part2, String part3) {
        String table = EvalShardRouter.tableName(userId);
        try {
            if (evalIdempotentService.shouldSkip(sessionId)) {
                return;
            }
            EvalSession session = evalSessionMapper.selectByIdForUser(table, sessionId, userId);
            if (session == null) {
                log.warn("eval worker: session missing id={} userId={} table={}", sessionId, userId, table);
                evalIdempotentService.clearInflight(sessionId);
                return;
            }
            if ("FINISHED".equals(session.getStatus())) {
                evalIdempotentService.markDone(sessionId);
                markOutboxDone(sessionId);
                return;
            }
            if ("FAILED".equals(session.getStatus())) {
                evalIdempotentService.clearInflight(sessionId);
                return;
            }

            String fromStatus = session.getStatus();
            session.setStatus("EVALUATING");
            session.setUpdatedAt(LocalDateTime.now());
            int claimed = evalSessionMapper.updateByIdIfStatus(table, session, fromStatus);
            if (claimed != 1) {
                log.info("eval worker skip claim sessionId={} fromStatus={}", sessionId, fromStatus);
                evalIdempotentService.clearInflight(sessionId);
                return;
            }

            String rid = "s" + sessionId + "-" + (session.getRetryCount() == null ? 0 : session.getRetryCount());
            JsonNode report = agentClient.evaluate(part1, part2, part3, topicTitle, rid);
            session.setReportJson(objectMapper.writeValueAsString(report));
            if (report.has("overall_score")) {
                session.setOverallScore(report.get("overall_score").asInt());
            }
            session.setStatus("FINISHED");
            session.setLastError(null);
            session.setFinishedAt(LocalDateTime.now());
            session.setUpdatedAt(LocalDateTime.now());
            int finished = evalSessionMapper.updateByIdIfStatus(table, session, "EVALUATING");
            if (finished != 1) {
                log.warn("eval worker finish aborted (status changed) sessionId={}", sessionId);
                evalIdempotentService.clearInflight(sessionId);
                return;
            }
            evalIdempotentService.markDone(sessionId);
            markOutboxDone(sessionId);
            log.info("eval finished sessionId={} score={} table={} thread={}",
                    sessionId, session.getOverallScore(), table, Thread.currentThread().getName());
        } catch (Exception e) {
            boolean retriable = e instanceof AgentInvokeException aie && aie.isRetriable();
            log.error("eval failed sessionId={} retriable={} err={}", sessionId, retriable, e.getMessage());
            handleFailure(table, sessionId, userId, e.getMessage(), retriable);
        }
    }

    private void handleFailure(String table, Long sessionId, Long userId, String err, boolean retriable) {
        evalIdempotentService.clearInflight(sessionId);
        if (sessionId == null || userId == null) {
            return;
        }
        EvalSession session = evalSessionMapper.selectByIdForUser(table, sessionId, userId);
        if (session == null || "FINISHED".equals(session.getStatus()) || "FAILED".equals(session.getStatus())) {
            return;
        }
        int retries = session.getRetryCount() == null ? 0 : session.getRetryCount();
        String truncated = truncate(err);
        String expected = session.getStatus();
        if (retriable && retries < appProperties.getEvalMaxRetry()) {
            session.setStatus("QUEUED");
            session.setRetryCount(retries + 1);
            session.setLastError(truncated);
            session.setUpdatedAt(LocalDateTime.now());
            if (evalSessionMapper.updateByIdIfStatus(table, session, expected) != 1) {
                return;
            }
            scheduleOutboxRetry(sessionId, retries + 1, truncated);
            log.info("eval requeued sessionId={} retry={}", sessionId, retries + 1);
            return;
        }
        session.setStatus("FAILED");
        session.setLastError(truncated);
        session.setUpdatedAt(LocalDateTime.now());
        if (evalSessionMapper.updateByIdIfStatus(table, session, expected) != 1) {
            return;
        }
        markOutboxDead(sessionId, truncated);
        try {
            quotaService.refundOne(userId);
        } catch (Exception ignored) {
            // ignore refund race
        }
    }

    private void markOutboxDone(Long sessionId) {
        EvalOutbox box = evalOutboxMapper.selectLatestBySessionId(sessionId);
        if (box != null) {
            evalOutboxMapper.updateStatus(box.getId(), EvalOutbox.DONE, null);
        }
    }

    private void markOutboxDead(Long sessionId, String err) {
        EvalOutbox box = evalOutboxMapper.selectLatestBySessionId(sessionId);
        if (box != null) {
            evalOutboxMapper.updateStatus(box.getId(), EvalOutbox.DEAD, err);
        }
    }

    private void scheduleOutboxRetry(Long sessionId, int retryCount, String err) {
        EvalOutbox box = evalOutboxMapper.selectLatestBySessionId(sessionId);
        if (box == null) {
            return;
        }
        long delaySec = (long) Math.pow(2, Math.min(retryCount, 4));
        evalOutboxMapper.scheduleRetry(box.getId(), LocalDateTime.now().plusSeconds(delaySec), err);
    }

    private static String truncate(String msg) {
        if (msg == null) {
            return null;
        }
        return msg.length() > 500 ? msg.substring(0, 500) : msg;
    }
}
