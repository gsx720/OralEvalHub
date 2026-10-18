package com.oraleval.hub.web.dto;

import lombok.Data;

import java.time.LocalDateTime;

/** 订单 JOIN 套餐 */
@Data
public class OrderWithPackageVO {
    private Long id;
    private String orderNo;
    private Long userId;
    private Long packageId;
    private String packageName;
    private String packageCode;
    private Integer quotaAmount;
    private Integer amountCent;
    private String status;
    private LocalDateTime createdAt;
    private LocalDateTime paidAt;
}
