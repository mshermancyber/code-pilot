# Code Pilot

A CLI and web-based configuration manager that lets [Claude Code](https://docs.anthropic.com/en/docs/claude-code) talk to any LLM provider. Switch between Anthropic, OpenAI, Ollama, Google Gemini, Groq, and nine other backends with a single command -- API keys are encrypted at rest and settings restore automatically when you log out.

## Supported Providers

| Provider | Key Required | Default Model |
|---|---|---|
| Anthropic | Yes | claude-sonnet-4-6 |
| OpenAI | Yes | gpt-4.1 |
| Google Gemini | Yes | gemini-2.5-flash |
| Grok (xAI) | Yes | grok-3 |
| DeepSeek | Yes | deepseek-chat |
| Mistral AI | Yes | mistral-large-latest |
| Meta (Llama API) | Yes | Llama-4-Maverick-17B-128E-Instruct |
| Together AI | Yes | Llama-3.3-70B-Instruct-Turbo |
| Groq | Yes | llama-3.3-70b-versatile |
| OpenRouter | Yes | anthropic/claude-sonnet-4 |
| Hugging Face | Yes | Llama-3.1-70B-Instruct |
| Ollama | No | llama3.1:latest |
| LM Studio | No | local-model |

## Quick Start

### Docker (recommended)

```bash
git clone https://github.com/mshermancyber/code-pilot.git
cd code-pilot
docker compose up -d
# Web UI → https://127.0.0.1
# CLI    → docker compose exec code-pilot python cli.py <command>
```

The Docker deployment includes:
- **Flask app** container (Python 3.14-slim) serving the API and web UI
- **nginx** reverse proxy (alpine) handling TLS termination with auto-generated self-signed certificates
- **Persistent volume** for the SQLite database and encryption keys
- **Automatic 80→443 redirect**

### Bare-metal (pip)

```bash
# Clone the repo
git clone https://github.com/mshermancyber/code-pilot.git
cd code-pilot

# Install dependencies
pip install -r requirements.txt

# Install the `rotator` command system-wide
python cli.py install

# Set a provider (key is stored once, reused automatically)
rotator set openrouter --key YOUR_API_KEY

# Switch to a different provider
rotator set groq --key YOUR_API_KEY

# Turn everything off and restore Anthropic defaults
rotator off
```

## Features

- **One-command switching** -- `rotator set <provider>` writes the correct env vars into `~/.claude/settings.json` so Claude Code picks them up immediately.
- **Encrypted key storage** -- API keys are encrypted with Fernet (PBKDF2-HMAC-SHA256, 480 000 iterations) and stored in a local SQLite database. Key material is file-permission-locked to the current user.
- **Per-provider key memory** -- store one key per provider; it is reused every time you activate that provider.
- **Model tier mapping** -- each provider maps its models to Claude Code's Opus / Sonnet / Haiku / Subagent tiers automatically.
- **Settings backup & rollback** -- every activation backs up your previous `settings.json`; `rotator rollback` restores it.
- **Shell logout hook** -- on install, a logout hook is added to `.bash_logout` / `.zlogout` that runs `rotator off`, so third-party keys are never left in your settings after you close the terminal.
- **Connectivity testing** -- `rotator test --provider <name>` hits the provider's `/models` endpoint to verify your key works.
- **Activation history** -- `rotator history` shows a timestamped log of every switch (keys are never displayed).
- **Web UI** — a Flask dashboard on `https://localhost:443` with automatic 80→443 redirect for point-and-click management.

## CLI Reference

```
rotator set <provider> [model] [--key KEY] [--url URL] [--name NAME]
rotator activate <name|id>
rotator off
rotator list
rotator current
rotator status
rotator keys
rotator forget-key <provider>
rotator delete <name|id>
rotator providers [--models]
rotator test --provider <name> [--key KEY] [--url URL]
rotator test --name <config>
rotator history [--count N]
rotator rollback
rotator install
rotator uninstall-hook
```

## Web UI

### Docker

```bash
docker compose up -d
# Open https://127.0.0.1 in a browser
```

### Bare-metal

```bash
sudo .venv/bin/python app.py
# HTTPS on https://127.0.0.1 (port 443)
# HTTP  on http://127.0.0.1  → 301 → HTTPS
```

Set `PORT=8443` to use a different port. Set `NO_TLS=1` to disable HTTPS (useful behind a reverse proxy that handles TLS).

The web interface lets you create, edit, activate, and delete configurations through a browser. It exposes the same functionality as the CLI via a REST API under `/api/`.

## How It Works

Code Pilot manages the `env` block inside `~/.claude/settings.json`. When you activate a provider, it writes the appropriate environment variables (`ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, model tier overrides, etc.) so Claude Code routes requests to your chosen backend. When you deactivate, those variables are removed and Claude Code falls back to its native Anthropic connection.

```
~/.claude/settings.json    <-- Claude Code reads this
~/.code-pilot-key      <-- Fernet secret (user-only perms)
~/.code-pilot-salt     <-- PBKDF2 salt (user-only perms)
rotator.db                 <-- SQLite: configs, backups, provider keys
```

## Requirements

- Docker and Docker Compose (for containerized deployment), **or**
- Python 3.8+ with Flask >= 3.0 and cryptography >= 42.0 (for bare-metal)
- Claude Code installed (`~/.claude/settings.json` must be writable)

## License

This project is licensed under the [GNU General Public License v3.0](LICENSE).

## Docker Deployment Details

The compose stack runs two containers:

| Container | Image | Purpose |
|---|---|---|
| `code-pilot` | Built from `Dockerfile` | Flask app + CLI on internal port 5000 |
| `code-pilot-nginx` | `nginx:alpine` | TLS termination, 80→443 redirect, reverse proxy |

### Volume mounts

| Host path | Container path | Purpose |
|---|---|---|
| `~/.claude/settings.json` | `/root/.claude/settings.json` | Claude Code config (read/write) |
| `~/.code-pilot-key` | `/root/.code-pilot-key` | Fernet encryption secret |
| `~/.code-pilot-salt` | `/root/.code-pilot-salt` | PBKDF2 salt |
| *named volume* `code-pilot-data` | `/app/data` | SQLite database persistence |
| *named volume* `code-pilot-certs` | `/etc/nginx/certs` | Auto-generated TLS certificates |

### Ports

| External | Internal | Purpose |
|---|---|---|
| `127.0.0.1:443` | nginx:443 | HTTPS web UI |
| `127.0.0.1:80` | nginx:80 | HTTP → HTTPS redirect |

Override with the `PORT` environment variable in `docker-compose.yml` if needed.

### Rebuilding

```bash
docker compose down
docker compose build --no-cache
docker compose up -d
```

## Contributing

Issues and pull requests are welcome at [github.com/mshermancyber/code-pilot](https://github.com/mshermancyber/code-pilot).
