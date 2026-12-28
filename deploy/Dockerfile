FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi uvicorn "psycopg[binary]" redis langgraph python-dotenv
COPY backend backend
COPY worker worker
COPY simulator simulator
COPY deploy deploy
ENV PYTHONUNBUFFERED=1
