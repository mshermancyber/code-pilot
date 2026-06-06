let providers = {};
let configs = [];
let editingId = null;

async function init() {
    providers = await api("/api/providers");
    populateProviderDropdown();
    await storeDefaultIfNeeded();
    await refreshConfigs();
    await refreshSettingsPreview();
}

async function api(url, opts = {}) {
    const resp = await fetch(url, {
        headers: { "Content-Type": "application/json" },
        ...opts,
        body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const data = await resp.json();
    if (!resp.ok) {
        throw new Error(data.error || "Request failed");
    }
    return data;
}

function populateProviderDropdown() {
    const sel = document.getElementById("provider-select");
    sel.innerHTML = '<option value="">— Select Provider —</option>';
    for (const [key, p] of Object.entries(providers)) {
        const opt = document.createElement("option");
        opt.value = key;
        opt.textContent = p.name;
        sel.appendChild(opt);
    }
}

async function storeDefaultIfNeeded() {
    try {
        await api("/api/store-default", { method: "POST", body: {} });
    } catch (e) {
        console.warn("Could not store default:", e);
    }
}

async function refreshConfigs() {
    configs = await api("/api/configs");
    renderConfigList();
    updateActiveBadge();
}

function renderConfigList() {
    const list = document.getElementById("config-list");
    if (configs.length === 0) {
        list.innerHTML = '<div class="placeholder" style="padding:20px;font-size:13px;">No saved configurations</div>';
        return;
    }
    list.innerHTML = configs.map(c => {
        const isSelected = editingId === c.id;
        const classes = ["config-item"];
        if (isSelected) classes.push("selected");
        if (c.is_active) classes.push("active");
        return `
            <div class="${classes.join(" ")}" onclick="selectConfig(${c.id})">
                <div class="config-item-name">
                    <span>${esc(c.name)}</span>
                    <span>
                        ${c.is_default ? '<span class="config-item-default-tag">DEFAULT</span>' : ""}
                        ${c.is_active ? '<span class="config-item-active-dot" title="Active"></span>' : ""}
                    </span>
                </div>
                <div class="config-item-provider">${esc(providers[c.provider]?.name || c.provider)} &middot; ${esc(c.model || "no model")}</div>
            </div>
        `;
    }).join("");
}

function updateActiveBadge() {
    const badge = document.getElementById("active-badge");
    const active = configs.find(c => c.is_active);
    if (active) {
        badge.className = "badge badge-active";
        badge.textContent = `Active: ${active.name}`;
    } else {
        badge.className = "badge badge-inactive";
        badge.textContent = "No Active Config";
    }
}

function selectConfig(id) {
    const config = configs.find(c => c.id === id);
    if (!config) return;
    editingId = id;
    showForm(config);
    renderConfigList();
}

function newConfig() {
    editingId = null;
    showForm(null);
    renderConfigList();
}

function showForm(config) {
    document.getElementById("editor-placeholder").classList.add("hidden");
    document.getElementById("config-form").classList.remove("hidden");

    document.getElementById("config-id").value = config ? config.id : "";
    document.getElementById("config-name").value = config ? config.name : "";
    document.getElementById("provider-select").value = config ? config.provider : "";
    document.getElementById("base-url").value = config ? config.base_url : "";
    document.getElementById("api-key").value = "";
    document.getElementById("api-key").type = "password";
    document.getElementById("custom-model").value = "";

    if (config) {
        document.getElementById("api-key").placeholder = config.api_key_masked || "Enter API key...";
        document.getElementById("activate-btn").style.display = "";
        document.getElementById("delete-btn").style.display = config.is_default ? "none" : "";
        document.getElementById("save-btn").textContent = "Update Configuration";
    } else {
        document.getElementById("api-key").placeholder = "Enter API key...";
        document.getElementById("activate-btn").style.display = "none";
        document.getElementById("delete-btn").style.display = "none";
        document.getElementById("save-btn").textContent = "Save Configuration";
    }

    onProviderChange(config ? config.model : null);
    renderExtraEnv(config ? config.extra_env : {});
}

function onProviderChange(selectedModel) {
    const key = document.getElementById("provider-select").value;
    const p = providers[key];
    const modelSel = document.getElementById("model-select");
    const notes = document.getElementById("provider-notes");
    const hint = document.getElementById("key-hint");

    modelSel.innerHTML = '<option value="">— Select Model —</option>';

    if (!p) {
        notes.classList.add("hidden");
        hint.textContent = "";
        return;
    }

    document.getElementById("base-url").value = p.base_url;

    const modelList = Array.isArray(p.all_models) ? p.all_models
        : (typeof p.models === "object" && !Array.isArray(p.models)) ? Object.values(p.models)
        : [];
    [...new Set(modelList)].forEach(m => {
        const opt = document.createElement("option");
        opt.value = m;
        opt.textContent = m;
        if (m === (selectedModel || p.default_model)) opt.selected = true;
        modelSel.appendChild(opt);
    });

    hint.textContent = p.api_key_required
        ? `Required. ${p.api_key_prefix ? "Starts with " + p.api_key_prefix : ""}`
        : "Not required for this provider.";

    notes.textContent = p.notes || "";
    notes.classList.toggle("hidden", !p.notes);
}

function renderExtraEnv(env) {
    const container = document.getElementById("extra-env-list");
    container.innerHTML = "";
    if (env && typeof env === "object") {
        for (const [k, v] of Object.entries(env)) {
            addEnvRow(k, v);
        }
    }
}

function addEnvRow(key, value) {
    const container = document.getElementById("extra-env-list");
    const row = document.createElement("div");
    row.className = "env-pair";
    row.innerHTML = `
        <input type="text" placeholder="VAR_NAME" value="${esc(key || "")}" class="env-key">
        <input type="text" placeholder="value" value="${esc(value || "")}" class="env-val">
        <button type="button" class="btn-remove" onclick="this.parentElement.remove()">&times;</button>
    `;
    container.appendChild(row);
}

function getExtraEnv() {
    const pairs = document.querySelectorAll(".env-pair");
    const env = {};
    pairs.forEach(row => {
        const k = row.querySelector(".env-key").value.trim();
        const v = row.querySelector(".env-val").value.trim();
        if (k) env[k] = v;
    });
    return env;
}

async function saveConfig(event) {
    event.preventDefault();
    const data = {
        name: document.getElementById("config-name").value.trim(),
        provider: document.getElementById("provider-select").value,
        base_url: document.getElementById("base-url").value.trim(),
        api_key: document.getElementById("api-key").value,
        model: document.getElementById("custom-model").value.trim() || document.getElementById("model-select").value,
        extra_env: getExtraEnv(),
    };

    try {
        if (editingId) {
            await api(`/api/configs/${editingId}`, { method: "PUT", body: data });
            toast("Configuration updated", "success");
        } else {
            const result = await api("/api/configs", { method: "POST", body: data });
            editingId = result.id;
            toast("Configuration saved", "success");
        }
        await refreshConfigs();
        if (editingId) selectConfig(editingId);
        await refreshSettingsPreview();
    } catch (e) {
        toast(e.message, "error");
    }
}

async function activateConfig() {
    if (!editingId) return;
    try {
        const result = await api(`/api/configs/${editingId}/activate`, { method: "POST" });
        toast(result.message, "success");
        await refreshConfigs();
        selectConfig(editingId);
        await refreshSettingsPreview();
    } catch (e) {
        toast(e.message, "error");
    }
}

async function deactivateAll() {
    try {
        await api("/api/configs/deactivate", { method: "POST" });
        toast("All configurations deactivated", "info");
        await refreshConfigs();
        await refreshSettingsPreview();
    } catch (e) {
        toast(e.message, "error");
    }
}

async function deleteConfig() {
    if (!editingId) return;
    const config = configs.find(c => c.id === editingId);
    if (!confirm(`Delete configuration "${config?.name}"?`)) return;
    try {
        await api(`/api/configs/${editingId}`, { method: "DELETE" });
        toast("Configuration deleted", "success");
        editingId = null;
        cancelEdit();
        await refreshConfigs();
        await refreshSettingsPreview();
    } catch (e) {
        toast(e.message, "error");
    }
}

function cancelEdit() {
    editingId = null;
    document.getElementById("config-form").classList.add("hidden");
    document.getElementById("editor-placeholder").classList.remove("hidden");
    renderConfigList();
}

function toggleKeyVisibility() {
    const input = document.getElementById("api-key");
    const icon = document.getElementById("eye-icon");
    if (input.type === "password") {
        input.type = "text";
        icon.innerHTML = "&#128064;";
    } else {
        input.type = "password";
        icon.innerHTML = "&#128065;";
    }
}

async function refreshSettingsPreview() {
    try {
        const settings = await api("/api/current-settings");
        document.getElementById("settings-preview").textContent = JSON.stringify(settings, null, 2);
    } catch (e) {
        document.getElementById("settings-preview").textContent = "Error loading settings";
    }
}

function toast(message, type = "info") {
    const el = document.getElementById("toast");
    el.textContent = message;
    el.className = `toast ${type}`;
    setTimeout(() => el.classList.add("hidden"), 3000);
}

function esc(str) {
    if (!str) return "";
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML.replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

document.addEventListener("DOMContentLoaded", init);
