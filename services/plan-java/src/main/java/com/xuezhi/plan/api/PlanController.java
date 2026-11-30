package com.xuezhi.plan.api;

import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import com.xuezhi.plan.api.ApiDtos.GenerateRequest;
import com.xuezhi.plan.api.ApiDtos.PlanResponse;
import com.xuezhi.plan.api.ApiDtos.TaskPatchRequest;
import com.xuezhi.plan.api.ApiDtos.TaskResponse;
import com.xuezhi.plan.security.UserContextFilter;
import com.xuezhi.plan.service.PlanService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.util.UUID;

/**
 * 计划接口（路径和 Python 版完全一致，前端和 nginx 都不用改）。
 */
@RestController
@RequestMapping("/api/v1")
public class PlanController {

    private final PlanService service;
    private final ObjectMapper objectMapper;

    public PlanController(PlanService service, ObjectMapper objectMapper) {
        this.service = service;
        this.objectMapper = objectMapper;
    }

    @PostMapping("/plans/generate")
    @ResponseStatus(HttpStatus.CREATED)
    public PlanResponse generate(@RequestAttribute(UserContextFilter.USER_ID_ATTR) UUID userId,
                                 @Valid @RequestBody GenerateRequest request) {
        return service.generate(userId, request);
    }

    /**
     * 没有 active 计划时返回 JSON 的 {@code null}（而不是空 body），
     * 前端 {@code res.json()} 拿到的是 null，和 Python 版一致。
     */
    @GetMapping("/plans/active")
    public ResponseEntity<JsonNode> active(@RequestAttribute(UserContextFilter.USER_ID_ATTR) UUID userId,
                                           @RequestParam(required = false) UUID courseId) {
        PlanResponse plan = service.active(userId, courseId);
        JsonNode body = plan == null ? objectMapper.nullNode() : objectMapper.valueToTree(plan);
        return ResponseEntity.ok(body);
    }

    @PatchMapping("/plan-tasks/{taskId}")
    public TaskResponse patchTask(@RequestAttribute(UserContextFilter.USER_ID_ATTR) UUID userId,
                                  @PathVariable UUID taskId,
                                  @Valid @RequestBody TaskPatchRequest request) {
        return service.patchTask(userId, taskId, request.status());
    }
}
