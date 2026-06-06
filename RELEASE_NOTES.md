# Code Pilot v1.0.2 — Release Notes

**Released:** 2026-06-06

## Overview

Code Pilot is a multi-provider API gateway configuration manager for Claude Code.
Switch between 13 AI providers with a single command — web UI or CLI.

## What's Changed (v1.0.1 → v1.0.2)

- **Docker Compose deployment** — two-container stack (Flask + nginx:alpine) with TLS termination, auto-generated self-signed certificates, and persistent volumes for database and certs. Single-command start: `docker compose up -d`.
- **nginx reverse proxy** — proper TLS termination at the edge, 80→443 redirect, proxy headers forwarded. No more `sudo` required for privileged ports.
- **Updated documentation** — Docker deployment is now the recommended path. README includes volume mount table, port map, and rebuild instructions. UserGuide covers both Docker and bare-metal installation.
- **Expanded .gitignore / .dockerignore** — clean builds, no log or env file leakage.
- **Project assets** — SVG and PNG app icons (favicon sizes 16, 32, 180).

## What's Included (from v1.0.1)

- **13 providers** with latest June 2026 models
  - Anthropic (Claude Opus 4.8, Sonnet 4.6, Haiku 4.5)
  - OpenAI (GPT-5, GPT-4.1, o4-mini)
  - Google Gemini (3.5 Flash, 3.1 Pro)
  - Grok/xAI (Grok 4.3, Build 0.1, Code Fast 1)
  - DeepSeek (V4 Pro, V4 Flash)
  - Together AI (Llama 4 Maverick, Scout)
  - Groq (Llama 4, Qwen 3)
  - OpenRouter (unified gateway)
  - Ollama (local models)
  - LM Studio (local models)
  - Hugging Face Inference API
  - Meta Llama API
  - Mistral AI
- **Web UI** — Flask dashboard with nginx reverse proxy on localhost:443 (self-signed TLS, 80→443 redirect)
- **CLI** — `rotator` command with set/activate/off/list/status/history/test
- **Fernet AES encryption** for API keys at rest
- **Atomic settings.json writes** — temp file + rename prevents corruption
- **Shell logout hooks** — auto-restore clean Anthropic defaults on shell exit
- **Activation history** with rollback support

## Security

- API keys encrypted with Fernet (AES-128-CBC + HMAC-SHA256)
- Key material stored in `~/.code-pilot-key` (mode 600)
- Web UI bound to 127.0.0.1 only
- Debug mode disabled in production
- No secrets in source — all examples use placeholder values
- TLS certificates auto-generated per deployment

## Requirements

- **Docker:** Docker Engine + Docker Compose (recommended)
- **Bare-metal:** Python 3.8+, Flask >= 3.0, cryptography >= 42.0
- Claude Code installed (`~/.claude/settings.json` must be writable)
