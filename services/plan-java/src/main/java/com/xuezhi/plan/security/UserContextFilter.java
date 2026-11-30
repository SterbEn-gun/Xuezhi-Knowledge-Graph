package com.xuezhi.plan.security;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.UUID;

/**
 * 极简的用户上下文：从 {@code X-User-Id} 读用户，校验后放进 request attribute。
 *
 * <p><b>TODO（接进团队前必须做）</b>：换成解析 JWT。做法和 Python 的
 * {@code app/core/deps.py} 对齐——HS256、同一个 {@code JWT_SECRET}、
 * 取 {@code sub} 当 user id（jjwt 的 {@code Keys.hmacShaKeyFor} 要求密钥 ≥32 字节，
 * 现有 secret 只有 16 字节，所以要用 {@code new SecretKeySpec(bytes, "HmacSHA256")} 绕过长度校验）。
 */
@Component
public class UserContextFilter extends OncePerRequestFilter {

    public static final String USER_ID_ATTR = "userId";

    private static final String UNAUTHORIZED_BODY =
            "{\"error\":{\"code\":\"UNAUTHORIZED\",\"message\":\"缺少或无效的 X-User-Id\"}}";

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
                                    FilterChain chain) throws ServletException, IOException {
        if ("OPTIONS".equalsIgnoreCase(request.getMethod())) {
            chain.doFilter(request, response);
            return;
        }

        String raw = request.getHeader("X-User-Id");
        if (raw == null || raw.isBlank()) {
            reject(response);
            return;
        }
        try {
            request.setAttribute(USER_ID_ATTR, UUID.fromString(raw.trim()));
        } catch (IllegalArgumentException ex) {
            reject(response);
            return;
        }
        chain.doFilter(request, response);
    }

    private void reject(HttpServletResponse response) throws IOException {
        response.setStatus(HttpServletResponse.SC_UNAUTHORIZED);
        response.setContentType("application/json;charset=UTF-8");
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.getWriter().write(UNAUTHORIZED_BODY);
    }
}
