package com.xuezhi.plan.domain;

import java.util.List;

/**
 * 一次规划的结果（对应 Python 的 PlanResult）。
 *
 * @param tasks             按拓扑序排好的任务
 * @param totalMinutes      总时长
 * @param days              距考试天数
 * @param truncated         是否因为时间不够被裁剪
 * @param message           给用户看的一句话
 * @param excludedMastered  已掌握、因此没排进计划的知识点数
 * @param droppedForCycle   因 depends_on 成环被降级追加的节点
 */
public record PlanResult(
        List<PlannedTask> tasks,
        int totalMinutes,
        int days,
        boolean truncated,
        String message,
        int excludedMastered,
        List<String> droppedForCycle) {
}
