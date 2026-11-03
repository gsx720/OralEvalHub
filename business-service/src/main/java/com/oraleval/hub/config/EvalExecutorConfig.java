package com.oraleval.hub.config;

import lombok.RequiredArgsConstructor;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor;

import java.util.concurrent.ThreadPoolExecutor;

/**
 * 口语评分业务线程池：承接对 Agent 的长耗时 HTTP 调用，
 * 避免占用 Tomcat / Kafka 消费线程。
 */
@Configuration
@RequiredArgsConstructor
public class EvalExecutorConfig {

    private final AppProperties appProperties;

    @Bean(name = "evalExecutor")
    public ThreadPoolTaskExecutor evalExecutor() {
        AppProperties.EvalPool pool = appProperties.getEvalPool();
        ThreadPoolTaskExecutor executor = new ThreadPoolTaskExecutor();
        executor.setCorePoolSize(pool.getCorePoolSize());
        executor.setMaxPoolSize(pool.getMaxPoolSize());
        executor.setQueueCapacity(pool.getQueueCapacity());
        executor.setKeepAliveSeconds(pool.getKeepAliveSeconds());
        executor.setThreadNamePrefix(pool.getThreadNamePrefix());
        // 队列满时由调用方线程执行，形成背压，避免丢评分任务
        executor.setRejectedExecutionHandler(new ThreadPoolExecutor.CallerRunsPolicy());
        executor.setWaitForTasksToCompleteOnShutdown(true);
        executor.setAwaitTerminationSeconds(60);
        executor.initialize();
        return executor;
    }
}
