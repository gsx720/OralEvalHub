package com.oraleval.hub.cache;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;

import java.time.Duration;

/**
 * Kafka 至少一次投递下的评分幂等：done / inflight 标记；无 Redis 时返回可继续（依赖 DB 状态机）。
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class EvalIdempotentService {

    private static final Duration INFLIGHT_TTL = Duration.ofMinutes(10);
    private static final Duration DONE_TTL = Duration.ofDays(7);

    private final ObjectProvider<StringRedisTemplate> redisTemplateProvider;

    public static String doneKey(Long sessionId) {
        return "oraleval:eval:done:" + sessionId;
    }

    public static String inflightKey(Long sessionId) {
        return "oraleval:eval:inflight:" + sessionId;
    }

    /** @return true 表示应跳过（已完成或正在处理） */
    public boolean shouldSkip(Long sessionId) {
        StringRedisTemplate redis = redisTemplateProvider.getIfAvailable();
        if (redis == null || sessionId == null) {
            return false;
        }
        try {
            if (Boolean.TRUE.equals(redis.hasKey(doneKey(sessionId)))) {
                log.info("eval idempotent skip done sessionId={}", sessionId);
                return true;
            }
            Boolean first = redis.opsForValue().setIfAbsent(inflightKey(sessionId), "1", INFLIGHT_TTL);
            if (!Boolean.TRUE.equals(first)) {
                log.info("eval idempotent skip inflight sessionId={}", sessionId);
                return true;
            }
            return false;
        } catch (Exception e) {
            log.warn("eval idempotent check failed: {}", e.getMessage());
            return false;
        }
    }

    public void markDone(Long sessionId) {
        StringRedisTemplate redis = redisTemplateProvider.getIfAvailable();
        if (redis == null || sessionId == null) {
            return;
        }
        try {
            redis.opsForValue().set(doneKey(sessionId), "1", DONE_TTL);
            redis.delete(inflightKey(sessionId));
        } catch (Exception e) {
            log.warn("eval idempotent markDone failed: {}", e.getMessage());
        }
    }

    public void clearInflight(Long sessionId) {
        StringRedisTemplate redis = redisTemplateProvider.getIfAvailable();
        if (redis == null || sessionId == null) {
            return;
        }
        try {
            redis.delete(inflightKey(sessionId));
        } catch (Exception e) {
            log.warn("eval idempotent clearInflight failed: {}", e.getMessage());
        }
    }
}
