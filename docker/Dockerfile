FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY pyproject.toml /app/pyproject.toml
COPY src /app/src
COPY datasphere /app/datasphere
COPY sql /app/sql
COPY dags /app/dags

ENV PYTHONPATH=/app/src

ENTRYPOINT ["python", "-m", "ledgerflow"]
