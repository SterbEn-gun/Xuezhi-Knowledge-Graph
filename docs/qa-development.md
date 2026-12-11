# QA 开发说明

后端统一在 apps/api。当前的完整接口、权限、存储与队友契约请以 [后端交付说明](backend-delivery.md) 为准。旧的共享 QA_ACCESS_TOKEN 已取消。

## 离线样例启动

在仓库根目录运行：

```powershell
$env:DEMO_MODE='1'
.\apps\api\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir apps/api --host 127.0.0.1 --port 8080
```

打开 http://127.0.0.1:8080/docs 。POST /api/v1/qa/ask：

```json
{"course_id":"demo-ds","question":"为什么二叉搜索树的中序遍历能得到有序序列？"}
```

DEMO_MODE=1 使用 fixtures/qa_notes.txt 与 qa_chunks.json，返回明确标记的样例摘录；不调用在线模型。样例 page_no=1 为演示笔记，不是教材页码。没有依据则固定拒答。

SSE 顺序：token（text）、citations（sources）、done（answer_id/refused/demo_mode/usage）；失败时以 error 结束。前端必须处理流中 error，不能只判断 HTTP 200。

## 真实模式

DEMO_MODE=0，登录取得 JWT，并有课程访问权限。请求 course_id 为真实课程 UUID，可选 kp_id 为该课程知识点 UUID。真实答案会持久化，可通过 POST /qa/feedback 提交本人反馈。

资料格式、Chroma v1/v2、模型配置、距离分数与队友接口契约见后端交付说明。词项规则重排目前不是 bge-reranker；阈值需要实际样例校准。

## 验证

```powershell
.\apps\api\.venv\Scripts\python.exe -m pytest apps/api/tests -q
```

真实 SQL 读取、向量 HTTP 协议、融合与模型链路已通过替身测试；真实 PostgreSQL/Chroma/Ollama/在线模型的联合验收仍待服务与资料就绪。未实施在线模型计费调用。
