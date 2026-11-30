package com.xuezhi.plan.domain;

/**
 * 规划用的知识点视图（对应 Python 的 KpNode）。
 *
 * @param id          知识点 UUID 字符串
 * @param name        展示名
 * @param difficulty  1–5，目前不参与打分，留给二期
 * @param mastery     掌握度 0–1，没有记录就是 0
 * @param examWeight  0–1，一期恒为 0（二期接「重点标记」）
 */
public record KpNode(
        String id,
        String name,
        int difficulty,
        double mastery,
        double examWeight) {

    public static KpNode of(String id, String name, double mastery) {
        return new KpNode(id, name, 3, mastery, 0.0);
    }
}
