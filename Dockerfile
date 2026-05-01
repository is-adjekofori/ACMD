# Use an official lightweight Python 3.13 base image
FROM python:3.13-slim AS base

# Set environment variables to make Python run efficiently inside Docker
ENV PYTHONDONTWRITEBYTECODE=1     PYTHONUNBUFFERED=1     PIP_NO_CACHE_DIR=1     PIP_DISABLE_PIP_VERSION_CHECK=1

# Set working directory
WORKDIR /app

# Install system dependencies required for building MySQL, Pillow, etc.
RUN apt-get update && apt-get install -y --no-install-recommends     gcc     libffi-dev     libmysqlclient-dev     libjpeg-dev     zlib1g-dev     && rm -rf /var/lib/apt/lists/*

# Copy project files
COPY pyproject.toml README.md ./

# Install dependencies from pyproject.toml using pip
# Note: pip 23.1+ supports reading dependencies from pyproject.toml [project] section
RUN python -m pip install --upgrade pip setuptools wheel     && python -m pip install . --no-build-isolation

# Copy the rest of your project
COPY . .

# Expose port (if running Django)
EXPOSE 8000

# Default command (adjust as needed)
# You can override this in docker run or docker-compose
CMD [python, manage.py, runserver, 0.0.0.0:8000]

