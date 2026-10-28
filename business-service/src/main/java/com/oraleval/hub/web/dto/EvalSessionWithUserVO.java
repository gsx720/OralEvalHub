package com.oraleval.hub.web.dto;

import lombok.Data;

import java.time.LocalDateTime;

/** 分片内 JOIN t_user 的会话视图 */
@Data
public class EvalSessionWithUserVO {
    private Long id;
    private String sessionNo;
    private Long userId;
    private String displayName;
    private String topicTitle;
    private String status;
    private Integer overallScore;
    private LocalDateTime createdAt;
    private LocalDateTime finishedAt;
}
