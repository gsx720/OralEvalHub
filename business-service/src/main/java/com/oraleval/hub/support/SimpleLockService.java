package com.oraleval.hub.support;

import com.oraleval.hub.common.BizException;
import com.oraleval.hub.config.AppProperties;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Component;

import java.util.Collections;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.locks.ReentrantLock;

/**
 * 分布式锁：Redis SET NX EX + Lua 校验 token 再删，避免误删他人锁；local 用进程内锁。
 */
@Component
@RequiredArgsConstructor
public class SimpleLockService {

    private static final DefaultRedisScript<Long> UNLOCK_SCRIPT = new DefaultRedisScript<>();

    static {
        UNLOCK_SCRIPT.setResultType(Long.class);
        UNLOCK_SCRIPT.setScriptText("""
                if redis.call('get', KEYS[1]) == ARGV[1] then
                  return redis.call('del', KEYS[1])
                else
                  return 0
                end
                """);
    }

    private final AppProperties appProperties;
    private final ObjectProvider<StringRedisTemplate> redisTemplateProvider;
    private final Map<String, ReentrantLock> localLocks = new ConcurrentHashMap<>();

    public void executeWithLock(String key, long ttlSeconds, Runnable action) {
        if (!appProperties.isUseRedisLock()) {
            ReentrantLock lock = localLocks.computeIfAbsent(key, k -> new ReentrantLock());
            if (!lock.tryLock()) {
                throw new BizException("处理中，请稍后重试");
            }
            try {
                action.run();
            } finally {
                lock.unlock();
            }
            return;
        }

        StringRedisTemplate redis = redisTemplateProvider.getIfAvailable();
        if (redis == null) {
            throw new BizException("Redis 未就绪");
        }
        String token = UUID.randomUUID().toString();
        Boolean locked = redis.opsForValue().setIfAbsent(key, token, ttlSeconds, TimeUnit.SECONDS);
        if (!Boolean.TRUE.equals(locked)) {
            throw new BizException("处理中，请稍后重试");
        }
        try {
            action.run();
        } finally {
            redis.execute(UNLOCK_SCRIPT, Collections.singletonList(key), token);
        }
    }
}
