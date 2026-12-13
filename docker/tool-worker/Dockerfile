FROM python:3.11-slim
WORKDIR /opt/worker
COPY requirements.lock /tmp/requirements.lock
RUN pip install --no-cache-dir -r /tmp/requirements.lock && rm /tmp/requirements.lock
COPY app/__init__.py app/__init__.py
COPY app/core/__init__.py app/core/contracts.py app/core/jsonl.py app/core/
COPY app/tools/ app/tools/
USER 65532:65532
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "-B", "-m", "app.tools.worker.main"]
