FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CATALOG_DB=/app/data/catalog.sqlite \
    HISTORY_DB=/state/history.sqlite

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

ENV PYTHONPATH=/app/src
COPY src ./src
COPY tests ./tests
RUN python -c "import os; from pathlib import Path; from shop_agent.catalog import initialize_catalog; initialize_catalog(Path(os.environ['CATALOG_DB']))" \
    && mkdir -p /state \
    && chown 10001:10001 /state

USER 10001:10001
EXPOSE 8501
CMD ["python", "-m", "streamlit", "run", "src/app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true", "--browser.gatherUsageStats=false"]
