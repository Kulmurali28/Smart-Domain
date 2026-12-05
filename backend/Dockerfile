FROM python:3.11-slim

WORKDIR /app

# System dependencies for OCR (Tesseract) and Chromium (Playwright)
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    libgl1 \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt

# Install Playwright (for Crawl4AI JS rendering)
RUN playwright install chromium --with-deps

# Copy application
COPY . .

# Create persistent storage directories
RUN mkdir -p /app/uploads /app/data /app/storage/uploads

ENV PORT=8000
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=30s \
  CMD curl -f http://localhost:${PORT}/health || exit 1

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
