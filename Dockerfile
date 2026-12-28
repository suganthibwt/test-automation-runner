FROM python:3.12-bookworm
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && python -m playwright install --with-deps chromium && useradd -m qa && mkdir /evidence && chown qa /evidence
COPY *.py ./
USER qa
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","3000","--no-access-log"]
