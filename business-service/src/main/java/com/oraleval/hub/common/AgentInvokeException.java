package com.oraleval.hub.common;

import lombok.Getter;

@Getter
public class AgentInvokeException extends RuntimeException {
    private final boolean retriable;

    public AgentInvokeException(String message, boolean retriable) {
        super(message);
        this.retriable = retriable;
    }

    public AgentInvokeException(String message, boolean retriable, Throwable cause) {
        super(message, cause);
        this.retriable = retriable;
    }
}
