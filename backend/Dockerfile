FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml .
COPY constraints ./constraints
RUN pip install --no-cache-dir -c constraints/security.txt ".[science]"
COPY . .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
