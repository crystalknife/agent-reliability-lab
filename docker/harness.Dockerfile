# syntax=docker/dockerfile:1
# ARL evaluation harness (python -m minilab.runner) in a reproducible, non-root environment.
# A batch CLI, not a service: it has no HEALTHCHECK. The default command is the OFFLINE scripted control run
# (no model, no network needed); outputs go to the /out volume, never into the image.
#   docker build -f docker/harness.Dockerfile -t arl-harness .
#   docker run --rm --network none -v arl-out:/out arl-harness
# Hosted-provider or LangChain runs need the SDK extras at build time (--build-arg EXTRAS=openai,langchain)
# and credentials passed at run time as environment variables. Never bake keys into the image.

FROM python:3.15-slim@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY data/bank.json ./data/bank.json
ARG EXTRAS=""
RUN if [ -n "$EXTRAS" ]; then pip install --no-cache-dir ".[${EXTRAS}]"; fi \
 && useradd --create-home --uid 10001 arl \
 && mkdir /out && chown arl:arl /out
USER arl
VOLUME ["/out"]
ENTRYPOINT ["python", "-m", "minilab.runner"]
CMD ["--tasks", "all", "--model", "scripted", "--results", "/out/results.jsonl", "--trajectories", "/out/trajectories.jsonl"]
