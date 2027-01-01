FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
COPY ai/requirements.txt ai/requirements.txt

# Install CPU-only PyTorch for sentence-transformers.
RUN python -m pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cpu \
    torch

RUN python -m pip install --no-cache-dir \
    -r backend/requirements.txt \
    -r ai/requirements.txt

COPY backend/ backend/
COPY ai/ ai/
COPY docs/ docs/

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]