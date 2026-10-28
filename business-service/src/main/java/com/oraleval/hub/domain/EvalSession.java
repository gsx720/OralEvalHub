package com.oraleval.hub.domain;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import lombok.Data;

import java.time.LocalDateTime;

/**
 * 评分会话（逻辑实体）。物理表由 {@link com.oraleval.hub.shard.EvalShardRouter} 决定。
 */
@Data
public class EvalSession {
    @TableId(type = IdType.AUTO)
    private Long id;
    private String sessionNo;
    private Long userId;
    private String topicTitle;
    private String status;
    private String part1Text;
    private String part2Text;
    private String part3Text;
    private Integer overallScore;
    private String reportJson;
    private Integer retryCount;
    private String lastError;
    private LocalDateTime createdAt;
    private LocalDateTime updatedAt;
    private LocalDateTime finishedAt;
}
