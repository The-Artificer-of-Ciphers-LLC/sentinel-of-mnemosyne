# How to run Obsidian in Docker

**Type:** How-to guide (Diataxis)

Use this guide to run Obsidian headlessly inside Docker alongside Sentinel of Mnemosyne using the opt-in `obsidian` profile (`lscr.io/linuxserver/obsidian:latest`). This is intended for Linux servers, NAS hosts, or headless deployments where no desktop Obsidian app is running.

---

## Prerequisites

- Sentinel deployed via either a source checkout (`docker-compose.yml`) or pre-built GHCR images (`docs/deploy/docker-compose.ghcr.yml`)
- Docker Compose v2.20+
- An `x86_64` or `arm64` Linux host (or Docker Desktop) with at least 1 GB shared memory available (`shm_size: "1gb"`)

---

## 1. Choose your Docker storage layout

Keep your Markdown vault separate from Obsidian's desktop/Selkies application state (`/config`).

### Option A — External host bind mount (server directory, NAS, or ZFS/Btrfs dataset)

Point `OBSIDIAN_VAULT_PATH` and `OBSIDIAN_CONFIG_PATH` in `.env` at host directories (for example, a ZFS dataset, Btrfs subvolume, or host-mounted NAS share):

```bash
mkdir -p /srv/sentinel/vault /srv/sentinel/obsidian-config
```

In `.env`:

```dotenv
OBSIDIAN_VAULT_PATH=/srv/sentinel/vault
OBSIDIAN_CONFIG_PATH=/srv/sentinel/obsidian-config
OBSIDIAN_PUID=1000
OBSIDIAN_PGID=1000
```

Match `OBSIDIAN_PUID` and `OBSIDIAN_PGID` to the host UID/GID that owns those directories so `obsidian` and `pf2e-module` can both read and write `/srv/sentinel/vault`.

### Option B — Docker named volumes or NFS/CIFS-backed Docker volumes

Use the [`docker-compose.obsidian-volumes.yml`](../deploy/docker-compose.obsidian-volumes.yml) override to store the vault in a named `obsidian_vault` volume (shared read-write between `obsidian` at `/vaults/Mnemosyne` and `pf2e-module` at `/vault`) and application state in a separate `obsidian_config` volume:

```bash
docker compose -f docker-compose.ghcr.yml -f docker-compose.obsidian-volumes.yml --profile obsidian up -d
```

To back `obsidian_vault` with an NFS or CIFS/SMB share directly in Docker without mounting it on the host first, uncomment and edit the `driver_opts` block in [`docker-compose.obsidian-volumes.yml`](../deploy/docker-compose.obsidian-volumes.yml).

---

## 2. Start the `obsidian` profile

Before exposing the browser UI on a LAN or remote host, optionally set basic auth credentials in `.env`:

```dotenv
OBSIDIAN_UI_USER=sentinel
OBSIDIAN_UI_PASSWORD=change-me
```

Start Sentinel with the `obsidian` profile:

- **Source checkout (`./sentinel.sh`):**

  ```bash
  ./sentinel.sh --obsidian up -d
  ```

- **Pre-built GHCR images:**

  ```bash
  docker compose -f docker-compose.ghcr.yml --profile obsidian up -d
  ```

*(Add `--pf2e` / `--music` as needed. If you already know you need the Local REST API proxy sidecar from Step 4, also pass `--obsidian-proxy` or `--profile obsidian-proxy`.)*

---

## 3. Complete first-time browser UI setup

The container streams Obsidian directly in your browser (no desktop Obsidian install is required). Because Selkies requires a **Browser Secure Context** and its auto-generated certificate on `:3001` is issued only for `localhost`, plain `http://<server-ip>:3000` is rejected and `https://<server-ip>:3001` can trigger a WebSocket reconnect loop (`wss://` cert mismatch) in browsers such as Safari.

For first-time setup from another machine on your LAN, either configure trusted HTTPS with Certbot + Cloudflare DNS-01 ([How to configure trusted HTTPS for Docker Obsidian](configure-obsidian-tls-certbot-cloudflare.md)), or open a temporary SSH tunnel and connect to `http://localhost:3000` (which browsers always treat as a Secure Context):

```bash
ssh -N -L 127.0.0.1:3000:127.0.0.1:3000 <user>@<server-host>
```

1. Open `http://localhost:3000` in your browser (or use a trusted TLS reverse proxy if exposing `:3000` over HTTPS on your LAN; override `OBSIDIAN_UI_HTTP_PORT` / `OBSIDIAN_UI_HTTPS_PORT` in `.env` if needed). If host port `27123` is already in use by desktop Obsidian, also set `OBSIDIAN_REST_HOST_PORT` in `.env`.
2. In Obsidian's welcome screen, choose **Open** next to **Open folder as vault** and select **`/vaults/Mnemosyne`** *(do **not** choose "Create new vault", which nests a subfolder and hides `sentinel/persona.md`)*.
3. Enable community plugins in **Settings → Community plugins → Turn on community plugins**.

