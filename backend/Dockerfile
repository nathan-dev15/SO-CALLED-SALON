# Local development image for docker-compose.yml: the API, the migrations and the operator CLI.
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY app app
COPY migrations migrations
RUN useradd --system --no-create-home salon
USER salon
EXPOSE 8000
# --proxy-headers trusts X-Forwarded-For only from --forwarded-allow-ips, which must be set
# to the gateway's address/CIDR only, never `*` (MOBILE_SESSION_REVIEW.md B4). FORWARDED_ALLOW_IPS
# comes from the environment; when unset it defaults to loopback, so a dev run trusts no
# forwarded address and request.client.host stays the real peer. `exec` keeps uvicorn as PID 1
# so it still receives SIGTERM. See docs/RELEASE_CONFIG.md.
CMD ["sh", "-c", "exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS:-127.0.0.1,::1}\""]
