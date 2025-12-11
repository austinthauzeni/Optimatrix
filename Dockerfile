FROM python:3.11-slim

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Set work directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    default-libmysqlclient-dev \
    build-essential \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements/production.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r production.txt

# Copy project
COPY src/ .

# Create necessary directories
RUN mkdir -p /app/recordings /app/staticfiles /app/media

# Expose port
EXPOSE 8000

# Run application
CMD ["gunicorn", "core.wsgi:application", "--bind", "0.0.0.0:8000"]