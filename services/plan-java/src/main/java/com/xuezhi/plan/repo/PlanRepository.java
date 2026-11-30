package com.xuezhi.plan.repo;

import com.xuezhi.plan.domain.DepEdge;
import com.xuezhi.plan.domain.KpNode;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

import java.sql.Date;
import java.time.LocalDate;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/**
 * 计划域的数据访问。
 *
 * <p>用 JdbcTemplate 而不是 JPA：SQL 显式、和 Python 那边的表结构一一对应，
 * 也不需要维护一套 Entity 映射（双 ORM 是混语言最容易翻车的地方）。
 *
 * <p>只写自己这三张表；knowledge_points / kp_edges / user_kp_mastery 只读。
 */
@Repository
public class PlanRepository {

    private final JdbcTemplate jdbc;

    public PlanRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public record PlanRow(UUID id, UUID courseId, LocalDate examDate, int dailyMinutes,
                          String status, String message, int totalMinutes) {
    }

    public record TaskRow(UUID id, UUID planId, UUID kpId, String kpName, String title,
                          int estMinutes, LocalDate dueDate, String status, String kind,
                          String reason, int sortOrder) {
    }

    private static final RowMapper<PlanRow> PLAN_MAPPER = (rs, i) -> new PlanRow(
            UUID.fromString(rs.getString("id")),
            UUID.fromString(rs.getString("course_id")),
            rs.getDate("exam_date").toLocalDate(),
            rs.getInt("daily_minutes"),
            rs.getString("status"),
            rs.getString("message"),
            rs.getInt("total_minutes"));

    private static final RowMapper<TaskRow> TASK_MAPPER = (rs, i) -> new TaskRow(
            UUID.fromString(rs.getString("id")),
            UUID.fromString(rs.getString("plan_id")),
            rs.getString("kp_id") == null ? null : UUID.fromString(rs.getString("kp_id")),
            rs.getString("kp_name"),
            rs.getString("title"),
            rs.getInt("est_minutes"),
            rs.getDate("due_date").toLocalDate(),
            rs.getString("status"),
            rs.getString("kind"),
            rs.getString("reason"),
            rs.getInt("sort_order"));

    // ------------------------------------------------------------------ //
    // 只读：别人的表
    // ------------------------------------------------------------------ //

    public boolean ownsCourse(UUID courseId, UUID userId) {
        Integer count = jdbc.queryForObject(
                "select count(*) from courses where id = ? and owner_id = ?",
                Integer.class, courseId, userId);
        return count != null && count > 0;
    }

    public List<KpNode> loadNodes(UUID courseId, UUID userId) {
        return jdbc.query("""
                select kp.id, kp.name, coalesce(kp.difficulty, 3) as difficulty,
                       coalesce(m.p_mastery, 0) as mastery
                from knowledge_points kp
                left join user_kp_mastery m
                       on m.kp_id = kp.id and m.user_id = ?
                where kp.course_id = ?
                """,
                (rs, i) -> new KpNode(
                        rs.getString("id"),
                        rs.getString("name"),
                        rs.getInt("difficulty"),
                        rs.getDouble("mastery"),
                        0.0),
                userId, courseId);
    }

    public List<DepEdge> loadEdges(UUID courseId) {
        return jdbc.query("""
                select source_id, target_id, coalesce(confidence, 1) as confidence
                from kp_edges
                where course_id = ? and type = 'depends_on'
                """,
                (rs, i) -> new DepEdge(
                        rs.getString("source_id"),
                        rs.getString("target_id"),
                        rs.getDouble("confidence")),
                courseId);
    }

    // ------------------------------------------------------------------ //
    // 写：自己的三张表
    // ------------------------------------------------------------------ //

    public void archiveActive(UUID userId, UUID courseId) {
        jdbc.update("""
                update study_plans
                   set status = 'archived', updated_at = current_timestamp
                 where user_id = ? and course_id = ? and status = 'active'
                """, userId, courseId);
    }

    public void insertPlan(UUID id, UUID userId, UUID courseId, LocalDate examDate,
                           int dailyMinutes, int totalMinutes, String message) {
        jdbc.update("""
                insert into study_plans
                    (id, user_id, course_id, exam_date, daily_minutes,
                     status, total_minutes, message, created_at, updated_at)
                values (?, ?, ?, ?, ?, 'active', ?, ?, current_timestamp, current_timestamp)
                """, id, userId, courseId, Date.valueOf(examDate), dailyMinutes, totalMinutes, message);
    }

    public void insertTask(UUID id, UUID planId, String kpId, String title, int estMinutes,
                           LocalDate dueDate, String kind, String reason, int sortOrder) {
        jdbc.update("""
                insert into plan_tasks
                    (id, plan_id, kp_id, title, est_minutes, due_date,
                     status, kind, reason, sort_order, created_at)
                values (?, ?, ?, ?, ?, ?, 'todo', ?, ?, ?, current_timestamp)
                """, id, planId, UUID.fromString(kpId), title, estMinutes,
                Date.valueOf(dueDate), kind, reason, sortOrder);
    }

    public Optional<PlanRow> findActive(UUID userId, UUID courseId) {
        String sql = "select id, course_id, exam_date, daily_minutes, status, message, total_minutes "
                + "from study_plans where user_id = ? and status = 'active'"
                + (courseId != null ? " and course_id = ?" : "")
                + " order by created_at desc limit 1";
        List<PlanRow> rows = courseId != null
                ? jdbc.query(sql, PLAN_MAPPER, userId, courseId)
                : jdbc.query(sql, PLAN_MAPPER, userId);
        return rows.stream().findFirst();
    }

    public List<TaskRow> findTasks(UUID planId) {
        return jdbc.query("""
                select t.id, t.plan_id, t.kp_id, kp.name as kp_name, t.title, t.est_minutes,
                       t.due_date, t.status, t.kind, t.reason, t.sort_order
                from plan_tasks t
                left join knowledge_points kp on kp.id = t.kp_id
                where t.plan_id = ?
                order by t.due_date, t.sort_order
                """, TASK_MAPPER, planId);
    }

    public Optional<TaskRow> findTask(UUID taskId) {
        List<TaskRow> rows = jdbc.query("""
                select t.id, t.plan_id, t.kp_id, kp.name as kp_name, t.title, t.est_minutes,
                       t.due_date, t.status, t.kind, t.reason, t.sort_order
                from plan_tasks t
                left join knowledge_points kp on kp.id = t.kp_id
                where t.id = ?
                """, TASK_MAPPER, taskId);
        return rows.stream().findFirst();
    }

    public boolean updateTaskStatus(UUID taskId, UUID userId, String status) {
        int updated = jdbc.update("""
                update plan_tasks
                   set status = ?
                 where id = ?
                   and plan_id in (select id from study_plans where user_id = ?)
                """, status, taskId, userId);
        return updated > 0;
    }
}
