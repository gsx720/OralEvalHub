package com.oraleval.hub.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.oraleval.hub.config.AppProperties;
import com.oraleval.hub.domain.EvalOutbox;
import com.oraleval.hub.mapper.EvalOutboxMapper;
import com.oraleval.hub.mq.EvalEventPublisher;
import com.oraleval.hub.mq.EvalRequestMessage;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;

/**
 * 将 Outbox 任务投递到 Kafka 或本地线程池。
 */
@Slf4j
@Service
public class EvalDispatchService {

    private final EvalOutboxMapper evalOutboxMapper;
    private final EvalWorker evalWorker;
    private final AppProperties appProperties;
    private final ObjectProvider<EvalEventPublisher> evalEventPublisherProvider;
    private final ThreadPoolTaskExecutor evalExecutor;
    private final ObjectMapper objectMapper;

    public EvalDispatchService(EvalOutboxMapper evalOutboxMapper,
                               EvalWorker evalWorker,
                               AppProperties appProperties,
                               ObjectProvider<EvalEventPublisher> evalEventPublisherProvider,
                               @Qualifier("evalExecutor") ThreadPoolTaskExecutor evalExecutor,
                               ObjectMapper objectMapper) {
        this.evalOutboxMapper = evalOutboxMapper;
        this.evalWorker = evalWorker;
        this.appProperties = appProperties;
        this.evalEventPublisherProvider = evalEventPublisherProvider;
        this.evalExecutor = evalExecutor;
        this.objectMapper = objectMapper;
    }

    public void dispatch(EvalOutbox outbox) {
        try {
            EvalRequestMessage msg = objectMapper.readValue(outbox.getPayloadJson(), EvalRequestMessage.class);
            if (appProperties.isEvalAsync()) {
                EvalEventPublisher publisher = evalEventPublisherProvider.getIfAvailable();
                if (publisher == null) {
                    throw new IllegalStateException("Kafka 未启用");
                }
                publisher.publish(msg);
            } else {
                evalExecutor.execute(() -> evalWorker.process(
                        msg.getSessionId(), msg.getUserId(), msg.getTopicTitle(),
                        msg.getPart1(), msg.getPart2(), msg.getPart3()));
            }
            evalOutboxMapper.updateStatus(outbox.getId(), EvalOutbox.SENT, null);
        } catch (Exception e) {
            log.warn("dispatch outbox id={} failed: {}", outbox.getId(), e.getMessage());
            int retries = outbox.getRetryCount() == null ? 0 : outbox.getRetryCount();
            if (retries + 1 >= appProperties.getEvalMaxRetry()) {
                evalOutboxMapper.updateStatus(outbox.getId(), EvalOutbox.DEAD, truncate(e.getMessage()));
            } else {
                long delaySec = (long) Math.pow(2, Math.min(retries, 4));
                evalOutboxMapper.scheduleRetry(
                        outbox.getId(),
                        LocalDateTime.now().plusSeconds(delaySec),
                        truncate(e.getMessage()));
            }
        }
    }

    private static String truncate(String msg) {
        if (msg == null) {
            return null;
        }
        return msg.length() > 500 ? msg.substring(0, 500) : msg;
    }
}
