# 学智图谱 · 后端镜像
#
# 一份 Dockerfile 同时给 api 和 worker 用（command 在 compose 里覆盖）。

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# chromadb 依赖 onnxruntime，需要 libgomp；其余依赖（pymupdf、psycopg[binary]）
# 都有 manylinux wheel，不用装编译工具链。
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /data/uploads \
    && chown -R appuser:appuser /app /data
USER appuser

EXPOSE 8080

# 默认命令给 api；worker 在 compose 里覆盖成 celery
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
