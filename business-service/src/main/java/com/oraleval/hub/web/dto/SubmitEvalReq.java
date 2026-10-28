package com.oraleval.hub.web.dto;

import jakarta.validation.constraints.NotBlank;
import lombok.Data;

@Data
public class SubmitEvalReq {
    @NotBlank
    private String part1;
    private String part2;
    private String part3;
}
