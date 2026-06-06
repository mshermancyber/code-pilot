import json
from pathlib import Path

SETTINGS_PATH = Path.home() / ".claude" / "settings.json"

MANAGED_ENV_VARS = {
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_MODEL",
    "ANTHROPIC_SMALL_FAST_MODEL",
    "ANTHROPIC_DEFAULT_OPUS_MODEL",
    "ANTHROPIC_DEFAULT_SONNET_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL",
    "CLAUDE_CODE_SUBAGENT_MODEL",
    "CLAUDE_CODE_EFFORT_LEVEL",
    "CLAUDE_MODEL",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "DISABLE_TELEMETRY",
    "DISABLE_AUTOUPDATER",
}


def read_settings():
    if not SETTINGS_PATH.exists():
        return {}
    try:
        return json.loads(SETTINGS_PATH.read_text())
    except (json.JSONDecodeError, ValueError):
        return {}


def write_settings(settings: dict):
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = SETTINGS_PATH.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(settings, indent=2) + "\n")
    try:
        tmp_path.replace(SETTINGS_PATH)
    except OSError:
        # Bind-mount workaround: atomic rename fails across filesystem boundaries
        content = tmp_path.read_bytes()
        SETTINGS_PATH.write_bytes(content)
        try:
            tmp_path.unlink()
        except OSError:
            pass


def apply_config(config: dict):
    """Write a provider config into settings.json using correct Claude Code env vars."""
    settings = read_settings()
    env = settings.get("env", {})

    for var in MANAGED_ENV_VARS:
        env.pop(var, None)

    from providers import PROVIDERS
    provider_info = PROVIDERS.get(config["provider"], {})
    model_tiers = provider_info.get("models", {})

    if config.get("base_url"):
        env["ANTHROPIC_BASE_URL"] = config["base_url"]

    if config.get("api_key"):
        env["ANTHROPIC_AUTH_TOKEN"] = config["api_key"]

    # Primary model
    primary = config.get("model") or provider_info.get("default_model", "")
    if primary:
        env["ANTHROPIC_MODEL"] = primary

    # Model tier mappings
    if isinstance(model_tiers, dict):
        if model_tiers.get("opus"):
            env["ANTHROPIC_DEFAULT_OPUS_MODEL"] = model_tiers["opus"]
        if model_tiers.get("sonnet"):
            env["ANTHROPIC_DEFAULT_SONNET_MODEL"] = model_tiers["sonnet"]
        if model_tiers.get("haiku"):
            env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] = model_tiers["haiku"]
            env["ANTHROPIC_SMALL_FAST_MODEL"] = model_tiers["haiku"]
        if model_tiers.get("subagent"):
            env["CLAUDE_CODE_SUBAGENT_MODEL"] = model_tiers["subagent"]

    env["CLAUDE_CODE_EFFORT_LEVEL"] = "max"
    env["DISABLE_TELEMETRY"] = "1"
    env["DISABLE_AUTOUPDATER"] = "1"

    extra = config.get("extra_env", {})
    if isinstance(extra, str):
        extra = json.loads(extra) if extra else {}
    for k, v in extra.items():
        if k not in MANAGED_ENV_VARS:
            env[k] = v

    settings["env"] = env
    write_settings(settings)
    return settings


def clear_managed_env():
    """Remove all managed env vars from settings.json."""
    settings = read_settings()
    env = settings.get("env", {})
    for var in MANAGED_ENV_VARS:
        env.pop(var, None)
    if not env:
        settings.pop("env", None)
    else:
        settings["env"] = env
    write_settings(settings)
    return settings


def get_current_env():
    """Return only the env block from current settings."""
    settings = read_settings()
    return settings.get("env", {})
