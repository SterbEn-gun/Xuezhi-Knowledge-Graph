# 本地开发脚本

三个脚本，按顺序用一次就行（Windows PowerShell）。

```powershell
# 1) 建虚拟环境 + 装依赖 + 生成 .env（一次性）
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

# 2) 起 Redis（任选其一，见下）
# 3) 起后端
powershell -ExecutionPolicy Bypass -File scripts\dev-api.ps1
# 4) 另开一个窗口起 worker
powershell -ExecutionPolicy Bypass -File scripts\dev-worker.ps1
```

## Redis 从哪来

worker 必须要一个 broker，Windows 上三选一：

| 方式 | 命令 | 说明 |
|---|---|---|
| Memurai | 装完自动起服务 | 最轻，原生 Windows，占用约 50MB |
| Docker Desktop | `docker compose up -d` | 跟队友一致，顺带能起 Postgres/Chroma |
| WSL2 + Ubuntu | `sudo apt install redis-server && sudo service redis-server start` | 需要 `wsl --install` 并重启 |

脚本会先探 `127.0.0.1:6379`，连不上会直接报错告诉你先起 Redis。

## 为什么要 `-P solo`

Celery 在 Windows 上默认的 prefork 池起不来（指南 7.2 记过这个坑），
脚本里已经写死 `--pool=solo`，代价是同一时刻只跑一个任务，开发够用。

## 现在能跑通到哪一步

- `dev-api.ps1`：能起，`/healthz` 返回 `{"ok":true}`；`/plans/*` 会返回 503
  `AUTH_NOT_READY`（`User` 模型还没落地）。
- `dev-worker.ps1`：能起、能注册任务、`celery inspect ping` 能通；
  但 `tasks.parse_material` 会失败，因为 `domains/ingestion/pipeline.py` 还没写。
  这是预期行为，不是脚本的问题。
