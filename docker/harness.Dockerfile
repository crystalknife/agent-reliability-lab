# syntax=docker/dockerfile:1
# ARL evaluation harness (python -m minilab.runner) in a reproducible, non-root environment.
# A batch CLI, not a service: it has no HEALTHCHECK. The default command is the OFFLINE scripted control run
# (no model, no network needed); outputs go to the /out volume, never into the image.
#   docker build -f docker/harness.Dockerfile -t arl-harness .
#   docker run --rm --network none -v arl-out:/out arl-harness
# Hosted-provider or LangChain runs need the SDK extras at build time (--build-arg EXTRAS=openai,langchain)
# and credentials passed at run time as environment variables. Never bake keys into the image.

FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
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
