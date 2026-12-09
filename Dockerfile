# The same Python version the tests are run with.
FROM python:3.12-slim

# Git is needed to clone repositories when indexing them.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Libraries first: Docker reuses this slow step when only the code changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Run as a normal user, not root.
RUN useradd --create-home appuser
USER appuser

# Starts the web app. The worker uses the same image with a different command.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"] 
