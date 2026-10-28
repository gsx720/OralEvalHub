package com.oraleval.hub.mapper;

import com.oraleval.hub.domain.EvalSession;
import com.oraleval.hub.web.dto.EvalSessionWithUserVO;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.time.LocalDateTime;
import java.util.List;

@Mapper
public interface EvalSessionMapper {

    int insert(@Param("table") String table, @Param("s") EvalSession session);

    EvalSession selectByIdForUser(@Param("table") String table,
                                  @Param("id") Long id,
                                  @Param("userId") Long userId);

    int updateById(@Param("table") String table, @Param("s") EvalSession session);

    /** 仅当当前状态匹配时更新，防止超时补偿与 Worker 并发写坏终态 */
    int updateByIdIfStatus(@Param("table") String table,
                           @Param("s") EvalSession session,
                           @Param("expectedStatus") String expectedStatus);

    List<EvalSession> listByUser(@Param("table") String table, @Param("userId") Long userId);

    /** 分片内 JOIN 维表 t_user（已知 userId，已路由到单表） */
    List<EvalSessionWithUserVO> listMineWithUser(@Param("table") String table, @Param("userId") Long userId);

    /** 超时卡单：QUEUED / EVALUATING */
    List<EvalSession> listStuck(@Param("table") String table,
                                @Param("status") String status,
                                @Param("before") LocalDateTime before,
                                @Param("limit") int limit);
}
