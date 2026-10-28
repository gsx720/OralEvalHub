package com.oraleval.hub.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.oraleval.hub.domain.EvalOutbox;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;
import org.apache.ibatis.annotations.Update;

import java.time.LocalDateTime;
import java.util.List;

@Mapper
public interface EvalOutboxMapper extends BaseMapper<EvalOutbox> {

    @Select("""
            SELECT id, session_id AS sessionId, user_id AS userId, payload_json AS payloadJson,
                   status, retry_count AS retryCount, next_retry_at AS nextRetryAt,
                   last_error AS lastError, created_at AS createdAt, updated_at AS updatedAt
            FROM t_eval_outbox
            WHERE status = 'PENDING' AND next_retry_at <= #{now}
            ORDER BY id ASC
            LIMIT #{limit}
            """)
    List<EvalOutbox> selectDuePending(@Param("now") LocalDateTime now, @Param("limit") int limit);

    @Update("""
            UPDATE t_eval_outbox
            SET status = #{status}, last_error = #{lastError}, updated_at = CURRENT_TIMESTAMP
            WHERE id = #{id}
            """)
    int updateStatus(@Param("id") Long id, @Param("status") String status, @Param("lastError") String lastError);

    @Update("""
            UPDATE t_eval_outbox
            SET status = 'PENDING',
                retry_count = retry_count + 1,
                next_retry_at = #{nextRetryAt},
                last_error = #{lastError},
                updated_at = CURRENT_TIMESTAMP
            WHERE id = #{id}
            """)
    int scheduleRetry(@Param("id") Long id,
                      @Param("nextRetryAt") LocalDateTime nextRetryAt,
                      @Param("lastError") String lastError);

    @Select("""
            SELECT id, session_id AS sessionId, user_id AS userId, payload_json AS payloadJson,
                   status, retry_count AS retryCount, next_retry_at AS nextRetryAt,
                   last_error AS lastError, created_at AS createdAt, updated_at AS updatedAt
            FROM t_eval_outbox
            WHERE session_id = #{sessionId}
            ORDER BY id DESC
            LIMIT 1
            """)
    EvalOutbox selectLatestBySessionId(@Param("sessionId") Long sessionId);
}
