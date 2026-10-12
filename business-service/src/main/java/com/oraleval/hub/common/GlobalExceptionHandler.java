package com.oraleval.hub.common;

import lombok.extern.slf4j.Slf4j;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@Slf4j
@RestControllerAdvice
public class GlobalExceptionHandler {

    @ExceptionHandler(BizException.class)
    public R<Void> handleBiz(BizException e) {
        return R.fail(e.getCode(), e.getMessage());
    }

    @ExceptionHandler(AgentInvokeException.class)
    public R<Void> handleAgent(AgentInvokeException e) {
        log.warn("agent invoke: retriable={} msg={}", e.isRetriable(), e.getMessage());
        return R.fail(ErrorCodes.AGENT_UNAVAILABLE,
                e.isRetriable() ? "评分引擎暂时不可用，请稍后在会话列表查看" : e.getMessage());
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public R<Void> handleValid(MethodArgumentNotValidException e) {
        String msg = e.getBindingResult().getFieldErrors().stream()
                .findFirst()
                .map(err -> err.getField() + " " + err.getDefaultMessage())
                .orElse("参数错误");
        return R.fail(ErrorCodes.VALIDATION, msg);
    }

    @ExceptionHandler(Exception.class)
    public R<Void> handleOther(Exception e) {
        log.error("system error", e);
        return R.fail(ErrorCodes.SYSTEM, "系统繁忙，请稍后重试");
    }
}
