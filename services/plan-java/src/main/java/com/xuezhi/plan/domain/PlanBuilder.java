package com.xuezhi.plan.domain;

import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;
import java.util.Set;

/**
 * 学习计划核心算法（Python 版 {@code planner.py} 的 1:1 移植）。
 *
 * <p>纯函数，不碰数据库、不调模型，可以直接单测。
 *
 * <p>流程：选点 → 补前置 → 打分 → 拓扑排序 → 按容量裁剪 → 按日分桶。
 *
 * <p>排序的 tie-break 必须和 Python 版一致（分数 → 名字 → id），否则两边对拍会
 * 在「同分」这种正常情况上误报。
 */
public final class PlanBuilder {

    public static final double MIN_EDGE_CONFIDENCE = 0.5;
    public static final double MASTERED_THRESHOLD = 0.8;
    public static final double WEAK_THRESHOLD = 0.45;
    public static final int DEFAULT_MINUTES_PER_KP = 22;

    private static final int MAX_PREREQ_DEPTH = 5;
    private static final double W_MASTERY = 0.5;
    private static final double W_DEPENDENTS = 0.3;
    private static final double W_EXAM = 0.2;

    private final Map<String, KpNode> known = new LinkedHashMap<>();
    private final Map<String, Set<String>> prereqs = new HashMap<>();
    private final Map<String, Integer> dependents = new HashMap<>();

    private PlanBuilder(List<KpNode> nodes, List<DepEdge> edges) {
        for (KpNode node : nodes) {
            known.put(node.id(), node);
            dependents.put(node.id(), 0);
        }
        for (DepEdge edge : edges) {
            if (edge.confidence() < MIN_EDGE_CONFIDENCE) {
                continue;
            }
            if (!known.containsKey(edge.sourceId()) || !known.containsKey(edge.targetId())) {
                continue;
            }
            prereqs.computeIfAbsent(edge.sourceId(), k -> new LinkedHashSet<>())
                    .add(edge.targetId());
            dependents.merge(edge.targetId(), 1, Integer::sum);
        }
    }

    public static PlanResult build(List<KpNode> nodes, List<DepEdge> edges,
                                   LocalDate today, LocalDate examDate, int dailyMinutes,
                                   List<String> focusKpIds) {
        return build(nodes, edges, today, examDate, dailyMinutes, focusKpIds, DEFAULT_MINUTES_PER_KP);
    }

    public static PlanResult build(List<KpNode> nodes, List<DepEdge> edges,
                                   LocalDate today, LocalDate examDate, int dailyMinutes,
                                   List<String> focusKpIds, int minutesPerKp) {
        return new PlanBuilder(nodes, edges)
                .plan(today, examDate, dailyMinutes, focusKpIds, minutesPerKp);
    }

    // ------------------------------------------------------------------ //

    private PlanResult plan(LocalDate today, LocalDate examDate, int dailyMinutes,
                            List<String> focusKpIds, int minutesPerKp) {
        if (known.isEmpty()) {
            return empty("课程里还没有知识点，先上传资料并完成抽取");
        }

        Set<String> selected = select(focusKpIds);
        if (selected.isEmpty()) {
            return empty("这门课的知识点都已掌握，没有需要安排的内容");
        }

        selected = closeOverPrereqs(selected);
        Map<String, Double> scores = scores(selected);
        TopoResult topo = topoOrder(selected, scores);
        int picked = topo.order().size();

        long between = ChronoUnit.DAYS.between(today, examDate);
        int days = (int) Math.max(1, between);
        int capacity = days * dailyMinutes;
        int limit = capacity <= 0 ? 0 : Math.max(1, capacity / minutesPerKp);

        List<String> order = topo.order();
        boolean truncated = false;
        if (limit == 0) {
            order = List.of();
            truncated = true;
        } else if (order.size() > limit) {
            order = order.subList(0, limit);
            truncated = true;
        }

        List<PlannedTask> tasks = new ArrayList<>(order.size());
        for (int i = 0; i < order.size(); i++) {
            KpNode node = known.get(order.get(i));
            tasks.add(new PlannedTask(node.id(), title(node), minutesPerKp, reason(node),
                    PlannedTask.Kind.LEARN, i));
        }
        Scheduler.assignDates(tasks, Scheduler.scheduleStart(today), dailyMinutes, examDate);

        int total = tasks.size() * minutesPerKp;
        String message = message(truncated, days, capacity, tasks.size(), picked, total, examDate);
        int excluded = (int) known.values().stream()
                .filter(n -> n.mastery() >= MASTERED_THRESHOLD)
                .count();

        return new PlanResult(tasks, total, days, truncated, message, excluded, topo.stuck());
    }

    private static PlanResult empty(String message) {
        return new PlanResult(List.of(), 0, 0, false, message, 0, List.of());
    }

