package com.xuezhi.plan.api;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;

import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

/**
 * 接口的请求/响应模型。
 *
 * <p>字段名是 camelCase，全局配置了 {@code spring.jackson.property-naming-strategy=SNAKE_CASE}，
 * 输出会变成 {@code course_id} / {@code est_minutes}，和 Python 版 OpenAPI 生成的契约一致——
 * 前端不用改一行代码。
 */
public final class ApiDtos {

    private ApiDtos() {
    }

    public record GenerateRequest(
            @NotNull UUID courseId,
            @NotNull LocalDate examDate,
            @Min(15) @Max(480) Integer dailyMinutes,
            List<UUID> focusKpIds) {
    }

    public record TaskPatchRequest(
            @NotNull @Pattern(regexp = "todo|done|skipped") String status) {
    }

    public record TaskResponse(
            UUID id, UUID kpId, String kpName, String title, int estMinutes,
            LocalDate dueDate, String status, String kind, String reason, int sortOrder) {
    }

    public record DayResponse(LocalDate date, int minutes, List<TaskResponse> tasks) {
    }

    public record ProgressResponse(int total, int done, int todo, int skipped, int minutesLeft) {
    }

    public record PlanResponse(
            UUID id, UUID courseId, LocalDate examDate, int dailyMinutes,
            String status, String message, int totalMinutes,
            List<DayResponse> days, ProgressResponse progress) {
    }

    public record ErrorBody(String code, String message) {
    }

    public record ErrorResponse(ErrorBody error) {
    }
}
