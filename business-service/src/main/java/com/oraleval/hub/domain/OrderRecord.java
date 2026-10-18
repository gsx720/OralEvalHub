package com.oraleval.hub.domain;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

@Data
@TableName("t_order")
public class OrderRecord {
    @TableId(type = IdType.AUTO)
    private Long id;
    private String orderNo;
    private Long userId;
    private Long packageId;
    private Integer quotaAmount;
    private Integer amountCent;
    private String status;
    private String idempotentKey;
    private LocalDateTime createdAt;
    private LocalDateTime paidAt;
}
