# How to configure Tailscale HTTPS for Forge-hosted games

**Prerequisites:** the base stack from [Set up Sentinel Connector for the first time](../tutorial/foundry-first-setup.md) must already be running.

---

## Sign up for Tailscale

1. Go to [tailscale.com](https://tailscale.com) and click **Get started**.
2. Sign in with your Google, Microsoft, or GitHub account — no password needed.
3. Tailscale is **free** for personal use (up to 100 devices).

---

## Install Tailscale on your Sentinel host

1. Go to [tailscale.com/download](https://tailscale.com/download) and download the Mac version.
2. Install and open Tailscale. Sign in with the same account you used on the website.
3. Your Mac will appear in the [Tailscale admin console](https://login.tailscale.com/admin/machines) with a machine name like `<your-host>` and a Tailscale IP like `100.64.x.x`.

---

## Enable HTTPS for your Mac

Tailscale can issue a real, browser-trusted HTTPS certificate for your machine. In Terminal:

```bash
tailscale cert <your-host>.YOUR-TAILNET.ts.net
```

Replace `<your-host>` with your actual machine name and `YOUR-TAILNET` with your tailnet name — both visible in the [Tailscale admin console](https://login.tailscale.com/admin/machines). The machine name is shown under the device, and your tailnet name appears in the top-left of the admin console.

This creates two files in your current directory:
- `<your-host>.YOUR-TAILNET.ts.net.crt` — the certificate
- `<your-host>.YOUR-TAILNET.ts.net.key` — the private key

Move them to the sentinel project:
```bash
mkdir -p ~/sentinel/certs
mv <your-host>.YOUR-TAILNET.ts.net.crt ~/sentinel/certs/
mv <your-host>.YOUR-TAILNET.ts.net.key ~/sentinel/certs/
```

> The certificate expires every 90 days. Tailscale renews it automatically as long as the machine is connected — just re-run the `tailscale cert` command when needed and restart Sentinel.

---

## Invite players to your tailnet (optional)

For the full experience, your players can also install Tailscale and join your tailnet. This isn't strictly required for the webhook-only mode — the Discord webhook works from any network. It's only needed if your players want the full LLM narration experience from Forge.

Each player:
1. Installs Tailscale from [tailscale.com/download](https://tailscale.com/download)
2. Signs in with their own account
3. You invite them to your tailnet: in the [Tailscale admin console](https://login.tailscale.com/admin/machines), click **Share** on your Sentinel host and send them an invite link

---

## Configure Sentinel to use HTTPS

Open `~/sentinel/.env` and add (or update) the following:

```
# Tailscale HTTPS cert paths (for Forge/internet play)
SSL_CERTFILE=/run/secrets/ssl_cert
SSL_KEYFILE=/run/secrets/ssl_key
```

Then add the cert files as Docker secrets. Add these lines to the `secrets:` section at the bottom of your `compose.yml`:

```yaml
secrets:
  ssl_cert:
    file: ./certs/<your-host>.YOUR-TAILNET.ts.net.crt
  ssl_key:
    file: ./certs/<your-host>.YOUR-TAILNET.ts.net.key
```

Restart the stack:
```bash
cd ~/sentinel
docker compose --profile pf2e down
docker compose --profile pf2e up -d
```

---

## Update Foundry module settings

In Foundry **Settings → Module Settings → Sentinel Connector**, change the **Sentinel Base URL** to:

```
https://<your-host>.YOUR-TAILNET.ts.net:8000
```

That's it. Now rolls from Forge will reach your Sentinel host over an encrypted Tailscale tunnel, and the full LLM narration flow works.
