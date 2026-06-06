FROM python:3.14-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV HOST=0.0.0.0
ENV PORT=5000
ENV NO_TLS=1
ENV CODE_PILOT_DATA=/app/data

RUN mkdir -p /app/data

EXPOSE 5000

CMD ["python", "app.py"]
