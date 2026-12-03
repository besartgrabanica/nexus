FROM python:3.12-slim

WORKDIR /app

# poppler-utils + a font: pages for the watermarked "no download" preview.
RUN apt-get update && apt-get install -y libpq-dev gcc poppler-utils fonts-dejavu-core && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000
# --proxy-headers: the app is only ever reached through the proxy chain
# (Caddy -> nginx), neither of which is published separately, so the
# X-Forwarded-For/-Proto they set are trusted. Without this every request
# appears to come from nginx's container IP and the per-IP rate limits on
# login and share links would be shared by all users.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
