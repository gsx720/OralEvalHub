package com.oraleval.hub.web.dto;

import jakarta.validation.constraints.NotBlank;
import lombok.Data;

@Data
public class RegisterReq {
    @NotBlank
    private String username;
    @NotBlank
    private String password;
    private String displayName;
}
