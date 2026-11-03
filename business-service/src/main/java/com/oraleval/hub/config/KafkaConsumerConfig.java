package com.oraleval.hub.config;

import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.kafka.listener.DefaultErrorHandler;
import org.springframework.util.backoff.FixedBackOff;

/**
 * 消费失败有限重试；耗尽后记录日志（会话状态可由业务侧查询）。
 */
@Slf4j
@Configuration
@ConditionalOnProperty(prefix = "app", name = "eval-async", havingValue = "true", matchIfMissing = true)
public class KafkaConsumerConfig {

    @Bean
    public DefaultErrorHandler kafkaErrorHandler() {
        DefaultErrorHandler handler = new DefaultErrorHandler((record, ex) ->
                log.error("kafka eval consume exhausted topic={} partition={} offset={} err={}",
                        record.topic(), record.partition(), record.offset(), ex.getMessage()),
                new FixedBackOff(1000L, 2L));
        return handler;
    }
}
