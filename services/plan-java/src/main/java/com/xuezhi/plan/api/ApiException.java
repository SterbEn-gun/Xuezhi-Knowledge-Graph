package com.xuezhi.plan.api;

import org.springframework.http.HttpStatus;

/**
 * 业务异常，带错误码和 HTTP 状态。
 *
 * <p>错误体统一成 {@code {"error":{"code","message"}}}，和 Python 那套保持一致。
 */
public class ApiException extends RuntimeException {

    private final String code;
    private final HttpStatus status;

    public ApiException(String code, String message, HttpStatus status) {
        super(message);
        this.code = code;
        this.status = status;
    }

    public String code() {
        return code;
    }

    public HttpStatus status() {
        return status;
    }

    public static ApiException courseNotFound() {
        return new ApiException("COURSE_NOT_FOUND", "课程不存在或无权访问", HttpStatus.NOT_FOUND);
    }

    public static ApiException examDateInvalid(String message) {
        return new ApiException("EXAM_DATE_INVALID", message, HttpStatus.UNPROCESSABLE_ENTITY);
    }

    public static ApiException taskNotFound() {
        return new ApiException("PLAN_TASK_NOT_FOUND", "任务不存在或无权访问", HttpStatus.NOT_FOUND);
    }
}
