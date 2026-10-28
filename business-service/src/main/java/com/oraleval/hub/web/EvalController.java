package com.oraleval.hub.web;

import com.oraleval.hub.common.R;
import com.oraleval.hub.domain.EvalSession;
import com.oraleval.hub.security.AuthInterceptor;
import com.oraleval.hub.service.EvalSessionService;
import com.oraleval.hub.web.dto.CreateSessionReq;
import com.oraleval.hub.web.dto.EvalSessionWithUserVO;
import com.oraleval.hub.web.dto.SubmitEvalReq;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/sessions")
@RequiredArgsConstructor
public class EvalController {

    private final EvalSessionService evalSessionService;

    @PostMapping
    public R<EvalSession> create(HttpServletRequest request, @RequestBody CreateSessionReq req) {
        Long userId = (Long) request.getAttribute(AuthInterceptor.ATTR_USER_ID);
        return R.ok(evalSessionService.create(userId, req.getTopicTitle()));
    }

    @PostMapping("/{id}/evaluate")
    public R<EvalSession> evaluate(HttpServletRequest request,
                                   @PathVariable Long id,
                                   @Valid @RequestBody SubmitEvalReq req) {
        Long userId = (Long) request.getAttribute(AuthInterceptor.ATTR_USER_ID);
        return R.ok(evalSessionService.submitAndEvaluate(
                userId, id, req.getPart1(), req.getPart2(), req.getPart3()));
    }

    @GetMapping("/{id}")
    public R<EvalSession> detail(HttpServletRequest request, @PathVariable Long id) {
        Long userId = (Long) request.getAttribute(AuthInterceptor.ATTR_USER_ID);
        return R.ok(evalSessionService.detail(userId, id));
    }

    @GetMapping
    public R<List<EvalSession>> list(HttpServletRequest request) {
        Long userId = (Long) request.getAttribute(AuthInterceptor.ATTR_USER_ID);
        return R.ok(evalSessionService.listMine(userId));
    }

    /** 分片内联合查询：会话 JOIN 用户展示名（路径避免与 /{id} 冲突） */
    @GetMapping("/joined")
    public R<List<EvalSessionWithUserVO>> listWithUser(HttpServletRequest request) {
        Long userId = (Long) request.getAttribute(AuthInterceptor.ATTR_USER_ID);
        return R.ok(evalSessionService.listMineWithUser(userId));
    }
}
