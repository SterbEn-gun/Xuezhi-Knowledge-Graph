package com.xuezhi.plan.domain;

import org.junit.jupiter.api.Test;

import java.time.LocalDate;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 算法单测：和 Python 版 {@code tests/test_planner.py} 一一对应。
 *
 * <p>两边都通过，说明移植没走样；只跑一边不算数。
 */
class PlanBuilderTest {

    private static final LocalDate TODAY = LocalDate.of(2026, 12, 1);
    private static final LocalDate EXAM = LocalDate.of(2026, 12, 8);

    private static List<KpNode> nodes() {
        return List.of(
                KpNode.of("rec", "递归思想", 0.20),
                KpNode.of("tree", "二叉树遍历", 0.30),
                KpNode.of("mid", "中序遍历", 0.28),
                KpNode.of("bst", "二叉搜索树", 0.70));
    }

    private static List<DepEdge> edges() {
        return List.of(
                DepEdge.of("tree", "rec"),
                DepEdge.of("mid", "tree"),
                DepEdge.of("bst", "mid"));
    }

    private static List<String> ids(PlanResult result) {
        return result.tasks().stream().map(PlannedTask::kpId).toList();
    }

    @Test
    void prerequisiteAlwaysScheduledFirst() {
        PlanResult result = PlanBuilder.build(nodes(), edges(), TODAY, EXAM, 60, null);
        List<String> order = ids(result);
        assertTrue(order.indexOf("rec") < order.indexOf("tree"), "递归必须在树之前");
        assertTrue(order.indexOf("tree") < order.indexOf("mid"), "树必须在遍历之前");
        assertTrue(order.indexOf("mid") < order.indexOf("bst"), "中序必须在二叉搜索树之前");
    }

    @Test
    void masteredKnowledgePointIsSkipped() {
        List<KpNode> input = List.of(KpNode.of("a", "已掌握", 0.92), KpNode.of("b", "没掌握", 0.2));
        PlanResult result = PlanBuilder.build(input, List.of(), TODAY, EXAM, 60, null);
        assertEquals(List.of("b"), ids(result));
        assertEquals(1, result.excludedMastered());
    }

    @Test
    void focusPullsInMissingPrerequisites() {
        PlanResult result = PlanBuilder.build(nodes(), edges(), TODAY, EXAM, 60, List.of("mid"));
        assertEquals(List.of("rec", "tree", "mid"), ids(result));
    }

    @Test
    void capacityTruncationWhenTimeIsShort() {
        PlanResult result = PlanBuilder.build(nodes(), edges(), TODAY, TODAY.plusDays(1), 60, null);
        assertTrue(result.truncated());
        assertEquals(2, result.tasks().size());
        assertTrue(result.message().contains("时间紧张"));
    }

    @Test
    void cycleDoesNotHangOrDropNodes() {
        List<KpNode> input = List.of(KpNode.of("x", "X", 0.2), KpNode.of("y", "Y", 0.2));
        List<DepEdge> cyclic = List.of(DepEdge.of("x", "y"), DepEdge.of("y", "x"));
        PlanResult result = PlanBuilder.build(input, cyclic, TODAY, EXAM, 120, null);
        assertEquals(Set.of("x", "y"), new HashSet<>(ids(result)));
        assertEquals(2, result.droppedForCycle().size());
    }

    @Test
    void datesNeverPassTheDayBeforeExam() {
        PlanResult result = PlanBuilder.build(nodes(), edges(), TODAY, EXAM, 30, null);
        LocalDate lastAllowed = EXAM.minusDays(1);
        for (PlannedTask task : result.tasks()) {
            assertFalse(task.dueDate().isAfter(lastAllowed), "任务不能排到考前一天之后");
        }
    }

    @Test
    void assignDatesRespectsDailyBudget() {
        List<PlannedTask> tasks = new java.util.ArrayList<>();
        for (int i = 0; i < 5; i++) {
            tasks.add(new PlannedTask("k" + i, "T" + i, 22, "", PlannedTask.Kind.LEARN, i));
        }
        LocalDate start = TODAY;
        Scheduler.assignDates(tasks, start, 60, start.plusDays(10));

        Map<LocalDate, Integer> perDay = new HashMap<>();
        for (PlannedTask task : tasks) {
            perDay.merge(task.dueDate(), task.estMinutes(), Integer::sum);
        }
        assertTrue(perDay.size() >= 2, "5 条 22 分钟的任务不该全挤在一天");
        assertTrue(perDay.values().stream().mapToInt(Integer::intValue).max().orElse(0) <= 60 + 22,
                "单条任务不可拆分，允许最后一条略微超出");
    }

    @Test
    void assignDatesClampsToDayBeforeExam() {
        List<PlannedTask> tasks = new java.util.ArrayList<>();
        for (int i = 0; i < 5; i++) {
            tasks.add(new PlannedTask("k" + i, "T" + i, 22, "", PlannedTask.Kind.LEARN, i));
        }
        LocalDate start = TODAY;
        Scheduler.assignDates(tasks, start, 60, start.plusDays(1));
        for (PlannedTask task : tasks) {
            assertEquals(start, task.dueDate());
        }
    }

    @Test
    void remedialTriggers() {
        assertTrue(Scheduler.shouldInsertRemedial(2, 2, true), "连续答错 2 次要触发");
        assertTrue(Scheduler.shouldInsertRemedial(0, 3, false), "7 天 3 题没进步要触发");
        assertFalse(Scheduler.shouldInsertRemedial(1, 3, true), "只错 1 次且有进步不触发");
    }

    @Test
    void reasonIsHumanReadable() {
        PlanResult result = PlanBuilder.build(nodes(), edges(), TODAY, EXAM, 60, null);
        String midReason = result.tasks().stream()
                .filter(t -> t.kpId().equals("mid"))
                .findFirst().map(PlannedTask::reason).orElseThrow();
        assertTrue(midReason.startsWith("掌握度 0.28"), "reason 要能直接显示：" + midReason);

        String treeReason = result.tasks().stream()
                .filter(t -> t.kpId().equals("tree"))
                .findFirst().map(PlannedTask::reason).orElseThrow();
        assertTrue(treeReason.contains("被"), "被依赖数要出现在 reason 里：" + treeReason);
    }
}
