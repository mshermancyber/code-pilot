# Code Pilot — Project Directives

Repository: [github.com/mshermancyber/code-pilot](https://github.com/mshermancyber/code-pilot)

## Incident Log

### 2026-06-06 — Full project directory deletion by test cleanup code

**What happened:** A Python validation script used `shutil.rmtree(Path(DB_PATH).parent)` after restoring `DB_PATH` to its real value. The `parent` of the real `DB_PATH` is the project root, so the entire project directory was deleted — including `.git/`, `backups/`, and all source files.

**Root cause:** Test code mutated `DB_PATH` to a temp directory, then restored it to the real path in a `finally` block, then attempted to clean up the temp directory by calling `rmtree` on `DB_PATH.parent`. After restoration, `DB_PATH.parent` pointed at the project root, not the temp directory.

**What was lost:**
- All source files (reconstructed from context memory)
- `.git/` directory and full commit history (re-initialized fresh)
- All `backups/*.tar.gz` archives (gone with the directory)

**What survived:**
- `~/.claude/settings.json` and `settings.json.orig` — outside project directory
- `~/.code-pilot-key` and `~/.code-pilot-salt` — outside project directory
- Original file snapshots — backed up off-project to user's server

**How to prevent recurrence:**

1. **Never mutate a module-level path constant in test code without also guarding the cleanup.** If you must override `DB_PATH`, capture the temp directory in a separate variable and clean that up directly. Never derive the cleanup target from the (possibly restored) module constant.

   ```python
   # SAFE pattern:
   temp_dir = Path(tempfile.mkdtemp())
   original_db = db_module.DB_PATH
   db_module.DB_PATH = temp_dir / 'test.db'
   try:
       # ... test code ...
   finally:
       db_module.DB_PATH = original_db
       shutil.rmtree(str(temp_dir), ignore_errors=True)  # explicit, never derived from DB_PATH
   ```

2. **Never call `rmtree` on a path derived from `Path.parent` of a module constant.** The parent chain can surprise you. Use an explicit, hardcoded temp directory variable instead.

3. **Before running cleanup code, verify what you're deleting.** Add an assertion that the path contains a sentinel marker (e.g., `assert 'tmp' in str(path)`) before calling `rmtree`.

4. **The backups directory is inside the project.** A project-root `rmtree` kills backups too. For defense in depth, consider an off-site backup location (e.g., `~/.local/share/code-pilot/backups/`).

5. **Keep an off-project backup** — the disaster-recovery copy of original files is stored on the user's server, outside the project directory.

### Safety rules for all future work

- **Before any `rmtree`, `shutil.rmtree`, or `Path.unlink` in test/validation code:** print the path and ask the user to confirm if it's outside `/tmp/` or a temp directory.
- **Test/validation scripts must use a dedicated temp directory** created with `tempfile.mkdtemp()`, stored in a local variable, and cleaned up by referencing that local variable directly — never derived from a module attribute.
- **Original file snapshots are stored off-project** on the user's server for disaster recovery. Do not rely on in-project copies.

## Backup Policy

Before making any changes to source files, create a timestamped backup archive.

- **Format:** `tar.gz` archives stored in `./backups/`
- **Naming:** `backup-YYYY-MM-DD-HHMMSS.tar.gz`
- **Retention:** Keep at most **7** backup copies. When creating a new backup, delete the oldest archive(s) if the count exceeds 7.
- **Scope:** Archive all source files (`*.py`, `*.js`, `*.css`, `*.html`, `*.md`, `*.txt`, `LICENSE`, `requirements.txt`). Exclude `__pycache__/`, `.venv/`, `*.db`, `.git/`, `.claude/`, `backups/`, and `releases/`.
- **Trigger:** A backup must be taken before every batch of file modifications in a session. One backup per change-set is sufficient (not per-file).

Example:
```bash
tar -czf ./backups/backup-$(date +%Y-%m-%d-%H%M%S).tar.gz \
  --exclude='__pycache__' --exclude='.venv' --exclude='*.db' --exclude='.git' \
  --exclude='.claude' --exclude='backups' --exclude='releases' \
  -C . .
ls -t ./backups/backup-*.tar.gz | tail -n +8 | xargs -r rm --
```

## Build and Release Rules

1. **Do not change installed versions.** The versions pinned in `requirements.txt` and any system-level packages must not be modified during builds or releases.
2. **Do not change ports.** The web UI port (`443` with 80→443 redirect) and any provider default ports (e.g., Ollama `11434`, LM Studio `1234`) are fixed. Use the `PORT` environment variable to override the web UI port at runtime (e.g., `PORT=8080 python app.py`).
3. **Do not modify the running container.** Never install, remove, or upgrade system packages, Python packages, or container-level configuration as part of a build. Builds produce release artifacts only.
4. **Release artifacts** go into `./releases/{version}/` (e.g., `./releases/v1.0.0/`). Each release directory must be self-contained with all files needed to run the application.
5. **Do not place new files outside this project directory.** All project files stay within this project directory.

## Information Scrubbing Policy

Before any commit, push, or release build, verify that source files and documentation contain **none** of the following:

- Personal names, usernames, or account identifiers (e.g., first/last names, OS usernames)
- Email addresses
- Private/internal IP addresses (anything other than `127.0.0.1` / `localhost`). Use `<your-server-ip>` as a placeholder when documenting remote connections.
- API keys, tokens, or secrets (real or resembling real). Use `YOUR_API_KEY` as a placeholder in documentation.
- References to specific employers, organizations, agencies, or internal infrastructure
- Server hostnames, internal domain names, or environment-specific paths

**Allowed:** The GitHub repository URL (`mshermancyber/code-pilot`), localhost/127.0.0.1 references, provider API endpoint URLs (these are public), and clearly-fake example key prefixes that match provider documentation (e.g., `sk-or-...`, `gsk_...`).

## Project Structure

```
./
├── CLAUDE.md              # This file — project directives + incident log
├── README.MD              # Project overview (GitHub landing page)
├── UserGuide.md           # End-user documentation
├── LICENSE                # GPL-3.0
├── requirements.txt       # Python dependencies (version-pinned)
├── .gitignore             # Git exclusions
├── .dockerignore          # Docker build exclusions
├── Dockerfile             # Python 3.14-slim container image
├── docker-compose.yml     # Multi-container deployment (Flask + nginx)
├── app.py                 # Flask web UI server (127.0.0.1:443, self-signed TLS, 80→443 redirect)
├── cli.py                 # CLI entry point (`rotator` command)
├── database.py            # SQLite data layer (configs, backups, provider_keys)
├── providers.py           # Provider registry (13 providers, models, URLs, tiers)
├── settings_manager.py    # Claude Code ~/.claude/settings.json read/write
├── crypto.py              # Fernet encryption for API key storage at rest
├── templates/
│   └── index.html         # Web UI template
├── static/
│   ├── app.js             # Web UI client logic (vanilla JS)
│   └── style.css          # Web UI styles (dark theme)
├── assets/
│   ├── code-pilot-logo.svg    # SVG app icon
│   └── code-pilot-logo-*.png  # PNG favicon sizes (16, 32, 180)
├── nginx/
│   ├── nginx.conf         # Reverse proxy config (80→443 redirect, TLS termination)
│   └── entrypoint.sh      # Self-signed cert generator on first run
├── backups/               # Rolling backup archives (max 7)
├── releases/              # Versioned release artifacts
│   ├── v1.0.0/            # Self-contained release directory
│   └── *.tar.gz           # Portable release bundles
└── .venv/                 # Python virtual environment (gitignored)
```

## Tech Stack

- Python 3.8+ (Flask>=3.0, cryptography>=42.0)
- SQLite (WAL mode, local file — `rotator.db`)
- Vanilla JS frontend (no build step)
- Fernet encryption (AES-128-CBC + HMAC-SHA256, PBKDF2 key derivation)
- Docker Compose with nginx:alpine reverse proxy (TLS termination, self-signed certs)
- Runs on `127.0.0.1:443` with self-signed TLS (80→443 redirect, overridable via `PORT` env var)

## Security Posture

- API keys encrypted at rest via Fernet; decrypted only when written to `settings.json`
- Encryption key material in `~/.code-pilot-key` and `~/.code-pilot-salt` (mode 600)
- Web UI binds to `127.0.0.1` only — no LAN exposure
- Flask debug mode **disabled** in all environments
- All SQL queries use parameterized statements (no SQL injection)
- All user-controlled strings in UI pass through `esc()` for XSS prevention
- Provider validation on all config save/update paths
- Sensitive env vars masked in API responses and CLI output
