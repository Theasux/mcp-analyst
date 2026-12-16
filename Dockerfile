FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY app ./app
COPY mcp_servers ./mcp_servers
COPY scripts ./scripts
COPY data ./data
RUN python scripts/build_sales_db.py

EXPOSE 8000 8766

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
