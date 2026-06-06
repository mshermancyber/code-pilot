#!/usr/bin/env python3
import argparse
import os
import shlex
import stat
import sys
import urllib.request
import urllib.error
import json
from pathlib import Path
from database import (
    init_db, list_configs, get_config, save_config,
    activate_config, deactivate_all, delete_config, save_backup,
    get_history, get_latest_backup,
    save_provider_key, get_provider_key, list_provider_keys, delete_provider_key,
    update_config,
)
from settings_manager import read_settings, apply_config, clear_managed_env, write_settings
from providers import PROVIDERS
from crypto import mask_key

LOGOUT_MARKER = "# code-pilot logout hook"
_OLD_LOGOUT_MARKER = "# claude-rotator logout hook"


def cmd_set(args):
    """Set provider + model. Key stored once per provider, reused automatically."""
    init_db()

    provider_key = resolve_provider(args.provider)
    if not provider_key:
        print(f"Unknown provider: {args.provider}")
        print(f"Available: {', '.join(PROVIDERS)}")
        sys.exit(1)

    p = PROVIDERS[provider_key]
    model = args.model or p["default_model"]
    base_url = args.url or p["base_url"]

    # Key logic: --key flag saves to provider_keys. Otherwise pull stored key.
    if args.key:
        save_provider_key(provider_key, args.key)
        api_key = args.key
    else:
        api_key = get_provider_key(provider_key)

    if p["api_key_required"] and not api_key:
        print(f"No API key stored for {p['name']}. Provide one with --key:")
        print(f"  rotator set {args.provider} {model} --key YOUR_KEY")
        sys.exit(1)

    name = args.name or f"{p['name']} — {model}"

    # Upsert config
    existing = [c for c in list_configs() if c["name"] == name]
    if existing:
        config_id = existing[0]["id"]
        extra_env = existing[0].get("extra_env", {})
        update_config(config_id, name, provider_key, base_url, api_key, model, extra_env)
    else:
        config_id = save_config(name, provider_key, base_url, api_key, model)

    save_backup(read_settings(), config_id)
    activate_config(config_id)
    cfg = get_config(config_id, include_key=True)
    apply_config(cfg)

    tiers = p.get("models", {})
    print(f"Activated: {name}")
    print(f"  Provider:  {p['name']}")
    print(f"  Base URL:  {base_url}")
    print(f"  Model:     {model}")
    if isinstance(tiers, dict) and tiers:
        print(f"  Opus:      {tiers.get('opus', '—')}")
        print(f"  Sonnet:    {tiers.get('sonnet', '—')}")
        print(f"  Haiku:     {tiers.get('haiku', '—')}")
        print(f"  Subagent:  {tiers.get('subagent', '—')}")
    if api_key:
        print(f"  API Key:   {mask_key(api_key)}")
    print(f"  Written to ~/.claude/settings.json")


def cmd_activate(args):
    """Activate a saved config by name or ID."""
    init_db()
    match = find_config(args.name)

    # Refresh the key from provider-level storage
    stored_key = get_provider_key(match["provider"])

    save_backup(read_settings(), match["id"])
    activate_config(match["id"])
    cfg = get_config(match["id"], include_key=True)
    if stored_key:
        cfg["api_key"] = stored_key
    apply_config(cfg)
    print(f"Activated: {match['name']}")


def cmd_off(args):
    """Deactivate all and restore clean Anthropic Max plan settings."""
    init_db()
    save_backup(read_settings())
    deactivate_all()
    clear_managed_env()
    print("Deactivated. Restored to default Anthropic (Max plan) settings.")


def cmd_list(args):
    """List saved configs."""
    init_db()
    configs = list_configs()
    if not configs:
        print("No saved configurations.")
        return

    for c in configs:
        flags = []
        if c["is_active"]:
            flags.append("ACTIVE")
        if c["is_default"]:
            flags.append("DEFAULT")
        flag_str = f" [{', '.join(flags)}]" if flags else ""
        pname = PROVIDERS.get(c["provider"], {}).get("name", c["provider"])
        print(f"  [{c['id']}] {c['name']}{flag_str}")
        print(f"       {pname} | {c['model'] or 'no model'} | {c['base_url']}")


def cmd_keys(args):
    """List stored provider API keys (masked)."""
    init_db()
    keys = list_provider_keys()
    if not keys:
        print("No provider keys stored.")
        return

    print(f"  {'Provider':<18} {'Key':<40} {'Updated'}")
    print(f"  {'─' * 18} {'─' * 40} {'─' * 20}")
    for k in keys:
        pname = PROVIDERS.get(k["provider"], {}).get("name", k["provider"])
        print(f"  {pname:<18} {k['api_key_masked']:<40} {k['updated_at']}")


