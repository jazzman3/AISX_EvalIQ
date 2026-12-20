FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 EVALIQ_DB=/app/state/evaliq.db
WORKDIR /app
COPY pyproject.toml ./
COPY evaliq ./evaliq
RUN pip install --no-cache-dir . && useradd --system --uid 10001 --create-home evaliq && mkdir -p /app/state && chown -R evaliq:evaliq /app/state
USER evaliq
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready',timeout=2)"
CMD ["python","-m","uvicorn","evaliq.api:create_app","--factory","--host","0.0.0.0","--port","8000","--workers","1"]
