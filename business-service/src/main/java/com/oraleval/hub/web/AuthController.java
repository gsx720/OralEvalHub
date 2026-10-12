package com.oraleval.hub.web;

import com.oraleval.hub.common.R;
import com.oraleval.hub.service.AuthService;
import com.oraleval.hub.web.dto.LoginReq;
import com.oraleval.hub.web.dto.RegisterReq;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

@RestController
@RequestMapping("/api/auth")
@RequiredArgsConstructor
public class AuthController {

    private final AuthService authService;

    @PostMapping("/register")
    public R<Map<String, Object>> register(@Valid @RequestBody RegisterReq req) {
        return R.ok(authService.register(req.getUsername(), req.getPassword(), req.getDisplayName()));
    }

    @PostMapping("/login")
    public R<Map<String, Object>> login(@Valid @RequestBody LoginReq req) {
        return R.ok(authService.login(req.getUsername(), req.getPassword()));
    }
}
