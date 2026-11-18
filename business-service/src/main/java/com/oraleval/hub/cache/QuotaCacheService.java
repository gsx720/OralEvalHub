package com.oraleval.hub.cache;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;

import java.time.Duration;
import java.util.function.IntSupplier;

/**
 * 用户额度 Cache-Aside：读旁路；写库成功后删 key，避免脏读。
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class QuotaCacheService {

    private static final Duration TTL = Duration.ofSeconds(60);

    private final ObjectProvider<StringRedisTemplate> redisTemplateProvider;

    public static String key(Long userId) {
        return "oraleval:quota:" + userId;
    }

    public int getOrLoad(Long userId, IntSupplier loader) {
        StringRedisTemplate redis = redisTemplateProvider.getIfAvailable();
        if (redis == null) {
            return loader.getAsInt();
        }
        try {
            String cached = redis.opsForValue().get(key(userId));
            if (cached != null) {
                return Integer.parseInt(cached);
            }
        } catch (Exception e) {
            log.warn("quota cache read failed userId={}: {}", userId, e.getMessage());
        }

        int balance = loader.getAsInt();
        try {
            redis.opsForValue().set(key(userId), String.valueOf(balance), TTL);
        } catch (Exception e) {
            log.warn("quota cache write failed userId={}: {}", userId, e.getMessage());
        }
        return balance;
    }

    /** 写路径：DB 更新成功后调用，下次读穿透回源 */
    public void evict(Long userId) {
        StringRedisTemplate redis = redisTemplateProvider.getIfAvailable();
        if (redis != null && userId != null) {
            redis.delete(key(userId));
        }
    }
}
