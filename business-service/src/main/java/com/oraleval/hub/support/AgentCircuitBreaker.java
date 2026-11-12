package com.oraleval.hub.support;

import com.oraleval.hub.config.AppProperties;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 轻量熔断：连续失败达到阈值后开路一段时间，半开探活。
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class AgentCircuitBreaker {

    private static final int FAILURE_THRESHOLD = 5;
    private static final long OPEN_MS = 30_000L;

    private final AppProperties appProperties;
    private final AtomicInteger consecutiveFailures = new AtomicInteger(0);
    private final AtomicLong openUntilMs = new AtomicLong(0);

    public boolean isOpen() {
        if (!appProperties.isAgentDegradeOpen()) {
            return false;
        }
        long until = openUntilMs.get();
        if (until == 0) {
            return false;
        }
        if (System.currentTimeMillis() >= until) {
            // 半开：允许一次探活
            openUntilMs.compareAndSet(until, 0);
            log.info("agent circuit half-open, allow probe");
            return false;
        }
        return true;
    }

    public void recordSuccess() {
        consecutiveFailures.set(0);
        openUntilMs.set(0);
    }

    public void recordFailure() {
        if (!appProperties.isAgentDegradeOpen()) {
            return;
        }
        int n = consecutiveFailures.incrementAndGet();
        if (n >= FAILURE_THRESHOLD) {
            openUntilMs.set(System.currentTimeMillis() + OPEN_MS);
            log.warn("agent circuit OPEN after {} failures, cool {}ms", n, OPEN_MS);
            consecutiveFailures.set(0);
        }
    }
}
