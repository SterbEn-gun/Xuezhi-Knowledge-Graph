# 学智图谱 · 前后端联调版

本版整合小组的业务接口、知识图谱、资料问答和学习计划。网页与后端在同一端口运行，使用本机 SQLite 保存账号、课程和学习记录。所有演示操作都可以使用自行注册的账号。

## 快速启动

1. 解压整个压缩包。Windows 电脑安装 64 位 Python 3.12 后，双击 setup-windows.cmd。首次启动需联网安装依赖，已内置网页构建结果，无需安装 Node.js。
2. 以后双击 start-local.cmd 即可打开 http://127.0.0.1:5174/ 。使用时保留服务窗口。点击「还没有账号？注册」，昵称自定，密码为 10 至 128 位。仅在本机创建账号，不发送邮件。
3. 其他系统可用 Python 3.12 创建虚拟环境并激活，在项目根目录执行以下两条命令。

    python -m pip install -r requirements-local.txt
    python scripts/local.py --open

## 建议演示流程

1. 新建「数据结构」课程，上传根目录的「示例笔记.txt」。
2. 点击「查看片段」及「保存为知识点」，命名为「二叉搜索树」。在「知识图谱」中新建「中序遍历」，选中后添加前置知识点「二叉搜索树」。
3. 在「学习计划」选择考试日期和每天的可用时间，生成计划。勾选任务，刷新页面验证进度保留。
4. 打开「资料问答」，输入「中序遍历」，查看带有 [S1] 标记的原文，点击引用核对资料并提交反馈。
5. 教师端为可选演示。先注册一个专用教师测试账号，再在项目根目录执行下方命令，将末尾邮箱换成该测试账号。重新登录即可创建班级，用另一学生账号输入邀请码验证只读共享。

    .venv\Scripts\python.exe scripts/local.py --promote-teacher teacher@example.com

## 实现与分工

- 前端使用 Vue 3、TypeScript、Element Plus、AntV G6。后端使用 FastAPI、SQLAlchemy、Alembic。本地接口文档位于 http://127.0.0.1:5174/docs 。
- 小组仓库 https://github.com/SterbEn-gun/Xuezhi-Knowledge-Graph 。业务接口、图谱与 QA 来自 ellery-jpg 的 feat/api-graph-qa（71cdf89），计划算法来自 Zyh-Curious 的 feat/plan-worker-deploy（abc1fbd）。集成采用该分支的 Python 计划算法，没有另外启动 Java 服务。
- 本次工作包含前端交互、接口适配、登录与续期、课程资料列表、同步文本解析、来源定位、原文检索、计划存储、班级共享、本机启动及测试。原始设计文档和交接记录保留供参考，联调版的功能范围及运行方式以本说明为准。
- 资料支持 TXT、Markdown、文字版 PDF 及 DOCX，每份最多 20 MB。用户手工选择片段建立知识点。问答采用本地中文分词和 BM25 关键词检索，返回课程原文和出处。未启用外部大模型、向量服务、图片 OCR、自动知识抽取、自动出题、作业下发和自动周报。学习报告展示已有课程数据。
- 本地运行数据写入 data/local-integration，包含数据库、上传资料和本机密钥，请勿将运行后的数据目录对外提交。

## 验证与开发

测试环境为 Windows、Python 3.12 和 Edge。后端 33 项测试、前端 3 项单元测试均通过。另用独立临时库在浏览器验证了学生从注册到原文反馈的流程，以及教师建班、学生加入和只读权限。

- 后端测试在项目根目录执行 python -m pytest apps/api/tests -q 。
- 前端开发需要 Node.js 22.12+ 或 24 LTS 及 pnpm。在 apps/web 中执行 pnpm install --frozen-lockfile、pnpm test 和 pnpm build:local，重新构建联调网页。普通 pnpm dev 保留原演示模式。
- 联调浏览器测试可用 python scripts/local.py --test 启动临时库，再在 apps/web 执行 pnpm test:local 。教师用例需设置该临时库中已授权的测试教师环境变量 XUEZHI_TEST_TEACHER 与 XUEZHI_TEST_PASSWORD。