def cmd_forget_key(args):
    """Remove a stored provider key."""
    init_db()
    provider_key = resolve_provider(args.provider)
    if not provider_key:
        print(f"Unknown provider: {args.provider}")
        sys.exit(1)
    delete_provider_key(provider_key)
    pname = PROVIDERS.get(provider_key, {}).get("name", provider_key)
    print(f"Removed stored key for {pname}.")


def cmd_delete(args):
    """Delete a config by name or ID."""
    init_db()
    match = find_config(args.name)
    cfg = get_config(match["id"])
    if cfg and cfg.get("is_default"):
        print("Cannot delete the default configuration.")
        sys.exit(1)
    if not delete_config(match["id"]):
        print("Delete failed.")
        sys.exit(1)
    print(f"Deleted: {match['name']}")


def cmd_providers(args):
    """List available providers and their models."""
    init_db()
    stored = {k["provider"]: k for k in list_provider_keys()}
    for key, p in PROVIDERS.items():
        has_key = stored.get(key, {}).get("has_key", False)
        key_indicator = " [key stored]" if has_key else ""
        print(f"  {key:<16} {p['name']}{key_indicator}")
        if args.models:
            tiers = p.get("models", {})
            if isinstance(tiers, dict):
                print(f"    {'':16} opus={tiers.get('opus', '—')}  sonnet={tiers.get('sonnet', '—')}")
                print(f"    {'':16} haiku={tiers.get('haiku', '—')}  subagent={tiers.get('subagent', '—')}")
            all_models = p.get("all_models", [])
            if all_models:
                print(f"    {'':16} all: {', '.join(all_models)}")


def cmd_status(args):
    """Show current settings.json env block."""
    settings = read_settings()
    env = settings.get("env", {})
    if not env:
        print("No env vars in settings.json (clean Anthropic Max plan config)")
    else:
        for k, v in env.items():
            if any(s in k.lower() for s in ("key", "secret", "token", "auth", "pass")):
                v = mask_key(v)
            print(f"  {k}={v}")

    init_db()
    configs = list_configs()
    active = next((c for c in configs if c["is_active"]), None)
    if active:
        print(f"\nActive config: {active['name']}")
    else:
        print("\nNo active config — using Anthropic Max plan defaults.")


def cmd_current(args):
    """One-liner: print active config name or 'anthropic (default)'."""
    init_db()
    configs = list_configs()
    active = next((c for c in configs if c["is_active"]), None)
    if active:
        pname = PROVIDERS.get(active["provider"], {}).get("name", active["provider"])
        print(f"{pname}: {active['model'] or 'default'}")
    else:
        print("anthropic (Max plan default)")


def cmd_rollback(args):
    """Restore settings.json from the previous backup."""
    init_db()
    backup = get_latest_backup()
    if not backup:
        print("No backups available.")
        sys.exit(1)

    save_backup(read_settings())
    deactivate_all()
    write_settings(backup["settings_json"])
    print(f"Rolled back to backup from {backup['backed_up_at']}")
    env = backup["settings_json"].get("env", {})
    if env:
        for k, v in env.items():
            if any(s in k.lower() for s in ("key", "secret", "token", "auth", "pass")):
                v = mask_key(v)
            print(f"  {k}={v}")
    else:
        print("  Clean config (no env vars)")


