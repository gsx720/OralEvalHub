package com.oraleval.hub.cache;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.oraleval.hub.domain.PackageProduct;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;

import java.time.Duration;
import java.util.List;
import java.util.function.Supplier;

/**
 * 套餐列表 Cache-Aside：热点读，短 TTL；无 Redis 时直查 DB。
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class PackageCacheService {

    public static final String KEY_ENABLED_PACKAGES = "oraleval:pkg:enabled";
    private static final Duration TTL = Duration.ofMinutes(5);

    private final ObjectProvider<StringRedisTemplate> redisTemplateProvider;
    private final ObjectMapper objectMapper;

    public List<PackageProduct> getOrLoad(Supplier<List<PackageProduct>> loader) {
        StringRedisTemplate redis = redisTemplateProvider.getIfAvailable();
        if (redis == null) {
            return loader.get();
        }
        try {
            String cached = redis.opsForValue().get(KEY_ENABLED_PACKAGES);
            if (cached != null && !cached.isBlank()) {
                return objectMapper.readValue(cached, new TypeReference<>() {
                });
            }
        } catch (Exception e) {
            log.warn("package cache read failed: {}", e.getMessage());
        }

        List<PackageProduct> loaded = loader.get();
        try {
            redis.opsForValue().set(KEY_ENABLED_PACKAGES, objectMapper.writeValueAsString(loaded), TTL);
        } catch (Exception e) {
            log.warn("package cache write failed: {}", e.getMessage());
        }
        return loaded;
    }

    public void evict() {
        StringRedisTemplate redis = redisTemplateProvider.getIfAvailable();
        if (redis != null) {
            redis.delete(KEY_ENABLED_PACKAGES);
        }
    }
}