    private String message(boolean truncated, int days, int capacity, int taskCount,
                            int picked, int total, LocalDate examDate) {
        if (truncated) {
            return String.format(
                    "时间紧张：到 %s 只有 %d 天、共 %d 分钟，已优先覆盖前 %d 个知识点（共 %d 个）",
                    examDate, days, capacity, taskCount, picked);
        }
        if (days <= 1) {
            return "考试就在眼前：计划压缩到今天和明天，优先看掌握度最低的知识点";
        }
        return String.format("已排 %d 个知识点，共 %d 分钟，覆盖到 %s", taskCount, total, examDate);
    }

    /** 指定重点就只排重点，否则排所有未掌握的。 */
    private Set<String> select(List<String> focusKpIds) {
        Set<String> selected = new LinkedHashSet<>();
        if (focusKpIds != null && !focusKpIds.isEmpty()) {
            for (String id : focusKpIds) {
                if (known.containsKey(id)) {
                    selected.add(id);
                }
            }
            return selected;
        }
        for (KpNode node : known.values()) {
            if (node.mastery() < MASTERED_THRESHOLD) {
                selected.add(node.id());
            }
        }
        return selected;
    }

    /** BFS 把未掌握的前置补进计划，最多 MAX_PREREQ_DEPTH 层。 */
    private Set<String> closeOverPrereqs(Set<String> selected) {
        Set<String> result = new LinkedHashSet<>(selected);
        List<Object[]> frontier = new ArrayList<>();
        for (String id : selected) {
            frontier.add(new Object[]{id, 0});
        }
        while (!frontier.isEmpty()) {
            Object[] item = frontier.remove(frontier.size() - 1);
            String kp = (String) item[0];
            int depth = (Integer) item[1];
            if (depth >= MAX_PREREQ_DEPTH) {
                continue;
            }
            for (String pre : prereqs.getOrDefault(kp, Set.of())) {
                if (result.contains(pre) || known.get(pre).mastery() >= MASTERED_THRESHOLD) {
                    continue;
                }
                result.add(pre);
                frontier.add(new Object[]{pre, depth + 1});
            }
        }
        return result;
    }

    private Map<String, Double> scores(Set<String> selected) {
        int maxDep = dependents.values().stream().mapToInt(Integer::intValue).max().orElse(0);
        if (maxDep <= 0) {
            maxDep = 1;
        }
        Map<String, Double> out = new HashMap<>();
        for (String id : selected) {
            KpNode node = known.get(id);
            double score = W_MASTERY * (1 - node.mastery())
                    + W_DEPENDENTS * (dependents.getOrDefault(id, 0) / (double) maxDep)
                    + W_EXAM * node.examWeight();
            out.put(id, score);
        }
        return out;
    }

    /** 同分排序必须稳定：分数降序 → 名字升序 → id 升序。 */
    private Comparator<String> byPriority(Map<String, Double> scores) {
        return (a, b) -> {
            int byScore = Double.compare(scores.getOrDefault(b, 0.0), scores.getOrDefault(a, 0.0));
            if (byScore != 0) {
                return byScore;
            }
            int byName = known.get(a).name().compareTo(known.get(b).name());
            if (byName != 0) {
                return byName;
            }
            return a.compareTo(b);
        };
    }

    private TopoResult topoOrder(Set<String> selected, Map<String, Double> scores) {
        Comparator<String> priority = byPriority(scores);
        Map<String, Integer> indegree = new HashMap<>();
        Map<String, List<String>> children = new HashMap<>();
        for (String id : selected) {
            indegree.put(id, 0);
        }
        for (String id : selected) {
            for (String pre : prereqs.getOrDefault(id, Set.of())) {
                if (!selected.contains(pre)) {
                    continue;
                }
                indegree.merge(id, 1, Integer::sum);
                children.computeIfAbsent(pre, k -> new ArrayList<>()).add(id);
            }
        }

        PriorityQueue<String> ready = new PriorityQueue<>(priority);
        for (String id : selected) {
            if (indegree.get(id) == 0) {
                ready.add(id);
            }
        }

        List<String> order = new ArrayList<>(selected.size());
        while (!ready.isEmpty()) {
            String id = ready.poll();
            order.add(id);
            for (String child : children.getOrDefault(id, List.of())) {
                if (indegree.merge(child, -1, Integer::sum) == 0) {
                    ready.add(child);
                }
            }
        }

        Set<String> placed = new HashSet<>(order);
        List<String> stuck = selected.stream()
                .filter(id -> !placed.contains(id))
                .sorted(priority)
                .toList();
        if (!stuck.isEmpty()) {
            order.addAll(stuck);
        }
        return new TopoResult(List.copyOf(order), stuck);
    }

    private static String title(KpNode node) {
        String verb = node.mastery() >= WEAK_THRESHOLD ? "复习" : "学习";
        return verb + "「" + node.name() + "」";
    }

    private String reason(KpNode node) {
        List<String> parts = new ArrayList<>();
        parts.add(String.format("掌握度 %.2f", node.mastery()));
        int dep = dependents.getOrDefault(node.id(), 0);
        if (dep > 0) {
            parts.add("且被 " + dep + " 个知识点依赖");
        }
        if (node.examWeight() >= 0.6) {
            parts.add("且在重点范围内");
        }
        return String.join("，", parts);
    }

    private record TopoResult(List<String> order, List<String> stuck) {
    }
}
