# Unified Container Build for Backend & Dashboard
FROM python:3.13-slim

# Install system dependencies for PostgreSQL and OpenCV (if full CV dependencies are used)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    ffmpeg \
    libsm6 \
    libxext6 \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy and install dependencies (defaults to lightweight cloud requirements for Render)
ARG REQUIREMENTS_FILE=requirements-render.txt
COPY requirements.txt requirements-render.txt ./
RUN pip install --no-cache-dir -r ${REQUIREMENTS_FILE}

# Copy application source code
COPY . .

# Set environment defaults
ENV PORT=8000
ENV HOST=0.0.0.0
ENV USE_SQLITE=false

# Expose ports: FastAPI (8000) and Streamlit (8501)
EXPOSE 8000
EXPOSE 8501

# Default entrypoint honors Render's dynamic $PORT
CMD ["sh", "-c", "python -m app.scripts.seed_db && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
