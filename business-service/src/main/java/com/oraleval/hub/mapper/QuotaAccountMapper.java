package com.oraleval.hub.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.oraleval.hub.domain.QuotaAccount;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Update;

@Mapper
public interface QuotaAccountMapper extends BaseMapper<QuotaAccount> {

    /**
     * CAS 扣 1 次：balance>=1 且 version 匹配才成功，返回影响行数。
     */
    @Update("""
            UPDATE t_quota_account
            SET balance = balance - 1,
                version = version + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = #{userId}
              AND balance >= 1
              AND version = #{version}
            """)
    int casConsumeOne(@Param("userId") Long userId, @Param("version") Integer version);

    /**
     * CAS 退 1 次（评分失败回滚额度）。
     */
    @Update("""
            UPDATE t_quota_account
            SET balance = balance + 1,
                version = version + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = #{userId}
              AND version = #{version}
            """)
    int casRefundOne(@Param("userId") Long userId, @Param("version") Integer version);

    /**
     * 下单入账：余额原子增加（不依赖读到的 version，用 balance=balance+n）。
     */
    @Update("""
            UPDATE t_quota_account
            SET balance = balance + #{delta},
                version = version + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = #{userId}
            """)
    int addBalance(@Param("userId") Long userId, @Param("delta") int delta);
}
