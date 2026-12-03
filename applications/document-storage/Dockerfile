FROM python:3.12-alpine

WORKDIR /app

# Apply Alpine security updates
RUN apk upgrade --available \
    && rm -rf /var/cache/apk/*

# Create a non-root application user
RUN addgroup -g 10001 appgroup && \
    adduser -D -u 10001 -G appgroup appuser

# Create application and storage directories
RUN mkdir -p /app/documents /app/storage && \
    chown -R appuser:appgroup /app

# Install patched Python packaging tools and application dependencies
COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip "setuptools>=78.1.1" && \
    pip install --no-cache-dir -r requirements.txt

# Remove pip’s stale vendored SBOM to prevent inaccurate image vulnerability results.
RUN rm -f /usr/local/lib/python3.12/site-packages/pip/_vendor/bom.cdx.json

# Copy application code
COPY documents/ ./documents/

# Run as non-root user
USER 10001:10001

EXPOSE 5003

CMD ["gunicorn", "--bind", "0.0.0.0:5003", "--workers", "2", "--timeout", "30", "documents.app:app"]
