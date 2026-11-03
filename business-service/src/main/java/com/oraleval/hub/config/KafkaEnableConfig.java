package com.oraleval.hub.config;

import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Configuration;
import org.springframework.kafka.annotation.EnableKafka;

@Configuration
@ConditionalOnProperty(prefix = "app", name = "eval-async", havingValue = "true", matchIfMissing = true)
@EnableKafka
public class KafkaEnableConfig {
}
