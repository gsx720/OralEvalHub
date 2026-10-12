package com.oraleval.hub.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.oraleval.hub.common.BizException;
import com.oraleval.hub.domain.QuotaAccount;
import com.oraleval.hub.domain.User;
import com.oraleval.hub.mapper.QuotaAccountMapper;
import com.oraleval.hub.mapper.UserMapper;
import com.oraleval.hub.security.JwtUtil;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.LocalDateTime;
import java.util.HexFormat;
import java.util.Map;

@Service
@RequiredArgsConstructor
public class AuthService {

    private final UserMapper userMapper;
    private final QuotaAccountMapper quotaAccountMapper;
    private final JwtUtil jwtUtil;

    /** 注册：用户 + 额度账户同事务，任一失败整单回滚 */
    @Transactional(rollbackFor = Exception.class)
    public Map<String, Object> register(String username, String password, String displayName) {
        Long exists = userMapper.selectCount(new LambdaQueryWrapper<User>().eq(User::getUsername, username));
        if (exists != null && exists > 0) {
            throw new BizException("用户名已存在");
        }
        User user = new User();
        user.setUsername(username);
        user.setPasswordHash(sha256(password));
        user.setDisplayName(displayName == null || displayName.isBlank() ? username : displayName);
        user.setCreatedAt(LocalDateTime.now());
        userMapper.insert(user);

        QuotaAccount account = new QuotaAccount();
        account.setUserId(user.getId());
        account.setBalance(0);
        account.setVersion(0);
        account.setUpdatedAt(LocalDateTime.now());
        quotaAccountMapper.insert(account);

        return tokenPayload(user);
    }

    public Map<String, Object> login(String username, String password) {
        User user = userMapper.selectOne(new LambdaQueryWrapper<User>().eq(User::getUsername, username));
        if (user == null || !sha256(password).equals(user.getPasswordHash())) {
            throw new BizException("用户名或密码错误");
        }
        return tokenPayload(user);
    }

    private Map<String, Object> tokenPayload(User user) {
        String token = jwtUtil.createToken(user.getId(), user.getUsername());
        return Map.of(
                "token", token,
                "userId", user.getId(),
                "username", user.getUsername(),
                "displayName", user.getDisplayName()
        );
    }

    public static String sha256(String raw) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] hash = digest.digest(raw.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(hash);
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }
}
