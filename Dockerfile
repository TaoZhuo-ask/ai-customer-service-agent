FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "python build_faq_index.py || echo 'WARNING: FAQ index rebuild failed, using committed index'; exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
