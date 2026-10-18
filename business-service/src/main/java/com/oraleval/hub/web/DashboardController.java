package com.oraleval.hub.web;

import com.oraleval.hub.common.R;
import com.oraleval.hub.domain.User;
import com.oraleval.hub.mapper.UserMapper;
import com.oraleval.hub.security.AuthInterceptor;
import com.oraleval.hub.service.EvalSessionService;
import com.oraleval.hub.service.OrderService;
import com.oraleval.hub.web.dto.EvalSessionWithUserVO;
import com.oraleval.hub.web.dto.OrderWithPackageVO;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 用户看板：余额 + 最近订单（JOIN 套餐）+ 会话列表（分片内 JOIN 用户）。
 */
@RestController
@RequestMapping("/api/dashboard")
@RequiredArgsConstructor
public class DashboardController {

    private final OrderService orderService;
    private final EvalSessionService evalSessionService;
    private final UserMapper userMapper;

    @GetMapping("/me")
    public R<Map<String, Object>> me(HttpServletRequest request) {
        Long userId = (Long) request.getAttribute(AuthInterceptor.ATTR_USER_ID);
        List<OrderWithPackageVO> orders = orderService.listMineWithPackage(userId);
        List<EvalSessionWithUserVO> sessions = evalSessionService.listMineWithUser(userId);
        User user = userMapper.selectById(userId);

        Map<String, Object> body = new HashMap<>();
        body.put("balance", orderService.getBalance(userId));
        if (user != null) {
            body.put("displayName", user.getDisplayName());
            body.put("username", user.getUsername());
        }
        body.put("recentOrders", orders.size() > 5 ? orders.subList(0, 5) : orders);
        body.put("sessions", sessions);
        return R.ok(body);
    }
}
