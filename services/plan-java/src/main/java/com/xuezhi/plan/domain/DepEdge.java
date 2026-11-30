package com.xuezhi.plan.domain;

/**
 * depends_on 边：source 依赖 target，即「学 source 之前要先学 target」。
 *
 * <p>方向写反，前端图谱就会画反 —— 这条约定在 Python 版、Java 版、SQL 三处必须一致。
 */
public record DepEdge(String sourceId, String targetId, double confidence) {

    public static DepEdge of(String sourceId, String targetId) {
        return new DepEdge(sourceId, targetId, 1.0);
    }
}
