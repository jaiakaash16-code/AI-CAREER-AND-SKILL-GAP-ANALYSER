FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p data/documents
EXPOSE 8001
CMD ["uvicorn", "backend.api:app", "--host", "0.0.0.0", "--port", "8001"]
