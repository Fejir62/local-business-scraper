FROM python:3.9-slim

WORKDIR /app

# Install system dependencies if needed (none strictly for these libs, but good practice)
RUN apt-get update && apt-get install -y --no-install-recommends \
    sqlite3 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY . .

# Default command (overridden in docker-compose)
CMD ["python", "harvester.py"]
