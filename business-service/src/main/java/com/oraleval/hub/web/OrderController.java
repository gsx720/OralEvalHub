package com.oraleval.hub.web;

import com.oraleval.hub.common.R;
import com.oraleval.hub.domain.OrderRecord;
import com.oraleval.hub.domain.PackageProduct;
import com.oraleval.hub.domain.User;
import com.oraleval.hub.mapper.UserMapper;
import com.oraleval.hub.security.AuthInterceptor;
import com.oraleval.hub.service.OrderService;
import com.oraleval.hub.web.dto.CreateOrderReq;
import com.oraleval.hub.web.dto.OrderWithPackageVO;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api")
@RequiredArgsConstructor
public class OrderController {

    private final OrderService orderService;
    private final UserMapper userMapper;

    @GetMapping("/packages")
    public R<List<PackageProduct>> packages() {
        return R.ok(orderService.listPackages());
    }

    @GetMapping("/quota/me")
    public R<Map<String, Object>> quota(HttpServletRequest request) {
        Long userId = (Long) request.getAttribute(AuthInterceptor.ATTR_USER_ID);
        Map<String, Object> body = new HashMap<>();
        body.put("balance", orderService.getBalance(userId));
        User user = userMapper.selectById(userId);
        if (user != null) {
            body.put("displayName", user.getDisplayName());
            body.put("username", user.getUsername());
        }
        return R.ok(body);
    }

    @PostMapping("/orders")
    public R<OrderRecord> createOrder(HttpServletRequest request, @Valid @RequestBody CreateOrderReq req) {
        Long userId = (Long) request.getAttribute(AuthInterceptor.ATTR_USER_ID);
        return R.ok(orderService.createAndPay(userId, req.getPackageId(), req.getIdempotentKey()));
    }

    /** 我的订单：t_order JOIN t_package */
    @GetMapping("/orders/mine")
    public R<List<OrderWithPackageVO>> myOrders(HttpServletRequest request) {
        Long userId = (Long) request.getAttribute(AuthInterceptor.ATTR_USER_ID);
        return R.ok(orderService.listMineWithPackage(userId));
    }
}
