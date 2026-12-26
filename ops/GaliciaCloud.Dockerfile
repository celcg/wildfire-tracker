FROM python:3.13.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app/ml
WORKDIR /app
COPY requirements.txt requirements-galicia.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-galicia.txt
COPY *.py ./
COPY ml/wildfire_risk ./ml/wildfire_risk
COPY galicia-resources ./galicia-resources
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
