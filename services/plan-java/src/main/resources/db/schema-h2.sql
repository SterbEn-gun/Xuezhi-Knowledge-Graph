-- 本地开发用的最小 schema（H2 内存库，PostgreSQL 兼容模式）
-- 三张只读表（属于别人）+ 三张本服务自己的表。
-- 生产环境不跑这个文件，直接连 Python 迁移建好的 Postgres。

create table if not exists courses (
    id uuid primary key,
    owner_id uuid not null,
    title varchar(200)
);

create table if not exists knowledge_points (
    id uuid primary key,
    course_id uuid not null,
    name varchar(200) not null,
    difficulty int default 3
);

create table if not exists kp_edges (
    id uuid primary key,
    course_id uuid not null,
    source_id uuid not null,
    target_id uuid not null,
    type varchar(16) not null,
    confidence double precision default 1
);

create table if not exists user_kp_mastery (
    user_id uuid not null,
    kp_id uuid not null,
    p_mastery double precision default 0,
    primary key (user_id, kp_id)
);

create table if not exists study_plans (
    id uuid primary key,
    user_id uuid not null,
    course_id uuid not null,
    exam_date date not null,
    daily_minutes int not null default 60,
    status varchar(16) not null default 'active',
    total_minutes int not null default 0,
    message varchar(1000),
    created_at timestamp with time zone not null default current_timestamp,
    updated_at timestamp with time zone not null default current_timestamp
);

create table if not exists plan_tasks (
    id uuid primary key,
    plan_id uuid not null,
    kp_id uuid,
    title varchar(300) not null,
    est_minutes int not null default 22,
    due_date date not null,
    status varchar(16) not null default 'todo',
    kind varchar(16) not null default 'learn',
    reason varchar(500),
    sort_order int not null default 0,
    created_at timestamp with time zone not null default current_timestamp
);

create table if not exists kp_attempts (
    id uuid primary key,
    user_id uuid not null,
    course_id uuid not null,
    kp_id uuid not null,
    is_correct boolean not null,
    p_mastery double precision not null default 0,
    created_at timestamp with time zone not null default current_timestamp
);
