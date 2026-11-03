package com.oraleval.hub.mq;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.oraleval.hub.config.AppProperties;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.kafka.support.SendResult;
import org.springframework.stereotype.Component;

import java.util.concurrent.TimeUnit;

@Slf4j
@Component
@RequiredArgsConstructor
@ConditionalOnProperty(prefix = "app", name = "eval-async", havingValue = "true", matchIfMissing = true)
public class EvalEventPublisher {

    private final KafkaTemplate<String, String> kafkaTemplate;
    private final AppProperties appProperties;
    private final ObjectMapper objectMapper;

    /**
     * 分区键 = userId，同一用户评分有序进入同分区；同步 get 感知发送失败。
     */
    public void publish(EvalRequestMessage message) {
        try {
            String payload = objectMapper.writeValueAsString(message);
            String key = String.valueOf(message.getUserId());
            SendResult<String, String> result = kafkaTemplate
                    .send(appProperties.getKafkaEvalTopic(), key, payload)
                    .get(10, TimeUnit.SECONDS);
            log.info("published eval request sessionId={} userId={} partition={} offset={}",
                    message.getSessionId(),
                    message.getUserId(),
                    result.getRecordMetadata().partition(),
                    result.getRecordMetadata().offset());
        } catch (Exception e) {
            throw new IllegalStateException("发送评分消息失败: " + e.getMessage(), e);
        }
    }
}
