package com.oraleval.hub.mq;

import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;

@Data
@NoArgsConstructor
@AllArgsConstructor
public class EvalRequestMessage {
    private Long sessionId;
    private Long userId;
    private String topicTitle;
    private String part1;
    private String part2;
    private String part3;
}
