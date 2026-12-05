# python:3.12-slim (Python 3.12.16), pinned by digest for reproducible builds. To update, look up the
# current index digest for the tag and replace both the digest and the version in this comment.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
COPY api/requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir --require-hashes -r requirements.lock
COPY api /app/api
COPY release/model.npz release/summary.json release/ablations.json release/calibration.json release/robustness.json /app/release/
RUN adduser --system --uid 10001 forgerylens
USER 10001
ENV PORT=8000 OPENBLAS_NUM_THREADS=1 FORGERYLENS_REFERENCE_RESEARCH=0
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT', '8000')}/api/v1/ready\", timeout=4)"]
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port \"$PORT\" --no-access-log"]
