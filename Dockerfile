FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt requirements-lock.txt ./
RUN pip install --no-cache-dir -r requirements-lock.txt \
    && useradd --create-home --uid 10001 demo
COPY --chown=demo:demo . .
RUN mkdir -p /app/var && chown demo:demo /app/var
USER demo
EXPOSE 8000
CMD ["sh", "./start-demo.sh"]
