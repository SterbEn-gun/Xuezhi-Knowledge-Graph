# 前端交接与联调清单

## 当前状态

本地分支：feat/frontend-learning-workspace。仅修改 apps/web 和本文件。没有后端代码、模型密钥或线上数据变更。

默认本地演示可完整走：进入学生空间 → 资料上传状态 → 知识图谱 → 问答引用 → 练习答错 → 前置缺口 → 计划 → 教师热力图与下发。真实后端尚未实现，不能宣称真实 AI 链路联调通过。

## 前后端需确认的契约

指南中的上传、SSE、答卷字段已保留；其余字段只是前端提案，后端导出 OpenAPI 后生成类型。

1. 登录返回 user 与 access_token；注册成功后登录。refresh token 生命周期和刷新接口未定义，目前 401 回登录。
2. 课程列表及资料列表使用分页 items；指南缺失 GET /courses/{id}/materials，本前端需要后端补充。当前首屏取 size=100，超过 100 条需补分页 UI。
3. graph.nodes 需要 id/name/summary/p_mastery/difficulty/sources；若掌握度走独立接口，需在 api/index.ts 合并。depends_on 箭头从后继指向前置，confidence<0.5 不画。
4. chunks 列表当前引用适配为 Source，包含 chunk_id/page_no/heading/snippet；指南 DB 的 id/content/heading_path 需后端明确映射。可选 file_url 必须是服务端签名访问地址。缺少页内坐标/字符映射，暂不声称 PDF 画布内高亮。
5. /quiz/generate 的异步状态、任务 id 与 session_id 未冻结。当前适配器假设返回 session_id 后 GET /quiz/{id} 可读；后端实施异步任务后需统一 pending/failed/ready 与轮询契约，不能阻塞等 AI。
6. /plans/generate 返回 Plan；/plans/active 支持 course_id，空计划返回 null。实际异步返回形式需确认。
7. 教师 overview 需要 students/weak_points/distribution/assignments；下发字段为 title/due_at/quiz_config。学生作业列表 API 尚缺，需后端确认后补收取页面。
8. 报告生成、知识点合并、补边接口详细 schema 缺失，本次未编造这些真实接口行为。
9. SSE 支持 token/citations/done/error，必须收到 done 才视为完成；已支持 UTF-8 跨块、多行 data、CRLF 和主动停止。

## 本地演示路径（约 3 分钟）

1. 学生模式进入数据结构课程，查看统计。
2. 上传 TXT，看到模拟状态变成就绪。说明这是前端演示，不进行真实文件解析。
3. 图谱索引点中序遍历，查看出处和递归前置关系。
4. 问答点击“为什么二叉搜索树的中序遍历有序”，查看 S1 第 42 页片段。
5. 默认 5 题，前两题答错，其余填写 根 / 根左右 / 7；提交后查看 60 分与归因。
6. 生成计划，看到“补齐前置：递归思想”，勾选后刷新仍保留。
7. 退出，教师模式进入班级概览，查看热力图并下发练习。

## 后续验收

- 接上真实登录、文件解析、图谱、SSE、组卷/判分、计划接口，测试空账号与过期账号。
- 由后端提供课程隔离与角色鉴权；前端路由控制不构成服务端授权。
- 按指南真实样例做 OCR、引用正确率和出题判分评测。
- 提供实际 PDF 与文本坐标完成 PDF.js 高亮，确认真实长任务轮询协议。
- 完成学生作业收取与后端异步周报后再验收全部 12 项 MVP；当前报告页提供掌握度快照及打印。
