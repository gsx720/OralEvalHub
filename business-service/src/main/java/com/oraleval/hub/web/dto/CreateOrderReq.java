package com.oraleval.hub.web.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import lombok.Data;

@Data
public class CreateOrderReq {
    @NotNull
    private Long packageId;
    @NotBlank
    private String idempotentKey;
}
