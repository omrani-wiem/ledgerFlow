# Image du pipeline LedgerFlow (ETL, qualité, prévisions, benchmark)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY sql ./sql
COPY datasphere ./datasphere

ENTRYPOINT ["python", "-m", "ledgerflow"]
CMD ["run-all"]
