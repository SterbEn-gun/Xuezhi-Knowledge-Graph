package com.xuezhi.plan.service;

import com.xuezhi.plan.api.ApiDtos.DayResponse;
import com.xuezhi.plan.api.ApiDtos.GenerateRequest;
import com.xuezhi.plan.api.ApiDtos.PlanResponse;
import com.xuezhi.plan.api.ApiDtos.ProgressResponse;
import com.xuezhi.plan.api.ApiDtos.TaskResponse;
import com.xuezhi.plan.api.ApiException;
import com.xuezhi.plan.domain.DepEdge;
import com.xuezhi.plan.domain.KpNode;
import com.xuezhi.plan.domain.PlanBuilder;
import com.xuezhi.plan.domain.PlanResult;
import com.xuezhi.plan.domain.PlannedTask;
import com.xuezhi.plan.repo.PlanRepository;
import com.xuezhi.plan.repo.PlanRepository.PlanRow;
import com.xuezhi.plan.repo.PlanRepository.TaskRow;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.UUID;

/**
 * 计划域的业务编排：读图 → 调算法 → 落库 → 组装响应。
 */
@Service
public class PlanService {

    private final PlanRepository repo;

    public PlanService(PlanRepository repo) {
        this.repo = repo;
    }

    @Transactional
    public PlanResponse generate(UUID userId, GenerateRequest req) {
        if (!repo.ownsCourse(req.courseId(), userId)) {
            throw ApiException.courseNotFound();
        }
        LocalDate today = LocalDate.now();
        if (req.examDate().isBefore(today)) {
            throw ApiException.examDateInvalid("考试日期不能早于今天：" + req.examDate());
        }

        int dailyMinutes = req.dailyMinutes() == null ? 60 : req.dailyMinutes();
        List<KpNode> nodes = repo.loadNodes(req.courseId(), userId);
        List<DepEdge> edges = repo.loadEdges(req.courseId());
        List<String> focus = req.focusKpIds() == null
                ? List.of()
                : req.focusKpIds().stream().map(UUID::toString).toList();

        PlanResult result = PlanBuilder.build(nodes, edges, today, req.examDate(), dailyMinutes, focus);

        UUID planId = UUID.randomUUID();
        repo.archiveActive(userId, req.courseId());
        repo.insertPlan(planId, userId, req.courseId(), req.examDate(), dailyMinutes,
                result.totalMinutes(), result.message());

        Map<String, String> names = new HashMap<>();
        nodes.forEach(node -> names.put(node.id(), node.name()));

        List<TaskRow> rows = new ArrayList<>(result.tasks().size());
        for (PlannedTask task : result.tasks()) {
            UUID taskId = UUID.randomUUID();
            repo.insertTask(taskId, planId, task.kpId(), task.title(), task.estMinutes(),
                    task.dueDate(), task.kindName(), task.reason(), task.sortOrder());
            rows.add(new TaskRow(taskId, planId, UUID.fromString(task.kpId()),
                    names.get(task.kpId()), task.title(), task.estMinutes(), task.dueDate(),
                    "todo", task.kindName(), task.reason(), task.sortOrder()));
        }

        return assemble(planId, req.courseId(), req.examDate(), dailyMinutes, "active",
                result.message(), result.totalMinutes(), rows);
    }

    @Transactional(readOnly = true)
    public PlanResponse active(UUID userId, UUID courseId) {
        return repo.findActive(userId, courseId)
                .map(plan -> assemble(plan, repo.findTasks(plan.id())))
                .orElse(null);
    }

    @Transactional
    public TaskResponse patchTask(UUID userId, UUID taskId, String status) {
        if (!repo.updateTaskStatus(taskId, userId, status)) {
            throw ApiException.taskNotFound();
        }
        TaskRow row = repo.findTask(taskId).orElseThrow(ApiException::taskNotFound);
        return toTask(row);
    }

    // ------------------------------------------------------------------ //

    private PlanResponse assemble(PlanRow plan, List<TaskRow> rows) {
        return assemble(plan.id(), plan.courseId(), plan.examDate(), plan.dailyMinutes(),
                plan.status(), plan.message(), plan.totalMinutes(), rows);
    }

    private PlanResponse assemble(UUID id, UUID courseId, LocalDate examDate, int dailyMinutes,
                                  String status, String message, int totalMinutes,
                                  List<TaskRow> rows) {
        Map<LocalDate, List<TaskRow>> byDay = new TreeMap<>();
        for (TaskRow row : rows) {
            byDay.computeIfAbsent(row.dueDate(), key -> new ArrayList<>()).add(row);
        }

        List<DayResponse> days = byDay.entrySet().stream()
                .map(entry -> new DayResponse(
                        entry.getKey(),
                        entry.getValue().stream().mapToInt(TaskRow::estMinutes).sum(),
                        entry.getValue().stream().map(this::toTask).toList()))
                .toList();

        int done = (int) rows.stream().filter(r -> "done".equals(r.status())).count();
        int skipped = (int) rows.stream().filter(r -> "skipped".equals(r.status())).count();
        int minutesLeft = rows.stream().filter(r -> "todo".equals(r.status()))
                .mapToInt(TaskRow::estMinutes).sum();
        ProgressResponse progress = new ProgressResponse(
                rows.size(), done, rows.size() - done - skipped, skipped, minutesLeft);

        return new PlanResponse(id, courseId, examDate, dailyMinutes, status, message,
                totalMinutes, days, progress);
    }

    private TaskResponse toTask(TaskRow row) {
        return new TaskResponse(row.id(), row.kpId(), row.kpName(), row.title(),
                row.estMinutes(), row.dueDate(), row.status(), row.kind(),
                row.reason(), row.sortOrder());
    }
}