def cmd_test(args):
    """Test a provider's connectivity using stored or provided key."""
    init_db()

    if args.name:
        match = find_config(args.name)
        cfg = get_config(match["id"], include_key=True)
        base_url = cfg["base_url"]
        api_key = cfg.get("api_key", "") or get_provider_key(cfg["provider"])
        provider_key = cfg["provider"]
        label = match["name"]
    else:
        provider_key = resolve_provider(args.provider)
        if not provider_key:
            print(f"Unknown provider: {args.provider}")
            sys.exit(1)
        p = PROVIDERS[provider_key]
        base_url = args.url or p["base_url"]
        api_key = args.key or get_provider_key(provider_key)
        label = p["name"]

    p = PROVIDERS.get(provider_key, {})

    test_url = base_url.rstrip("/")
    if not test_url.endswith("/models"):
        test_url += "/models"
    if provider_key == "anthropic":
        test_url = base_url.rstrip("/") + "/v1/models"

    print(f"Testing: {label}")
    print(f"  URL: {test_url}")
    print(f"  Auth: {'***' if api_key else 'none'}")

    headers = {}
    if api_key:
        if provider_key == "anthropic":
            headers["x-api-key"] = api_key
            headers["anthropic-version"] = "2023-06-01"
        else:
            headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(test_url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = json.loads(resp.read())
            models = []
            if "data" in body:
                models = [m.get("id", "?") for m in body["data"][:10]]
            elif "models" in body:
                models = [m.get("id", m.get("name", "?")) for m in body["models"][:10]]
            print(f"  Status: {resp.status} OK")
            if models:
                total = len(body.get("data", body.get("models", [])))
                print(f"  Models found: {total}  (showing first 10)")
                for m in models:
                    print(f"    - {m}")
            else:
                print(f"  Connection successful (no model list in response)")
    except urllib.error.HTTPError as e:
        print(f"  FAILED: HTTP {e.code}")
        if e.code == 401:
            print(f"  Bad API key or unauthorized.")
        elif e.code == 403:
            print(f"  Forbidden — key may lack permissions.")
        else:
            try:
                print(f"  Response: {e.read().decode()[:200]}")
            except Exception:
                pass
    except urllib.error.URLError as e:
        print(f"  FAILED: {e.reason}")
        print(f"  Check that the URL is correct and the service is running.")
    except Exception as e:
        print(f"  FAILED: {e}")


def cmd_history(args):
    """Show activation history. No keys are ever shown."""
    init_db()
    entries = get_history(limit=args.count)
    if not entries:
        print("No history yet.")
        return

    print(f"  {'When':<22} {'Config':<36} {'Provider'}")
    print(f"  {'─' * 22} {'─' * 36} {'─' * 16}")
    for e in entries:
        when = e["backed_up_at"] or "?"
        name = e["config_name"] or "(deleted config)"
        prov = PROVIDERS.get(e["provider"] or "", {}).get("name", e.get("provider") or "—")
        print(f"  {when:<22} {name:<36} {prov}")


def cmd_install(args):
    """Install 'rotator' command and shell logout hook."""
    cli_path = Path(__file__).resolve()
    bin_dir = Path.home() / ".local" / "bin"
    link_path = bin_dir / "rotator"

    bin_dir.mkdir(parents=True, exist_ok=True)
    cli_path.chmod(cli_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    safe_path = shlex.quote(str(cli_path))
    wrapper = f"#!/usr/bin/env bash\nexec python3 {safe_path} \"$@\"\n"
    link_path.write_text(wrapper)
    link_path.chmod(link_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    path_dirs = os.environ.get("PATH", "").split(":")
    in_path = str(bin_dir) in path_dirs

    print(f"Installed: {link_path}")
    if not in_path:
        print(f'  Add to PATH: export PATH="$HOME/.local/bin:$PATH"')
    else:
        print(f"  'rotator' available from anywhere.")

    # Install logout hooks
    hook_line = f'{shlex.quote(str(link_path))} off 2>/dev/null  {LOGOUT_MARKER}'
    hooks_installed = []
    for rc in [Path.home() / ".bash_logout", Path.home() / ".zlogout"]:
        existing = rc.read_text() if rc.exists() else ""
        if _OLD_LOGOUT_MARKER in existing:
            lines = existing.splitlines()
            filtered = [l for l in lines if _OLD_LOGOUT_MARKER not in l]
            rc.write_text("\n".join(filtered) + "\n" if filtered else "")
            existing = rc.read_text()
        if LOGOUT_MARKER in existing:
            continue
        with open(rc, "a") as f:
            f.write(f"\n{hook_line}\n")
        hooks_installed.append(rc.name)

    if hooks_installed:
        print(f"  Logout hook added to: {', '.join(hooks_installed)}")
        print(f"  On shell exit, settings.json restores to clean Anthropic defaults.")
    else:
        print(f"  Logout hooks already installed.")


def cmd_uninstall_hook(args):
    """Remove logout hooks only (keeps rotator command)."""
    removed = []
    for rc in [Path.home() / ".bash_logout", Path.home() / ".zlogout"]:
        if not rc.exists():
            continue
        lines = rc.read_text().splitlines()
        filtered = [l for l in lines if LOGOUT_MARKER not in l and _OLD_LOGOUT_MARKER not in l]
        if len(filtered) != len(lines):
            rc.write_text("\n".join(filtered) + "\n" if filtered else "")
            removed.append(rc.name)
    if removed:
        print(f"Removed logout hook from: {', '.join(removed)}")
    else:
        print("No logout hooks found.")


# --- helpers ---

def find_config(target):
    configs = list_configs()
    match = None
    if target.isdigit():
        match = next((c for c in configs if c["id"] == int(target)), None)
    if not match:
        matches = [c for c in configs if target.lower() in c["name"].lower()]
        if len(matches) == 1:
            match = matches[0]
        elif len(matches) > 1:
            print(f"Ambiguous — matches {len(matches)} configs:")
            for m in matches:
                print(f"  [{m['id']}] {m['name']}")
            sys.exit(1)
    if not match:
        print(f"No config matching: {target}")
        sys.exit(1)
    return match


def resolve_provider(name):
    name = name.lower().replace(" ", "_").replace("-", "_")
    if name in PROVIDERS:
        return name
    for key, p in PROVIDERS.items():
        if name in key or name in p["name"].lower().replace(" ", ""):
            return key
    return None


def main():
    parser = argparse.ArgumentParser(
        prog="rotator",
        description="Claude Code API gateway configuration manager",
    )
    sub = parser.add_subparsers(dest="command")

    # set
    p_set = sub.add_parser("set", help="Set provider + model (key stored per-provider, reused automatically)")
    p_set.add_argument("provider", help="Provider name (e.g. openrouter, ollama, groq)")
    p_set.add_argument("model", nargs="?", help="Model name (uses provider default if omitted)")
    p_set.add_argument("--key", "-k", default="", help="API key (stored per-provider, only needed once)")
    p_set.add_argument("--url", "-u", default="", help="Override base URL")
    p_set.add_argument("--name", "-n", default="", help="Config name (auto-generated if omitted)")
    p_set.set_defaults(func=cmd_set)

    # activate
    p_act = sub.add_parser("activate", help="Activate a saved config by name or ID")
    p_act.add_argument("name", help="Config name (substring match) or ID")
    p_act.set_defaults(func=cmd_activate)

    # off
    p_off = sub.add_parser("off", help="Deactivate all, restore clean Anthropic defaults")
    p_off.set_defaults(func=cmd_off)

    # current
    p_cur = sub.add_parser("current", help="Print active config (one-liner, for scripts/prompts)")
    p_cur.set_defaults(func=cmd_current)

    # rollback
    p_rb = sub.add_parser("rollback", help="Restore settings.json from previous backup")
    p_rb.set_defaults(func=cmd_rollback)

    # list
    p_list = sub.add_parser("list", help="List saved configurations")
    p_list.set_defaults(func=cmd_list)

    # keys
    p_keys = sub.add_parser("keys", help="List stored provider API keys (masked)")
    p_keys.set_defaults(func=cmd_keys)

    # forget-key
    p_fk = sub.add_parser("forget-key", help="Remove a stored provider API key")
    p_fk.add_argument("provider", help="Provider name")
    p_fk.set_defaults(func=cmd_forget_key)

    # delete
    p_del = sub.add_parser("delete", help="Delete a saved config")
    p_del.add_argument("name", help="Config name or ID")
    p_del.set_defaults(func=cmd_delete)

    # providers
    p_prov = sub.add_parser("providers", help="List available providers")
    p_prov.add_argument("--models", "-m", action="store_true", help="Show models per provider")
    p_prov.set_defaults(func=cmd_providers)

    # status
    p_stat = sub.add_parser("status", help="Show current settings.json env state")
    p_stat.set_defaults(func=cmd_status)

    # test
    p_test = sub.add_parser("test", help="Test provider connectivity (uses stored key)")
    p_test_group = p_test.add_mutually_exclusive_group(required=True)
    p_test_group.add_argument("--name", help="Saved config name or ID to test")
    p_test_group.add_argument("--provider", help="Provider to test (uses stored key)")
    p_test.add_argument("--key", "-k", default="", help="Override key for this test")
    p_test.add_argument("--url", "-u", default="", help="Override base URL")
    p_test.set_defaults(func=cmd_test)

    # history
    p_hist = sub.add_parser("history", help="Show activation history (no keys shown)")
    p_hist.add_argument("--count", "-n", type=int, default=20, help="Number of entries")
    p_hist.set_defaults(func=cmd_history)

    # install
    p_inst = sub.add_parser("install", help="Install 'rotator' command + shell logout hook")
    p_inst.set_defaults(func=cmd_install)

    # uninstall-hook
    p_unhook = sub.add_parser("uninstall-hook", help="Remove shell logout hooks")
    p_unhook.set_defaults(func=cmd_uninstall_hook)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(0)
    args.func(args)


if __name__ == "__main__":
    main()
