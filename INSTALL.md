# Code Pilot v1.0.2 — Installation

## Quick Start — Docker (recommended)

```bash
# Extract
tar -xzf code-pilot-v1.0.2.tar.gz
cd code-pilot-v1.0.2

# Start the stack
docker compose up -d
# Web UI → https://127.0.0.1
```

The Docker stack includes:
- **code-pilot** container — Flask app (Python 3.14-slim) on internal port 5000
- **code-pilot-nginx** container — nginx:alpine reverse proxy, TLS termination, 80→443 redirect
- **Persistent volumes** for SQLite data and TLS certificates
- **Auto-generated self-signed certs** on first start

### Docker volumes

| Host path | Container path | Purpose |
|---|---|---|
| `~/.claude/settings.json` | `/root/.claude/settings.json` | Claude Code config |
| `~/.code-pilot-key` | `/root/.code-pilot-key` | Encryption key |
| `~/.code-pilot-salt` | `/root/.code-pilot-salt` | Encryption salt |
| *named* `code-pilot-data` | `/app/data` | SQLite database |
| *named* `code-pilot-certs` | `/etc/nginx/certs` | TLS certificates |

### CLI with Docker

```bash
# Run the rotator CLI inside the container
docker compose exec code-pilot python cli.py install
docker compose exec code-pilot python cli.py set openrouter --key YOUR_API_KEY
docker compose exec code-pilot python cli.py list
```

### Rebuilding

```bash
docker compose down
docker compose build --no-cache
docker compose up -d
```

## Quick Start — Bare-metal

```bash
# Extract
tar -xzf code-pilot-v1.0.2.tar.gz
cd code-pilot-v1.0.2

# Install dependencies
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Start (requires sudo for privileged ports 80/443)
sudo .venv/bin/python app.py

# Or with a custom port (skip 80 redirect):
PORT=8443 .venv/bin/python app.py

# Or disable TLS (behind a reverse proxy):
NO_TLS=1 PORT=5000 .venv/bin/python app.py

# Install CLI
.venv/bin/python cli.py install
```

## What happens on startup

- **Docker:** nginx generates a self-signed cert on first run, then starts serving HTTPS on 443 with 80→443 redirect.
- **Bare-metal:** Flask generates a self-signed cert in `.certs/` on first run, serves HTTPS on 443 with a background HTTP→HTTPS redirect on port 80.
- Ports are **privileged** (<1024), so bare-metal requires `sudo`. Docker handles this via the nginx container.
- Override with `PORT=<port>` env var. Set `NO_TLS=1` to disable HTTPS.

Open `https://127.0.0.1` in a browser. Accept the self-signed certificate warning on first visit.

## CLI Usage

```bash
rotator set deepseek deepseek-v4-pro --key YOUR_KEY
rotator list
rotator status
rotator off          # restore Anthropic defaults
```

## File Locations

| Path | Purpose |
|---|---|
| `~/.claude/settings.json` | Claude Code settings (written by rotator) |
| `~/.code-pilot-key` | Encryption key material (mode 600) |
| `~/.code-pilot-salt` | Encryption salt (mode 600) |
| `./rotator.db` | SQLite database in app directory |
| `./.certs/` | Self-signed TLS certificate (bare-metal, auto-generated) |

## Verify Integrity

```bash
sha256sum -c MANIFEST.sha256 | grep -v 'OK$'
# Empty output = all files verified
```
