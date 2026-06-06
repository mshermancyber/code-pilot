import os
import sqlite3
from flask import Flask, render_template, request, jsonify, send_from_directory
from database import (
    init_db, list_configs, get_config, get_active_config,
    save_config, update_config, activate_config, deactivate_all,
    delete_config, save_backup,
)
from settings_manager import read_settings, apply_config, clear_managed_env, get_current_env
from providers import PROVIDERS
from crypto import decrypt_value, mask_key

app = Flask(__name__)
app.json.sort_keys = False  # Preserve dict insertion order (e.g., provider dropdown)


@app.route("/assets/<path:filename>")
def serve_assets(filename):
    import os as _os
    assets_dir = _os.path.join(_os.path.dirname(__file__), "assets")
    return send_from_directory(assets_dir, filename)


@app.before_request
def ensure_db():
    init_db()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/providers")
def api_providers():
    return jsonify(PROVIDERS)


@app.route("/api/configs")
def api_list_configs():
    return jsonify(list_configs())


@app.route("/api/configs", methods=["POST"])
def api_save_config():
    data = request.json
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Request body must be JSON"}), 400
    if not (data.get("name") or "").strip() or not data.get("provider") or not data.get("base_url"):
        return jsonify({"error": "Name, provider, and base URL are required"}), 400
    if data["provider"] not in PROVIDERS:
        return jsonify({"error": f"Unknown provider: {data['provider']}"}), 400
    try:
        config_id = save_config(
            name=data["name"],
            provider=data["provider"],
            base_url=data["base_url"],
            api_key=data.get("api_key", ""),
            model=data.get("model", ""),
            extra_env=data.get("extra_env", {}),
            is_default=data.get("is_default", False),
        )
        return jsonify({"id": config_id, "message": "Configuration saved"})
    except sqlite3.IntegrityError:
        return jsonify({"error": f"A configuration named '{data['name']}' already exists"}), 409
    except Exception:
        import logging
        logging.exception("Failed to save config")
        return jsonify({"error": "Internal server error"}), 500


@app.route("/api/configs/<int:config_id>", methods=["PUT"])
def api_update_config(config_id):
    data = request.json
    if not data or not isinstance(data, dict):
        return jsonify({"error": "Request body must be JSON"}), 400
    existing = get_config(config_id, include_key=True)
    if not existing:
        return jsonify({"error": "Configuration not found"}), 404

    provider = data.get("provider", existing["provider"])
    if provider not in PROVIDERS:
        return jsonify({"error": f"Unknown provider: {provider}"}), 400

    api_key = data.get("api_key", "")
    if not api_key or api_key == existing.get("api_key", ""):
        api_key = existing.get("api_key", "")

    update_config(
        config_id=config_id,
        name=data.get("name", existing["name"]),
        provider=provider,
        base_url=data.get("base_url", existing["base_url"]),
        api_key=api_key,
        model=data.get("model", existing.get("model", "")),
        extra_env=data.get("extra_env", existing.get("extra_env", {})),
    )
    return jsonify({"message": "Configuration updated"})


@app.route("/api/configs/<int:config_id>/activate", methods=["POST"])
def api_activate_config(config_id):
    config = get_config(config_id, include_key=True)
    if not config:
        return jsonify({"error": "Configuration not found"}), 404

    current_settings = read_settings()
    save_backup(current_settings, config_id)

    activate_config(config_id)
    apply_config(config)

    return jsonify({"message": f"Activated: {config['name']}"})


@app.route("/api/configs/deactivate", methods=["POST"])
def api_deactivate():
    current_settings = read_settings()
    save_backup(current_settings)
    deactivate_all()
    clear_managed_env()
    return jsonify({"message": "All configurations deactivated"})


@app.route("/api/configs/<int:config_id>", methods=["DELETE"])
def api_delete_config(config_id):
    existing = get_config(config_id)
    if not existing:
        return jsonify({"error": "Configuration not found"}), 404
    if existing.get("is_default"):
        return jsonify({"error": "Cannot delete the default configuration"}), 400
    delete_config(config_id)
    return jsonify({"message": "Configuration deleted"})


@app.route("/api/configs/<int:config_id>/key")
def api_get_key(config_id):
    config = get_config(config_id, include_key=False)
    if not config:
        return jsonify({"error": "Configuration not found"}), 404
    return jsonify({"api_key": config.get("api_key_masked", "")})


