package com.xuezhi.plan.domain;

import java.time.LocalDate;

/**
 * 计划里的一条任务（对应 Python 的 PlannedTask）。
 *
 * <p>用可变字段而不是 record：排期阶段需要回填 dueDate。
 */
public final class PlannedTask {

    public enum Kind { LEARN, REVIEW, PREREQ }

    private final String kpId;
    private final String title;
    private final int estMinutes;
    private final String reason;
    private final Kind kind;
    private final int sortOrder;
    private LocalDate dueDate;

    public PlannedTask(String kpId, String title, int estMinutes, String reason,
                       Kind kind, int sortOrder) {
        this.kpId = kpId;
        this.title = title;
        this.estMinutes = estMinutes;
        this.reason = reason;
        this.kind = kind;
        this.sortOrder = sortOrder;
    }

    public String kpId() { return kpId; }
    public String title() { return title; }
    public int estMinutes() { return estMinutes; }
    public String reason() { return reason; }
    public Kind kind() { return kind; }
    public int sortOrder() { return sortOrder; }
    public LocalDate dueDate() { return dueDate; }

    public void assignDueDate(LocalDate date) { this.dueDate = date; }

    public String kindName() { return kind.name().toLowerCase(); }
}
