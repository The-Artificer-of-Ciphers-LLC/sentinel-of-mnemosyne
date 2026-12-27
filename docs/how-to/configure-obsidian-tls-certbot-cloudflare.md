# How to configure trusted HTTPS for Docker Obsidian with Certbot and Cloudflare DNS-01

**Type:** How-to guide (Diataxis)

Use this guide to issue and auto-renew a trusted Let's Encrypt TLS certificate for containerized Obsidian (`https://<hostname>:3001`) on an internal LAN host using Certbot's Cloudflare DNS-01 plugin — with no public port `80` or `443` exposure required.

---

## Prerequisites

- Containerized Obsidian running via `--profile obsidian` ([How to run Obsidian in Docker](run-obsidian-in-docker.md))
- A domain whose DNS is managed in Cloudflare (with internal DNS resolving `<hostname>` to your Docker host)
- `sudo` access on the Linux Docker host

---

## 1. Create a scoped Cloudflare API Token

1. Open the Cloudflare Dashboard → **My Profile → API Tokens → Create Token**.
2. Choose **Create Custom Token** with:
   - **Permissions:** `Zone` → `DNS` → `Edit`
   - **Zone Resources:** `Include` → `Specific zone` → your domain (for example, `nomorestars.com`)
3. Copy the generated token.

---

## 2. Install Certbot and the Cloudflare DNS plugin

On Ubuntu or Debian:

```bash
sudo apt-get update
sudo apt-get install -y certbot python3-certbot-dns-cloudflare
```

Verify the `dns-cloudflare` plugin and systemd renewal timer are active:

```bash
certbot --version
sudo certbot plugins | grep dns-cloudflare
systemctl is-enabled certbot.timer
```

*(If running Certbot in Docker instead of on the host, use `certbot/dns-cloudflare` with `/etc/letsencrypt` bind-mounted and schedule `certbot renew` via cron.)*

---

## 3. Store the Cloudflare credentials

Write the scoped token to `/etc/letsencrypt/cloudflare.ini` with `0600` permissions:

```bash
sudo bash -c 'umask 077 && printf "dns_cloudflare_api_token = %s\n" "<YOUR_CLOUDFLARE_API_TOKEN>" > /etc/letsencrypt/cloudflare.ini'
```

---

## 4. Install the renewal deploy hook

Create `/etc/letsencrypt/renewal-hooks/deploy/sentinel-obsidian.sh` so every issuance and automatic renewal copies the certificate into Obsidian's `/config/ssl/` directory and restarts `obsidian` and `obsidian-api-proxy`:

```bash
sudo install -d -m 0755 /etc/letsencrypt/renewal-hooks/deploy
sudo tee /etc/letsencrypt/renewal-hooks/deploy/sentinel-obsidian.sh > /dev/null <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

DOMAIN="holodeck.nomorestars.com"
SSL_DIR="/srv/sentinel/obsidian-config/ssl"
COMPOSE_DIR="/srv/sentinel"
OWNER_UID="${OBSIDIAN_PUID:-1000}"
OWNER_GID="${OBSIDIAN_PGID:-1000}"

if [ -n "${RENEWED_LINEAGE:-}" ] && [ "$(basename "$RENEWED_LINEAGE")" != "$DOMAIN" ]; then
  exit 0
fi

LIVE_DIR="${RENEWED_LINEAGE:-/etc/letsencrypt/live/$DOMAIN}"
install -d -m 0755 -o "$OWNER_UID" -g "$OWNER_GID" "$SSL_DIR"
install -m 0644 -o "$OWNER_UID" -g "$OWNER_GID" "$LIVE_DIR/fullchain.pem" "$SSL_DIR/cert.pem"
install -m 0600 -o "$OWNER_UID" -g "$OWNER_GID" "$LIVE_DIR/privkey.pem" "$SSL_DIR/cert.key"

cd "$COMPOSE_DIR"
# Restart obsidian first so obsidian-api-proxy (network_mode: service:obsidian)
# attaches to obsidian's new network namespace rather than racing in parallel.
docker compose -f docker-compose.ghcr.yml --profile obsidian --profile obsidian-proxy restart obsidian
docker compose -f docker-compose.ghcr.yml --profile obsidian --profile obsidian-proxy restart obsidian-api-proxy
EOF
sudo chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/sentinel-obsidian.sh
```

Adjust `DOMAIN`, `SSL_DIR`, and `COMPOSE_DIR` to match your host's `OBSIDIAN_CONFIG_PATH` and deploy directory.

---

## 5. Issue the certificate

Run Certbot once with `--deploy-hook` so the certificate is issued and immediately installed into Obsidian:

```bash
sudo certbot certonly \
  --dns-cloudflare \
  --dns-cloudflare-credentials /etc/letsencrypt/cloudflare.ini \
  --dns-cloudflare-propagation-seconds 30 \
  --agree-tos \
  -m <your-email@example.com> \
  -d holodeck.nomorestars.com \
  --deploy-hook /etc/letsencrypt/renewal-hooks/deploy/sentinel-obsidian.sh
```

*(Future renewals via `certbot.timer` automatically re-run `/etc/letsencrypt/renewal-hooks/deploy/sentinel-obsidian.sh`.)*

---

## 6. Verify trusted HTTPS and auto-renewal

Confirm TLS verification succeeds **without** `-k` and test dry-run renewal:

```bash
curl -fsS -o /dev/null -w "https_3001=%{http_code}\n" https://holodeck.nomorestars.com:3001/
sudo certbot renew --dry-run --no-random-sleep-on-renew
```

Open `https://holodeck.nomorestars.com:3001` in your browser; Selkies connects over `wss://` with no certificate warnings or reconnect loops.

---

## Alternative — Terminating TLS on an external reverse proxy

If you terminate TLS on a separate reverse proxy (such as `nginx` or `caddy`) forwarding to `http://<docker-host>:3000` instead of exposing `:3001` directly, ensure your proxy forwards WebSocket upgrade headers (`Upgrade` and `Connection: upgrade`) for `/api/websockets`.

---

## See also

- [How to run Obsidian in Docker](run-obsidian-in-docker.md)
- [Containerized Obsidian environment variables](../reference/configuration.md#containerized-obsidian-environment-variables---profile-obsidian)
