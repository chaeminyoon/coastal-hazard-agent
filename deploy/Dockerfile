FROM node:24-bookworm-slim AS frontend-build

WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
COPY ci\(white\).png /build/ci\(white\).png
RUN npm run build

FROM node:24-bookworm-slim AS node-runtime

FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend \
    MPLCONFIGDIR=/tmp/matplotlib

RUN apt-get update \
    && apt-get install --no-install-recommends -y fontconfig fonts-noto-cjk libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 coastal

RUN mkdir -p /usr/local/share/fonts/truetype/pretendard-gov \
    && python -c "from urllib.request import urlretrieve; urlretrieve('https://raw.githubusercontent.com/orioncactus/pretendard/v1.3.9/packages/pretendard-gov/dist/public/static/PretendardGOV-Regular.otf', '/usr/local/share/fonts/truetype/pretendard-gov/PretendardGOV-Regular.otf')" \
    && echo "3a3f8ee05092d07b25c4c0b4801f78dbac8d1f9362e4610b97033d4128e48310  /usr/local/share/fonts/truetype/pretendard-gov/PretendardGOV-Regular.otf" | sha256sum -c - \
    && python -c "from urllib.request import urlretrieve; urlretrieve('https://raw.githubusercontent.com/orioncactus/pretendard/v1.3.9/packages/pretendard-gov/dist/public/static/PretendardGOV-Bold.otf', '/usr/local/share/fonts/truetype/pretendard-gov/PretendardGOV-Bold.otf')" \
    && echo "deeff873beb2e32ccb3378d08f5d37687e0367df092e0be748f586634cfa4495  /usr/local/share/fonts/truetype/pretendard-gov/PretendardGOV-Bold.otf" | sha256sum -c - \
    && fc-cache -f

COPY --from=node-runtime /usr/local/bin/node /usr/local/bin/node

WORKDIR /app
COPY requirements.service.txt ./
RUN python -m pip install --no-cache-dir -r requirements.service.txt

COPY backend/ ./backend/
COPY migrations/ ./migrations/
COPY alembic.ini ./
COPY --from=frontend-build /build/frontend/dist/ ./frontend/dist/

RUN mkdir -p /data/artifacts /tmp/matplotlib \
    && chown -R coastal:coastal /data/artifacts /tmp/matplotlib

USER coastal

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "coastal_web.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
