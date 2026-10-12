package com.oraleval.hub.common;

import lombok.Getter;

@Getter
public class BizException extends RuntimeException {
    private final int code;

    public BizException(String message) {
        this(ErrorCodes.BIZ, message);
    }

    public BizException(int code, String message) {
        super(message);
        this.code = code;
    }
}
