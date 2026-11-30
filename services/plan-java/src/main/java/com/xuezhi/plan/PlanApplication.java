package com.xuezhi.plan;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * 学智图谱 · 学习计划服务。
 *
 * <p>只负责 plan 域：三张表（study_plans / plan_tasks / kp_attempts）+ 三个接口。
 * 其余模块（认证、解析、问答、出题）仍在 Python 那边，通过同一个 Postgres 共享数据。
 */
@SpringBootApplication
public class PlanApplication {

    public static void main(String[] args) {
        SpringApplication.run(PlanApplication.class, args);
    }
}
