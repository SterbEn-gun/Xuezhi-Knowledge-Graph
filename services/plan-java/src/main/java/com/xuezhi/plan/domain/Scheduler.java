package com.xuezhi.plan.domain;

import java.time.LocalDate;
import java.util.List;

/**
 * 排期与触发规则（对应 Python 的 scheduler.py），全部是静态纯函数。
 */
public final class Scheduler {

    /** 同一知识点连续答错这么多次 → 触发前置插入 */
    public static final int REMEDIAL_CONSECUTIVE_WRONG = 2;
    /** 观察窗口内至少做这么多题，才判定「没有进步」 */
    public static final int REMEDIAL_MIN_ATTEMPTS = 3;

    private Scheduler() {
    }

    /** 计划从明天开始，今天留给用户自己安排。 */
    public static LocalDate scheduleStart(LocalDate today) {
        return today.plusDays(1);
    }

    /**
     * 按每日可用分钟数把任务铺到日期上，且不越过考前一天。
     *
     * <p>严格装箱：一天放不下就整天推到下一天；单条任务本身超过预算时独占一天。
     */
    public static void assignDates(List<PlannedTask> tasks, LocalDate start,
                                   int dailyMinutes, LocalDate lastDay) {
        if (tasks == null || tasks.isEmpty()) {
            return;
        }
        int daily = Math.max(1, dailyMinutes);

        LocalDate lastAllowed = lastDay.isAfter(start) ? lastDay.minusDays(1) : start;
        if (lastAllowed.isBefore(start)) {
            lastAllowed = start;
        }

        LocalDate current = start;
        int used = 0;
        for (PlannedTask task : tasks) {
            if (used > 0 && used + task.estMinutes() > daily && current.isBefore(lastAllowed)) {
                current = current.plusDays(1);
                used = 0;
            }
            task.assignDueDate(current.isAfter(lastAllowed) ? lastAllowed : current);
            used += task.estMinutes();
        }
    }

    /**
     * F5.4 的触发条件（满足其一）：
     * 同一知识点连续答错 ≥ 2 次；或最近 7 天做过 ≥ 3 题但掌握度没提升。
     */
    public static boolean shouldInsertRemedial(int consecutiveWrong,
                                               int attemptsInWindow,
                                               boolean improvedInWindow) {
        if (consecutiveWrong >= REMEDIAL_CONSECUTIVE_WRONG) {
            return true;
        }
        return attemptsInWindow >= REMEDIAL_MIN_ATTEMPTS && !improvedInWindow;
    }
}