@app.route("/api/current-settings")
def api_current_settings():
    settings = read_settings()
    env = settings.get("env", {})
    masked_env = {}
    for k, v in env.items():
        if any(s in k.lower() for s in ("key", "secret", "token", "auth", "pass")):
            masked_env[k] = mask_key(v) if v else ""
        else:
            masked_env[k] = v
    if masked_env:
        settings["env"] = masked_env
    return jsonify(settings)


@app.route("/api/current-env")
def api_current_env():
    env = get_current_env()
    masked = {}
    for k, v in env.items():
        if any(s in k.lower() for s in ("key", "secret", "token", "auth", "pass")):
            masked[k] = mask_key(v) if v else ""
        else:
            masked[k] = v
    return jsonify(masked)


@app.route("/api/store-default", methods=["POST"])
def api_store_default():
    """Capture current settings.json as the User Default config."""
    settings = read_settings()
    env = settings.get("env", {})

    existing_configs = list_configs()
    default_exists = any(c["is_default"] for c in existing_configs)
    if default_exists:
        return jsonify({"message": "Default config already exists", "skipped": True})

    save_config(
        name="User Default (Original)",
        provider="anthropic",
        base_url=PROVIDERS["anthropic"]["base_url"],
        api_key=env.get("ANTHROPIC_AUTH_TOKEN", "") or env.get("ANTHROPIC_API_KEY", ""),
        model=PROVIDERS["anthropic"]["models"]["opus"],
        extra_env={k: v for k, v in env.items()
                   if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
                                "ANTHROPIC_BASE_URL", "CLAUDE_MODEL")},
        is_default=True,
    )
    save_backup(settings)
    return jsonify({"message": "Current settings stored as User Default"})


if __name__ == "__main__":
    import threading
    import ssl
    from http.server import HTTPServer, BaseHTTPRequestHandler

    init_db()

    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", 443))
    no_tls = os.environ.get("NO_TLS", "").strip() in ("1", "true", "yes")

    if no_tls:
        # --- Plain HTTP mode (behind nginx or other TLS-terminating proxy) ---
        print(f"✈  Code Pilot → http://{host}:{port}")
        app.run(host=host, port=port, debug=False)

    else:
        # --- HTTP → HTTPS redirect server on port 80 ---
        class _RedirectHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(301)
                self.send_header("Location", f"https://{host}:{port}{self.path}" if port != 443 else f"https://{host}{self.path}")
                self.end_headers()
            do_HEAD = do_GET
            def log_message(self, format, *args):
                pass

        def _start_redirect():
            try:
                HTTPServer((host, 80), _RedirectHandler).serve_forever()
            except PermissionError:
                print("⚠  Port 80 requires root. Run with sudo:  sudo .venv/bin/python app.py")
            except OSError as e:
                print(f"⚠  Redirect server skipped (port 80): {e}")

        threading.Thread(target=_start_redirect, daemon=True).start()

        # --- Self-signed certificate (generated once, stored in .certs/) ---
        cert_dir = os.path.join(os.path.dirname(__file__), ".certs")
        cert_file = os.path.join(cert_dir, "cert.pem")
        key_file = os.path.join(cert_dir, "key.pem")

        if not os.path.exists(cert_dir):
            os.makedirs(cert_dir, mode=0o700, exist_ok=True)
        if not os.path.exists(cert_file) or not os.path.exists(key_file):
            import datetime
            from cryptography import x509
            from cryptography.x509.oid import NameOID
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import rsa

            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Code Pilot")])
            now = datetime.datetime.now(datetime.timezone.utc)
            cert = (
                x509.CertificateBuilder()
                .subject_name(subject)
                .issuer_name(issuer)
                .public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now)
                .not_valid_after(now + datetime.timedelta(days=3650))
                .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                .sign(key, hashes.SHA256())
            )
            key_fd = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with open(key_fd, "wb") as f:
                f.write(key.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.PKCS8,
                    encryption_algorithm=serialization.NoEncryption(),
                ))
            cert_fd = os.open(cert_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with open(cert_fd, "wb") as f:
                f.write(cert.public_bytes(serialization.Encoding.PEM))
            print(f"🔐 Self-signed certificate → {cert_dir}/")

        ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_context.load_cert_chain(cert_file, key_file)

        print(f"✈  Code Pilot → https://{host}{':' + str(port) if port != 443 else ''}")
        print(f"   HTTP redirect  → http://{host} → https")
        app.run(host=host, port=port, ssl_context=ssl_context, debug=False)
