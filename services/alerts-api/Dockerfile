FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir confluent-kafka==2.16.1 fastapi==0.162.0 uvicorn==0.54.0 "psycopg[binary]==3.3.6"
COPY services/alerts-api/app.py .
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
