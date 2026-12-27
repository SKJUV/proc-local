FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml requirements.txt README.md ./
COPY app ./app

RUN pip install --no-cache-dir -r requirements.txt

ENV LMSTUDIO_BASE_URL="http://host.docker.internal:1234"
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