---

## 4. Enable the Local REST API plugin and configure `.env`

1. In Obsidian, go to **Settings → Community plugins → Browse**, search for **Local REST API** (listed as **Local REST API with MCP** by Adam Coddington), install it, and enable it.
2. Open the **Local REST API** plugin settings and enable **Enable Non-encrypted (HTTP) Server** on port `27123`.
3. Copy the API key shown in the plugin settings into `secrets/obsidian_api_key`:

   ```bash
   echo -n "<obsidian_api_key>" > secrets/obsidian_api_key
   ```

   *(Sentinel Core, Pathfinder, and Music all read `/run/secrets/obsidian_api_key` automatically.)*

4. Choose how Sentinel Core (and Pathfinder/Music) reach the Local REST API inside the Docker network:

   - **Direct (`0.0.0.0` binding):** Configure the Local REST API plugin to bind to `0.0.0.0` (either in the plugin's **Advanced Settings** or by setting `"bindingHost": "0.0.0.0"` in `<vault>/.obsidian/plugins/obsidian-local-rest-api/data.json` and reloading the plugin), then set `.env` to:

     ```dotenv
     OBSIDIAN_API_URL=http://obsidian:27123
     OBSIDIAN_BASE_URL=http://obsidian:27123
     ```

   - **Via `obsidian-api-proxy` sidecar (`127.0.0.1` binding):** If the plugin binds only to `127.0.0.1:27123` inside the container, enable the `obsidian-proxy` profile (`alpine/socat` forwarding `0.0.0.0:27125` → `127.0.0.1:27123`):

     ```dotenv
     OBSIDIAN_API_URL=http://obsidian:27125
     OBSIDIAN_BASE_URL=http://obsidian:27125
     ```

     Then start the proxy alongside `obsidian`:

     ```bash
     # Source checkout
     ./sentinel.sh --obsidian --obsidian-proxy up -d

     # GHCR deployment
     docker compose -f docker-compose.ghcr.yml --profile obsidian --profile obsidian-proxy up -d
     ```

5. Restart Sentinel services so they pick up the updated `.env` and `secrets/obsidian_api_key`:

   ```bash
   ./sentinel.sh --obsidian --obsidian-proxy up -d --force-recreate sentinel-core discord-bot
   ```

   *(Note: `obsidian-api-proxy` shares `obsidian`'s network namespace via `network_mode: "service:obsidian"`. If you ever stop/start or recreate `obsidian` manually, also restart `obsidian-api-proxy` so it reattaches to `obsidian`'s new network namespace.)*

---

## 5. Seed `sentinel/persona.md`

Create `sentinel/persona.md` inside your vault before relying on Sentinel Core (if Obsidian is reachable and this file is missing, `sentinel-core` fails startup intentionally). You can create it directly in the Obsidian UI or on the host vault path:

```bash
mkdir -p /srv/sentinel/vault/sentinel
cat <<'EOF' > /srv/sentinel/vault/sentinel/persona.md
# Sentinel Persona

You are Sentinel, a helpful personal AI assistant backed by the Mnemosyne Obsidian vault.
EOF
```

---

## 6. Verify connectivity

Check that `sentinel-obsidian` and `sentinel-core` are healthy and report Obsidian as reachable:

```bash
docker inspect --format '{{.State.Health.Status}}' sentinel-obsidian

SENTINEL_KEY=$(cat secrets/sentinel_api_key)

curl -s http://localhost:8000/health
curl -s -H "X-Sentinel-Key: $SENTINEL_KEY" http://localhost:8000/status
```

Verify that `sentinel-obsidian` reports `healthy`, `/health` returns `200 OK`, and `/status` shows Obsidian connectivity without errors.

---

## 7. Back up vault and config separately

Treat the vault and the Obsidian container config with separate backup policies:

- **Vault (`OBSIDIAN_VAULT_PATH` or `obsidian_vault` volume):** Contains your Markdown notes, `.obsidian/` vault settings, and `sentinel/persona.md`. Back this up on your primary snapshot/backup schedule (e.g., ZFS/Btrfs snapshots, `restic`, or `borg`).
- **Config (`OBSIDIAN_CONFIG_PATH` or `obsidian_config` volume):** Contains Selkies desktop state, Chromium/Electron cache, and Obsidian app binaries. It is large and ephemeral compared to your notes; exclude caches or back it up less frequently, and never mix it into vault sync tools.

---

## See also

- [How to configure trusted HTTPS for Docker Obsidian with Certbot and Cloudflare DNS-01](configure-obsidian-tls-certbot-cloudflare.md) (How-to)
- [Containerized Obsidian environment variables](../reference/configuration.md#containerized-obsidian-environment-variables---profile-obsidian) (Reference)
- [Containerized Obsidian and the Local REST API proxy](../explanation/architecture.md#containerized-obsidian-and-the-local-rest-api-proxy) (Explanation)
