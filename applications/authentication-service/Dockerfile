FROM python:3.12-alpine

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .

RUN apk update \
    && apk upgrade --available \
    && rm -rf /var/cache/apk/* \
    && pip install --no-cache-dir -r requirements.txt

COPY authentication/ ./authentication/

RUN addgroup -g 10001 appuser \
    && adduser -D -u 10001 -G appuser appuser \
    && chown -R appuser:appuser /app

USER 10001:10001

EXPOSE 5001

CMD ["gunicorn", "--bind", "0.0.0.0:5001", "authentication.app:app"]
