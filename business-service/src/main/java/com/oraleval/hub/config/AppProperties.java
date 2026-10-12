package com.oraleval.hub.config;

import lombok.Data;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

@Data
@Component
@ConfigurationProperties(prefix = "app")
public class AppProperties {
    private String jwtSecret;
    private int jwtExpireHours = 72;
    private String agentBaseUrl;
    private String kafkaEvalTopic = "eval.requests";
    private boolean evalAsync = true;
    private boolean useRedisLock = true;
    /** Agent 连续失败后是否开启入队降级（仍扣次入队，由补偿消化） */
    private boolean agentDegradeOpen = true;
    private int agentConnectTimeoutMs = 3000;
    private int agentReadTimeoutMs = 120000;
    private int agentHttpMaxAttempts = 2;
    private int evalMaxRetry = 3;
    private int queuedTimeoutSeconds = 120;
    private int evaluatingTimeoutSeconds = 300;
    /** 评分业务线程池（调 Agent 长 IO），参数需与 Agent MAX_CONCURRENT_SCORING 对齐 */
    private EvalPool evalPool = new EvalPool();

    @Data
    public static class EvalPool {
        private int corePoolSize = 4;
        private int maxPoolSize = 8;
        private int queueCapacity = 100;
        private int keepAliveSeconds = 60;
        private String threadNamePrefix = "eval-";
    }
}
