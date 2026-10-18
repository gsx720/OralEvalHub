package com.oraleval.hub.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.oraleval.hub.cache.PackageCacheService;
import com.oraleval.hub.cache.QuotaCacheService;
import com.oraleval.hub.common.BizException;
import com.oraleval.hub.domain.OrderRecord;
import com.oraleval.hub.domain.PackageProduct;
import com.oraleval.hub.domain.QuotaAccount;
import com.oraleval.hub.mapper.OrderRecordMapper;
import com.oraleval.hub.mapper.PackageProductMapper;
import com.oraleval.hub.mapper.QuotaAccountMapper;
import com.oraleval.hub.support.SimpleLockService;
import com.oraleval.hub.web.dto.OrderWithPackageVO;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicReference;

@Service
@RequiredArgsConstructor
public class OrderService {

    private final PackageProductMapper packageProductMapper;
    private final OrderRecordMapper orderRecordMapper;
    private final QuotaAccountMapper quotaAccountMapper;
    private final SimpleLockService simpleLockService;
    private final PackageCacheService packageCacheService;
    private final QuotaCacheService quotaCacheService;

    public List<PackageProduct> listPackages() {
        return packageCacheService.getOrLoad(() -> packageProductMapper.selectList(
                new LambdaQueryWrapper<PackageProduct>().eq(PackageProduct::getEnabled, 1)));
    }

    public int getBalance(Long userId) {
        return quotaCacheService.getOrLoad(userId, () -> ensureAccount(userId).getBalance());
    }

    /**
     * 下单并入账：同一事务内插订单 + 加余额；READ_COMMITTED 避免脏读。
     */
    @Transactional(rollbackFor = Exception.class, isolation = Isolation.READ_COMMITTED)
    public OrderRecord createAndPay(Long userId, Long packageId, String idempotentKey) {
        if (idempotentKey == null || idempotentKey.isBlank()) {
            throw new BizException("idempotentKey 不能为空");
        }
        OrderRecord existed = orderRecordMapper.selectOne(new LambdaQueryWrapper<OrderRecord>()
                .eq(OrderRecord::getUserId, userId)
                .eq(OrderRecord::getIdempotentKey, idempotentKey));
        if (existed != null) {
            return existed;
        }

        PackageProduct pkg = packageProductMapper.selectById(packageId);
        if (pkg == null || pkg.getEnabled() == null || pkg.getEnabled() != 1) {
            throw new BizException("套餐不存在或已下架");
        }

        AtomicReference<OrderRecord> ref = new AtomicReference<>();
        simpleLockService.executeWithLock("order:lock:" + userId + ":" + idempotentKey, 30, () -> {
            OrderRecord again = orderRecordMapper.selectOne(new LambdaQueryWrapper<OrderRecord>()
                    .eq(OrderRecord::getUserId, userId)
                    .eq(OrderRecord::getIdempotentKey, idempotentKey));
            if (again != null) {
                ref.set(again);
                return;
            }
            OrderRecord order = new OrderRecord();
            order.setOrderNo("O" + System.currentTimeMillis() + UUID.randomUUID().toString().substring(0, 6));
            order.setUserId(userId);
            order.setPackageId(pkg.getId());
            order.setQuotaAmount(pkg.getQuotaAmount());
            order.setAmountCent(pkg.getPriceCent());
            order.setStatus("PAID");
            order.setIdempotentKey(idempotentKey);
            order.setCreatedAt(LocalDateTime.now());
            order.setPaidAt(LocalDateTime.now());
            orderRecordMapper.insert(order);

            ensureAccount(userId);
            int rows = quotaAccountMapper.addBalance(userId, pkg.getQuotaAmount());
            if (rows != 1) {
                throw new BizException("额度入账失败");
            }
            quotaCacheService.evict(userId);
            ref.set(order);
        });
        return ref.get();
    }

    public QuotaAccount ensureAccount(Long userId) {
        QuotaAccount account = quotaAccountMapper.selectOne(new LambdaQueryWrapper<QuotaAccount>()
                .eq(QuotaAccount::getUserId, userId));
        if (account == null) {
            account = new QuotaAccount();
            account.setUserId(userId);
            account.setBalance(0);
            account.setVersion(0);
            account.setUpdatedAt(LocalDateTime.now());
            quotaAccountMapper.insert(account);
            account = quotaAccountMapper.selectOne(new LambdaQueryWrapper<QuotaAccount>()
                    .eq(QuotaAccount::getUserId, userId));
        }
        return account;
    }

    public List<OrderWithPackageVO> listMineWithPackage(Long userId) {
        return orderRecordMapper.selectMineWithPackage(userId);
    }
}
