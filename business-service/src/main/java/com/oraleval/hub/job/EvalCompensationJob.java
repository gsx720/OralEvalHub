package com.oraleval.hub.job;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.oraleval.hub.cache.EvalIdempotentService;
import com.oraleval.hub.config.AppProperties;
import com.oraleval.hub.domain.EvalOutbox;
import com.oraleval.hub.domain.EvalSession;
import com.oraleval.hub.mapper.EvalOutboxMapper;
import com.oraleval.hub.mapper.EvalSessionMapper;
import com.oraleval.hub.mq.EvalRequestMessage;
import com.oraleval.hub.service.EvalDispatchService;
import com.oraleval.hub.service.QuotaService;
import com.oraleval.hub.shard.EvalShardRouter;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 扫 Outbox PENDING 与超时 QUEUED/EVALUATING，保证最终一致与失败可恢复。
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class EvalCompensationJob {

    private final EvalOutboxMapper evalOutboxMapper;
    private final EvalSessionMapper evalSessionMapper;
    private final EvalDispatchService evalDispatchService;
    private final QuotaService quotaService;
    private final EvalIdempotentService evalIdempotentService;
    private final AppProperties appProperties;
    private final ObjectMapper objectMapper;

    @Scheduled(fixedDelayString = "${app.compensation-interval-ms:30000}")
    public void compensate() {
        dispatchPendingOutbox();
        recoverStuckSessions("QUEUED", appProperties.getQueuedTimeoutSeconds());
        recoverStuckSessions("EVALUATING", appProperties.getEvaluatingTimeoutSeconds());
    }

    private void dispatchPendingOutbox() {
        List<EvalOutbox> due = evalOutboxMapper.selectDuePending(LocalDateTime.now(), 50);
        for (EvalOutbox box : due) {
            try {
                evalDispatchService.dispatch(box);
            } catch (Exception e) {
                log.warn("compensation dispatch outbox={} err={}", box.getId(), e.getMessage());
            }
        }
    }

    private void recoverStuckSessions(String status, int timeoutSeconds) {
        LocalDateTime before = LocalDateTime.now().minusSeconds(timeoutSeconds);
        for (int shard = 0; shard < EvalShardRouter.SHARD_COUNT; shard++) {
            String table = "t_eval_session_" + shard;
            List<EvalSession> stuck = evalSessionMapper.listStuck(table, status, before, 30);
            for (EvalSession session : stuck) {
                try {
                    handleStuck(table, session, status);
                } catch (Exception e) {
                    log.warn("compensation stuck session={} err={}", session.getId(), e.getMessage());
                }
            }
        }
    }

    private void handleStuck(String table, EvalSession session, String expectedStatus) throws Exception {
        int retries = session.getRetryCount() == null ? 0 : session.getRetryCount();
        // 清 inflight，避免旧 Worker 占用幂等键导致补偿重投进不去
        evalIdempotentService.clearInflight(session.getId());

        if (retries >= appProperties.getEvalMaxRetry()) {
            session.setStatus("FAILED");
            session.setLastError("超时且重试耗尽(" + expectedStatus + ")");
            session.setUpdatedAt(LocalDateTime.now());
            if (evalSessionMapper.updateByIdIfStatus(table, session, expectedStatus) != 1) {
                return;
            }
            EvalOutbox box = evalOutboxMapper.selectLatestBySessionId(session.getId());
            if (box != null) {
                evalOutboxMapper.updateStatus(box.getId(), EvalOutbox.DEAD, session.getLastError());
            }
            try {
                quotaService.refundOne(session.getUserId());
            } catch (Exception ignored) {
                // ignore
            }
            log.info("compensation FAIL sessionId={} after timeout {}", session.getId(), expectedStatus);
            return;
        }

        session.setStatus("QUEUED");
        session.setRetryCount(retries + 1);
        session.setLastError("补偿重投: 原状态 " + expectedStatus + " 超时");
        session.setUpdatedAt(LocalDateTime.now());
        if (evalSessionMapper.updateByIdIfStatus(table, session, expectedStatus) != 1) {
            log.info("compensation skip sessionId={} status already changed from {}",
                    session.getId(), expectedStatus);
            return;
        }

        EvalOutbox box = evalOutboxMapper.selectLatestBySessionId(session.getId());
        if (box == null) {
            EvalRequestMessage msg = new EvalRequestMessage(
                    session.getId(), session.getUserId(), session.getTopicTitle(),
                    session.getPart1Text(), session.getPart2Text(), session.getPart3Text());
            box = new EvalOutbox();
            box.setSessionId(session.getId());
            box.setUserId(session.getUserId());
            box.setPayloadJson(objectMapper.writeValueAsString(msg));
            box.setStatus(EvalOutbox.PENDING);
            box.setRetryCount(0);
            box.setNextRetryAt(LocalDateTime.now());
            box.setCreatedAt(LocalDateTime.now());
            box.setUpdatedAt(LocalDateTime.now());
            evalOutboxMapper.insert(box);
        } else {
            evalOutboxMapper.scheduleRetry(box.getId(), LocalDateTime.now(), session.getLastError());
        }
        EvalOutbox due = evalOutboxMapper.selectById(box.getId());
        if (due != null) {
            evalDispatchService.dispatch(due);
        }
        log.info("compensation requeue sessionId={} from {}", session.getId(), expectedStatus);
    }
}
