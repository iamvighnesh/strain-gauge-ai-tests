# EnterpriseSim from a full source checkout, plus the Anthropic SDK.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    ENTERPRISESIM_FORCE_ASGI_IN_PROCESS=1 \
    ENTERPRISESIM_BENCH_ROOT=/workspace/enterprisesim/benchmarks
WORKDIR /workspace/enterprisesim
COPY . .
RUN rm -rf .git && pip install -q -e ".[rl]" anthropic==2.17.0 sqlalchemy==2.1.10 asyncpg==0.32.0
WORKDIR /work
