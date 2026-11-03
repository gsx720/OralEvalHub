package com.oraleval.hub.mq;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.oraleval.hub.service.EvalWorker;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.support.Acknowledgment;
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor;
import org.springframework.stereotype.Component;

/**
 * 快 ack + Worker 内 Redis/状态机幂等：消费线程不堵在 Agent IO 上。
 */
@Slf4j
@Component
@ConditionalOnProperty(prefix = "app", name = "eval-async", havingValue = "true", matchIfMissing = true)
public class EvalEventListener {

    private final EvalWorker evalWorker;
    private final ThreadPoolTaskExecutor evalExecutor;
    private final ObjectMapper objectMapper;

    public EvalEventListener(EvalWorker evalWorker,
                             @Qualifier("evalExecutor") ThreadPoolTaskExecutor evalExecutor,
                             ObjectMapper objectMapper) {
        this.evalWorker = evalWorker;
        this.evalExecutor = evalExecutor;
        this.objectMapper = objectMapper;
    }

    @KafkaListener(topics = "${app.kafka-eval-topic:eval.requests}", groupId = "oraleval-business")
    public void onMessage(String payload, Acknowledgment ack) {
        try {
            EvalRequestMessage msg = objectMapper.readValue(payload, EvalRequestMessage.class);
            log.info("eval queued from kafka sessionId={} userId={} → evalExecutor",
                    msg.getSessionId(), msg.getUserId());
            evalExecutor.execute(() -> evalWorker.process(
                    msg.getSessionId(),
                    msg.getUserId(),
                    msg.getTopicTitle(),
                    msg.getPart1(),
                    msg.getPart2(),
                    msg.getPart3()));
            ack.acknowledge();
        } catch (Exception e) {
            log.error("eval kafka dispatch failed: {}", e.getMessage());
            throw new IllegalStateException(e);
        }
    }
}
