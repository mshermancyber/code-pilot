# Code Pilot User Guide

## Table of Contents

1. [Installation](#installation)
2. [First-Time Setup](#first-time-setup)
3. [Setting a Provider](#setting-a-provider)
4. [Switching Between Providers](#switching-between-providers)
5. [Managing API Keys](#managing-api-keys)
6. [Testing Connectivity](#testing-connectivity)
7. [Viewing Status and History](#viewing-status-and-history)
8. [Backup and Rollback](#backup-and-rollback)
9. [Using the Web UI](#using-the-web-ui)
10. [Shell Logout Hook](#shell-logout-hook)
11. [Local Models (Ollama / LM Studio)](#local-models-ollama--lm-studio)
12. [Troubleshooting](#troubleshooting)

---

## Installation

### Prerequisites

- Python 3.8 or later
- `pip` (Python package manager)
- Claude Code installed and configured (`~/.claude/settings.json` exists)

### Steps

**Option A — Docker (recommended):**

```bash
git clone https://github.com/mshermancyber/code-pilot.git
cd code-pilot
docker compose up -d
# Web UI → https://127.0.0.1
# CLI    → docker compose exec code-pilot python cli.py install
```

**Option B — Bare-metal (pip):**

```bash
git clone https://github.com/mshermancyber/code-pilot.git
cd code-pilot
pip install -r requirements.txt
python cli.py install
```

The `install` command does three things:

1. Creates a `rotator` wrapper script in `~/.local/bin/` so you can run it from anywhere.
2. Makes the CLI executable.
3. Adds a logout hook to `.bash_logout` and `.zlogout` (see [Shell Logout Hook](#shell-logout-hook)).

If `~/.local/bin` is not in your `PATH`, add it:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Add that line to your `.bashrc` or `.zshrc` to make it permanent.

---

## First-Time Setup

Before switching providers, check what's available:

```bash
rotator providers
```

To see each provider's model lineup:

```bash
rotator providers --models
```

Output shows each provider, whether you have a key stored, and (with `--models`) the Opus/Sonnet/Haiku/Subagent tier mappings.

---

## Setting a Provider

The `set` command is the primary way to configure and activate a provider. The first time you use a provider, pass your API key with `--key`:

```bash
rotator set openrouter --key YOUR_API_KEY
```

This does several things at once:

1. Stores the API key (encrypted) for the `openrouter` provider.
2. Creates a named configuration (`OpenRouter -- anthropic/claude-sonnet-4`).
3. Activates it by writing the correct env vars to `~/.claude/settings.json`.
4. Backs up your previous settings automatically.

### Specifying a Model

Each provider has a default model. To use a different one:

```bash
rotator set openrouter openai/gpt-4o --key YOUR_API_KEY
```

### Custom Config Name

```bash
rotator set groq --key YOUR_API_KEY --name "Groq Fast"
```

### Custom Base URL

```bash
rotator set ollama --url http://<your-server-ip>:11434
```

---

## Switching Between Providers

Once you have keys stored, switching is instant -- no need to pass `--key` again:

```bash
# First time: store the key
rotator set groq --key YOUR_API_KEY

# Later: just name the provider
rotator set groq

# Or activate a saved config by name
rotator activate "Groq"

# Or by numeric ID (shown in `rotator list`)
rotator activate 3
```

### Deactivating Everything

```bash
rotator off
```

This removes all managed env vars from `settings.json`, returning Claude Code to its native Anthropic connection (Max plan defaults). The logout hook runs this automatically when your shell exits.

---

## Managing API Keys

### Viewing Stored Keys

```bash
rotator keys
```

Keys are always displayed masked (e.g., `sk-o****abc1`). The full key is never printed to the terminal.

### Updating a Key

Run `set` with the new key:

```bash
rotator set openrouter --key YOUR_NEW_API_KEY
```

The provider-level key is updated; any config using that provider picks it up automatically.

### Removing a Key

```bash
rotator forget-key openrouter
```

This removes the stored key for that provider. Existing configs referencing it will fail until a new key is provided.

### How Keys Are Stored

Keys are encrypted using Fernet symmetric encryption. The encryption key is derived via PBKDF2-HMAC-SHA256 (480 000 iterations) from a random secret stored at `~/.code-pilot-key`. The salt lives at `~/.code-pilot-salt`. Both files are locked to owner-only permissions (`chmod 600`).

---

## Testing Connectivity

Before relying on a provider, verify it's reachable:

```bash
# Test by provider name (uses stored key)
rotator test --provider groq

# Test a saved config
rotator test --name "Groq Fast"

# Override the key for this test only
rotator test --provider openai --key YOUR_API_KEY
```

The test hits the provider's `/models` endpoint and reports the HTTP status and available models.

---

## Viewing Status and History

### Current State

```bash
# One-liner (useful in scripts or shell prompts)
rotator current

# Full settings.json env block
rotator status
```

### Saved Configurations

```bash
rotator list
```

Shows all configs with their ID, name, provider, model, and whether they're active or the default.

### Activation History

```bash
rotator history

# Show last 50 entries
rotator history --count 50
```

Displays a timestamped log of every provider switch. API keys are never included in history output.

---

## Backup and Rollback

Every `set`, `activate`, or `off` command automatically backs up your current `settings.json` before making changes.

To restore the most recent backup:

```bash
rotator rollback
```

This deactivates all configs and writes the backed-up settings to `~/.claude/settings.json`.

---

## Using the Web UI

Code Pilot includes a Flask-based web dashboard with an nginx reverse proxy for TLS termination.

### Docker (recommended)

```bash
docker compose up -d
# Open https://127.0.0.1 in a browser
```

Certificates are auto-generated on first start and persisted in a Docker volume.

### Bare-metal

```bash
sudo .venv/bin/python app.py
```

Flask serves HTTPS directly on port 443 with a self-signed certificate. HTTP on port 80 automatically redirects to HTTPS.

Override the port with `PORT=8443` or disable TLS with `NO_TLS=1` (useful behind a reverse proxy).

- View and search all saved configurations
- Create new configs with a form
- Edit existing configs (the API key field shows the masked value; leave it unchanged to keep the current key)
- Activate or deactivate configs with a click
- Delete configs
- View current `settings.json` state

The web UI uses the same database and settings logic as the CLI, so changes made in either place are immediately reflected in the other.

### REST API

The web UI is backed by a JSON API:

| Endpoint | Method | Description |
|---|---|---|
| `/api/providers` | GET | List all supported providers |
| `/api/configs` | GET | List saved configurations |
| `/api/configs` | POST | Create a new configuration |
| `/api/configs/<id>` | PUT | Update a configuration |
| `/api/configs/<id>` | DELETE | Delete a configuration |
| `/api/configs/<id>/activate` | POST | Activate a configuration |
| `/api/configs/deactivate` | POST | Deactivate all |
| `/api/configs/<id>/key` | GET | Retrieve masked API key |
| `/api/current-settings` | GET | Current settings.json contents |
| `/api/current-env` | GET | Current env block only |
| `/api/store-default` | POST | Capture current settings as default |

---

## Shell Logout Hook

When you run `rotator install`, a line is added to `~/.bash_logout` and `~/.zlogout`:

```bash
rotator off 2>/dev/null  # code-pilot logout hook
```

This ensures that when you close your terminal or log out, Claude Code's settings are restored to clean Anthropic defaults. Third-party API keys are never left active in `settings.json` after a session ends.

To remove the hooks without uninstalling Code Pilot:

```bash
rotator uninstall-hook
```

---

## Local Models (Ollama / LM Studio)

### Ollama

```bash
# Default (llama3.1:latest on localhost:11434)
rotator set ollama

# Specific model
rotator set ollama qwen2.5-coder:32b

# Remote Ollama server
rotator set ollama --url http://<your-server-ip>:11434
```

No API key is needed. Make sure Ollama is running and the model is pulled before activating.

### LM Studio

```bash
# Default (localhost:1234)
rotator set lm_studio

# Custom port
rotator set lm_studio --url http://localhost:8080/v1
```

The model name in Code Pilot must match the model loaded in LM Studio's server tab.

---

## Troubleshooting

### "No API key stored for ..."

You haven't provided a key for that provider yet. Add one:

```bash
rotator set <provider> --key YOUR_KEY
```

### Settings aren't taking effect

Claude Code reads `~/.claude/settings.json` at startup. If you changed providers while Claude Code was running, restart your Claude Code session for the new settings to take effect.

### Test shows HTTP 401

Your API key is invalid or expired. Update it:

```bash
rotator set <provider> --key NEW_KEY
```

### Encryption key files missing

If `~/.code-pilot-key` or `~/.code-pilot-salt` are deleted, stored keys become unrecoverable. Re-add your API keys:

```bash
rotator set <provider> --key YOUR_KEY
```

New encryption key material is generated automatically.

### Web UI won't start

**Docker:** Check container status:

```bash
docker compose ps
docker compose logs code-pilot
docker compose logs code-pilot-nginx
```

**Bare-metal:** Make sure Flask is installed:

```bash
pip install flask
```

### Removing Code Pilot

```bash
rotator uninstall-hook          # Remove logout hooks
rm ~/.local/bin/rotator         # Remove CLI wrapper
rm ~/.code-pilot-key        # Remove encryption key
rm ~/.code-pilot-salt       # Remove encryption salt
rm -rf /path/to/code-pilot      # Remove project files
```

Run `rotator off` first to restore clean Anthropic defaults in `settings.json`.
