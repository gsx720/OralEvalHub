package com.oraleval.hub.service;

import com.oraleval.hub.cache.QuotaCacheService;
import com.oraleval.hub.common.BizException;
import com.oraleval.hub.domain.QuotaAccount;
import com.oraleval.hub.mapper.QuotaAccountMapper;
import com.oraleval.hub.support.SimpleLockService;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@RequiredArgsConstructor
public class QuotaService {

    private final OrderService orderService;
    private final QuotaAccountMapper quotaAccountMapper;
    private final SimpleLockService simpleLockService;
    private final QuotaCacheService quotaCacheService;

    /**
     * 扣 1 次测评额度：分布式锁缩小并发窗口 + DB CAS 防超卖。
     */
    @Transactional(rollbackFor = Exception.class)
    public void consumeOne(Long userId) {
        simpleLockService.executeWithLock("quota:lock:" + userId, 15, () -> {
            QuotaAccount account = orderService.ensureAccount(userId);
            if (account.getBalance() == null || account.getBalance() <= 0) {
                throw new BizException("测评次数不足，请先购买套餐");
            }
            int rows = quotaAccountMapper.casConsumeOne(userId, account.getVersion());
            if (rows != 1) {
                throw new BizException("测评次数扣减冲突，请重试");
            }
            quotaCacheService.evict(userId);
        });
    }

    /**
     * 评分失败退回 1 次；CAS 失败则短暂重试。
     */
    @Transactional(rollbackFor = Exception.class)
    public void refundOne(Long userId) {
        for (int i = 0; i < 3; i++) {
            QuotaAccount account = orderService.ensureAccount(userId);
            int rows = quotaAccountMapper.casRefundOne(userId, account.getVersion());
            if (rows == 1) {
                quotaCacheService.evict(userId);
                return;
            }
        }
        throw new BizException("额度退回失败，请联系客服");
    }
}
