// ============================================================================
// Enhancer: Pengaturan API Pribadi Lokal (BYOK - OpenAI-Compatible)
// ============================================================================

let _cachedLocalApiState = null;

function _escApiHtml(s) {
    return String(s ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function updateApiStatusPill(state) {
    _cachedLocalApiState = state;
    const pill = document.getElementById('api-status-pill');
    if (pill) {
        if (state && state.is_configured) {
            pill.classList.add('is-ok');
            pill.textContent = state.llm_model ? `Aktif: ${state.llm_model}` : 'API Aktif';
            const wMod = state.llm_model || '-';
            const hMod = state.humanize_model || `${wMod} (ikut Write)`;
            const jMod = state.judge_model || `${wMod} (ikut Write)`;
            const sMod = state.search_model || `${wMod} (ikut Write)`;
            pill.title = `Write: ${wMod} | Humanize: ${hMod} | Judge: ${jMod} | Search: ${sMod}`;
        } else {
            pill.classList.remove('is-ok');
            pill.textContent = 'Atur API';
            pill.title = 'Klik untuk mengatur Base URL, API Key, dan Model';
        }
    }
    refreshLocalApiWarningBanner();
}

function refreshLocalApiWarningBanner() {
    const banner = document.getElementById('local-api-warning-banner');
    if (!banner) return;
    if (_cachedLocalApiState && !_cachedLocalApiState.is_configured) {
        banner.style.display = 'flex';
    } else {
        banner.style.display = 'none';
    }
}

function ensureLocalApiModal() {
    if (document.getElementById('local-api-settings-modal')) return;
    const modal = document.createElement('div');
    modal.id = 'local-api-settings-modal';
    modal.style.cssText = [
        'display:none;',
        'position:fixed;',
        'inset:0;',
        'z-index:9999;',
        'background:rgba(15,23,42,0.62);',
        'backdrop-filter:blur(4px);',
        'align-items:center;',
        'justify-content:center;',
        'padding:16px;',
        'overflow-y:auto;',
    ].join('');

    modal.innerHTML = `
        <div class="card" style="width:100%; max-width:640px; max-height:92vh; overflow-y:auto; padding:22px; border-radius:14px; background:var(--ui-surface, #fff); color:var(--ui-text, #0f172a); box-shadow:0 20px 50px rgba(0,0,0,0.28);">
            <div style="display:flex; align-items:center; justify-content:space-between; gap:12px; margin-bottom:12px;">
                <div>
                    <h3 style="margin:0; font-size:1.15rem;">Pengaturan API Pribadi (100% Lokal)</h3>
                    <p style="margin:3px 0 0; font-size:12.5px; color:#64748b;">Otomatis tersimpan ke file <code>.env</code> lokal (diabaikan Git) dan langsung aktif tanpa restart.</p>
                </div>
                <button type="button" id="btn-close-api-modal" style="background:transparent; border:1px solid #cbd5e1; color:inherit; padding:6px 11px; border-radius:8px; cursor:pointer;">&#10005;</button>
            </div>

            <form id="local-api-settings-form" style="display:flex; flex-direction:column; gap:11px;">
                <div>
                    <label style="font-size:12px; font-weight:700; display:block; margin-bottom:6px;">Preset Provider AI (1-Klik)</label>
                    <input type="hidden" id="api-provider-preset" value="openai">
                    <div id="api-provider-pills" style="display:flex; flex-wrap:wrap; gap:6px;"></div>
                </div>

                <div>
                    <label style="font-size:12px; font-weight:700; display:block; margin-bottom:4px;">Base URL (OpenAI-Compatible)</label>
                    <input type="text" id="api-base-url" placeholder="https://api.openai.com/v1" required style="width:100%; margin:0; box-sizing:border-box;">
                </div>

                <div>
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                        <label style="font-size:12px; font-weight:700;">API Key</label>
                        <span id="api-key-masked-hint" style="font-size:11.5px; color:#64748b;"></span>
                    </div>
                    <div style="display:flex; gap:8px;">
                        <input type="password" id="api-llm-key" placeholder="Masukkan API Key baru (kosongkan jika tidak ingin mengubah)" autocomplete="off" style="flex:1; margin:0; box-sizing:border-box;">
                        <button type="button" id="btn-toggle-api-key-vis" style="width:auto; margin:0; padding:0 12px; background:#f1f5f9; color:#334155; border:1px solid #cbd5e1; border-radius:8px; cursor:pointer;">Lihat</button>
                    </div>
                </div>

                <div style="border:1px solid #c7d2fe; background:rgba(79,70,229,0.04); border-radius:10px; padding:12px;">
                    <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-bottom:10px;">
                        <strong style="font-size:12.5px; color:#4f46e5;">Pengaturan Model per Peran (Write, Humanize, Judge &amp; Search)</strong>
                        <button type="button" id="btn-sync-models-to-write" style="width:auto; margin:0; padding:4px 10px; font-size:11.5px; font-weight:600; background:#eef2ff; color:#4338ca; border:1px solid #c7d2fe; border-radius:6px; cursor:pointer;">Samakan Semua ke Model Write</button>
                    </div>
                    <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(230px, 1fr)); gap:10px;">
                        <div>
                            <label style="font-size:12px; font-weight:700; display:block; margin-bottom:2px;">1. Model Penulis (Write) <span style="color:#dc2626;">*</span></label>
                            <div style="font-size:11px; color:#64748b; margin-bottom:4px;">Menulis outline, metode, pembahasan &amp; simpulan.</div>
                            <input type="text" id="api-llm-model" placeholder="mis. gpt-4o-mini / deepseek-chat" required style="width:100%; margin:0; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700; display:block; margin-bottom:2px;">2. Model Humanizer <span style="font-weight:500; color:#64748b;">(Opsional)</span></label>
                            <div style="font-size:11px; color:#64748b; margin-bottom:4px;">Memperhalus gaya bahasa agar alami &amp; lolos deteksi AI.</div>
                            <input type="text" id="api-humanize-model" placeholder="Kosong = ikut Model Write" style="width:100%; margin:0; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700; display:block; margin-bottom:2px;">3. Model Judge / Audit <span style="font-weight:500; color:#64748b;">(Opsional)</span></label>
                            <div style="font-size:11px; color:#64748b; margin-bottom:4px;">Mengaudit kualitas akademik, sitasi &amp; konsistensi bab.</div>
                            <input type="text" id="api-judge-model" placeholder="Kosong = ikut Model Write" style="width:100%; margin:0; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:12px; font-weight:700; display:block; margin-bottom:2px;">4. Model Search / Sumber <span style="font-weight:500; color:#64748b;">(Opsional)</span></label>
                            <div style="font-size:11px; color:#64748b; margin-bottom:4px;">Merumuskan kueri pencarian &amp; ekstrak metadata sumber.</div>
                            <input type="text" id="api-search-model" placeholder="Kosong = ikut Model Write" style="width:100%; margin:0; box-sizing:border-box;">
                        </div>
                    </div>
                </div>

                <details style="border:1px solid #e2e8f0; border-radius:10px; padding:10px 12px;">
                    <summary style="cursor:pointer; font-size:12.5px; font-weight:700; color:#4f46e5;">Pengaturan Lanjutan (Template .docx, Fallback &amp; API Sumber)</summary>
                    <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(230px, 1fr)); gap:10px; margin-top:10px;">
                        <div>
                            <label style="font-size:11.5px; font-weight:600; display:block; margin-bottom:3px;">Model Pembaca Template .docx</label>
                            <input type="text" id="api-format-model" placeholder="Kosong = ikut Model Write" style="width:100%; margin:0; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11.5px; font-weight:600; display:block; margin-bottom:3px;">Model Cadangan (pisahkan koma)</label>
                            <input type="text" id="api-fallback-models" placeholder="model-cadangan-1, model-cadangan-2" style="width:100%; margin:0; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11.5px; font-weight:600; display:block; margin-bottom:3px;">OpenAlex API Key (Opsional)</label>
                            <input type="password" id="api-openalex-key" placeholder="Opsional untuk kuota riset lebih tinggi" autocomplete="off" style="width:100%; margin:0; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11.5px; font-weight:600; display:block; margin-bottom:3px;">CORE API Key (Opsional)</label>
                            <input type="password" id="api-core-key" placeholder="Opsional untuk sumber CORE" autocomplete="off" style="width:100%; margin:0; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11.5px; font-weight:600; display:block; margin-bottom:3px;">Email Kontak Polite Pool (Crossref/OpenAlex)</label>
                            <input type="text" id="api-contact-email" placeholder="nama@email.com" style="width:100%; margin:0; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11.5px; font-weight:600; display:block; margin-bottom:3px;">Timeout Request (detik)</label>
                            <input type="number" id="api-timeout-sec" min="30" max="1800" value="240" style="width:100%; margin:0; box-sizing:border-box;">
                        </div>
                    </div>
                </details>

                <div id="api-settings-feedback" style="font-size:12.5px; font-weight:600; min-height:18px;"></div>

                <div style="display:flex; gap:10px; flex-wrap:wrap; justify-content:flex-end; margin-top:4px;">
                    <button type="button" id="btn-test-local-api" style="width:auto; margin:0; background:#0284c7; color:#fff; border:none; padding:9px 15px; border-radius:8px; font-weight:700; cursor:pointer;">Validasi &amp; Tes Koneksi API</button>
                    <button type="submit" id="btn-save-local-api" style="width:auto; margin:0; background:#059669; color:#fff; border:none; padding:9px 18px; border-radius:8px; font-weight:700; cursor:pointer;">Simpan Pengaturan</button>
                </div>
            </form>
        </div>
    `;
    document.body.appendChild(modal);

    document.getElementById('btn-close-api-modal')?.addEventListener('click', () => {
        modal.style.display = 'none';
    });
    modal.addEventListener('click', (e) => {
        if (e.target === modal) modal.style.display = 'none';
    });

    document.getElementById('btn-toggle-api-key-vis')?.addEventListener('click', () => {
        const inp = document.getElementById('api-llm-key');
        const btn = document.getElementById('btn-toggle-api-key-vis');
        if (!inp || !btn) return;
        const show = inp.type === 'password';
        inp.type = show ? 'text' : 'password';
        btn.textContent = show ? 'Sembunyikan' : 'Lihat';
    });

    document.getElementById('btn-sync-models-to-write')?.addEventListener('click', () => {
        const hum = document.getElementById('api-humanize-model');
        const jdg = document.getElementById('api-judge-model');
        const src = document.getElementById('api-search-model');
        const fmt = document.getElementById('api-format-model');
        if (hum) hum.value = '';
        if (jdg) jdg.value = '';
        if (src) src.value = '';
        if (fmt) fmt.value = '';
        const fb = document.getElementById('api-settings-feedback');
        if (fb) {
            fb.style.color = '#4f46e5';
            fb.textContent = 'Model Humanizer, Judge, Search, dan Template disamakan ke Model Write. Klik Simpan Pengaturan untuk menerapkan.';
        }
    });

    document.getElementById('btn-test-local-api')?.addEventListener('click', async () => {
        const fb = document.getElementById('api-settings-feedback');
        const btn = document.getElementById('btn-test-local-api');
        if (btn) { btn.disabled = true; btn.textContent = 'Memvalidasi API...'; }
        if (fb) {
            fb.style.color = '#0284c7';
            fb.innerHTML = 'Menguji koneksi ke endpoint &amp; model yang diisi...';
        }
        try {
            const res = await fetch('/api/local-settings/test', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    provider_preset: document.getElementById('api-provider-preset')?.value || '',
                    llm_base_url: document.getElementById('api-base-url')?.value.trim() || '',
                    llm_api_key: document.getElementById('api-llm-key')?.value.trim() || '',
                    llm_model: document.getElementById('api-llm-model')?.value.trim() || '',
                    humanize_model: document.getElementById('api-humanize-model')?.value.trim() || '',
                    judge_model: document.getElementById('api-judge-model')?.value.trim() || '',
                    search_model: document.getElementById('api-search-model')?.value.trim() || '',
                })
            });
            const data = await res.json();
            if (fb) {
                const results = Array.isArray(data.results) ? data.results : [];
                if (results.length > 0) {
                    const rows = results.map(r => {
                        if (r.ok) {
                            return `<div style="color:#065f46;">&#10003; <strong>${_escApiHtml(r.role)}</strong> (<code>${_escApiHtml(r.model)}</code>) &mdash; ${r.latency_ms} ms &bull; Balas: "${_escApiHtml(r.reply_preview)}"</div>`;
                        }
                        return `<div style="color:#b91c1c;">&#10007; <strong>${_escApiHtml(r.role)}</strong> (<code>${_escApiHtml(r.model)}</code>) &mdash; ${_escApiHtml(r.error)}</div>`;
                    }).join('');
                    const bg = data.ok ? '#ecfdf5' : '#fef2f2';
                    const bd = data.ok ? '#a7f3d0' : '#fecaca';
                    fb.innerHTML = `<div style="padding:9px 11px; border-radius:8px; border:1px solid ${bd}; background:${bg}; display:flex; flex-direction:column; gap:4px; font-weight:500;">${rows}</div>`;
                } else if (data.ok) {
                    fb.style.color = '#059669';
                    fb.textContent = `Koneksi Berhasil (${data.latency_ms} ms) — Model "${data.model}" membalas: "${data.reply_preview}"`;
                } else {
                    fb.style.color = '#dc2626';
                    fb.textContent = `Validasi Gagal: ${data.error || 'Tidak diketahui'}`;
                }
            }
        } catch (err) {
            if (fb) {
                fb.style.color = '#dc2626';
                fb.textContent = `Gagal menghubungi server lokal: ${err.message}`;
            }
        } finally {
            if (btn) { btn.disabled = false; btn.textContent = 'Validasi & Tes Koneksi API'; }
        }
    });

    document.getElementById('local-api-settings-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fb = document.getElementById('api-settings-feedback');
        const btn = document.getElementById('btn-save-local-api');
        if (btn) { btn.disabled = true; btn.textContent = 'Menyimpan...'; }
        try {
            const payload = {
                provider_preset: document.getElementById('api-provider-preset')?.value || 'custom',
                llm_base_url: document.getElementById('api-base-url')?.value.trim() || '',
                llm_model: document.getElementById('api-llm-model')?.value.trim() || '',
                judge_model: document.getElementById('api-judge-model')?.value.trim() || '',
                humanize_model: document.getElementById('api-humanize-model')?.value.trim() || '',
                search_model: document.getElementById('api-search-model')?.value.trim() || '',
                format_model: document.getElementById('api-format-model')?.value.trim() || '',
                fallback_models: document.getElementById('api-fallback-models')?.value.trim() || '',
                contact_email: document.getElementById('api-contact-email')?.value.trim() || 'jurnal-lokal@localhost',
                llm_timeout_seconds: Number(document.getElementById('api-timeout-sec')?.value || 240),
            };
            const rawKey = document.getElementById('api-llm-key')?.value.trim() || '';
            if (rawKey) payload.llm_api_key = rawKey;
            const rawOa = document.getElementById('api-openalex-key')?.value.trim() || '';
            if (rawOa) payload.openalex_api_key = rawOa;
            const rawCore = document.getElementById('api-core-key')?.value.trim() || '';
            if (rawCore) payload.core_api_key = rawCore;

            const res = await fetch('/api/local-settings', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const saved = await res.json();
            updateApiStatusPill(saved);
            populateLocalApiModal(saved);
            if (fb) {
                fb.style.color = '#059669';
                fb.textContent = 'Pengaturan API tersimpan ke file .env lokal dan langsung aktif.';
            }
        } catch (err) {
            if (fb) {
                fb.style.color = '#dc2626';
                fb.textContent = `Gagal menyimpan: ${err.message}`;
            }
        } finally {
            if (btn) { btn.disabled = false; btn.textContent = 'Simpan Pengaturan'; }
        }
    });
}

function renderProviderPills(presets, activeKey) {
    const wrap = document.getElementById('api-provider-pills');
    const hiddenInp = document.getElementById('api-provider-preset');
    if (!wrap || !presets) return;
    const current = activeKey || (hiddenInp ? hiddenInp.value : '') || 'openai';
    if (hiddenInp) hiddenInp.value = current;

    wrap.innerHTML = Object.entries(presets).map(([k, v]) => {
        const isActive = k === current;
        const bg = isActive ? '#4f46e5' : '#f1f5f9';
        const fg = isActive ? '#ffffff' : '#334155';
        const bd = isActive ? '#4f46e5' : '#cbd5e1';
        return `<button type="button" class="api-preset-pill" data-preset-key="${_escApiHtml(k)}" style="width:auto; min-height:32px !important; margin:0; padding:5px 11px !important; font-size:12px !important; font-weight:600; border-radius:999px !important; border:1px solid ${bd}; background:${bg}; color:${fg}; cursor:pointer;">${_escApiHtml(v.label || k)}</button>`;
    }).join('');

    wrap.querySelectorAll('.api-preset-pill').forEach(btn => {
        btn.addEventListener('click', () => {
            const key = btn.getAttribute('data-preset-key') || 'custom';
            const p = presets[key] || {};
            if (hiddenInp) hiddenInp.value = key;
            const baseInp = document.getElementById('api-base-url');
            const modInp = document.getElementById('api-llm-model');
            const keyInp = document.getElementById('api-llm-key');
            if (key === 'custom') {
                if (baseInp) { baseInp.value = ''; baseInp.focus(); }
                if (modInp) modInp.value = '';
            } else {
                if (baseInp) baseInp.value = p.base_url || '';
                if (modInp && p.example_model) modInp.value = p.example_model;
            }
            if (keyInp) {
                if (key === 'ninerouter_local') {
                    keyInp.placeholder = 'Wajib: tempel API Key dari dashboard 9Router Anda';
                } else if (p.needs_key === '0') {
                    keyInp.placeholder = 'Opsional untuk server lokal (boleh dikosongkan)';
                } else {
                    keyInp.placeholder = 'Masukkan API Key baru (kosongkan jika tidak ingin mengubah)';
                }
            }
            renderProviderPills(presets, key);
        });
    });
}

function populateLocalApiModal(state) {
    if (!state) return;
    if (state.presets) {
        renderProviderPills(state.presets, state.provider_preset || 'openai');
    }
    const setVal = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.value = val ?? '';
    };
    setVal('api-base-url', state.llm_base_url || '');
    setVal('api-llm-model', state.llm_model || '');
    setVal('api-judge-model', state.judge_model || '');
    setVal('api-humanize-model', state.humanize_model || '');
    setVal('api-search-model', state.search_model || '');
    setVal('api-format-model', state.format_model || '');
    setVal('api-fallback-models', state.fallback_models || '');
    setVal('api-contact-email', state.contact_email || 'jurnal-lokal@localhost');
    setVal('api-timeout-sec', state.llm_timeout_seconds || 240);
    setVal('api-llm-key', '');
    setVal('api-openalex-key', '');
    setVal('api-core-key', '');

    const hint = document.getElementById('api-key-masked-hint');
    if (hint) {
        hint.textContent = state.has_llm_api_key
            ? `Tersimpan: ${state.llm_api_key_masked}`
            : 'Belum ada API Key tersimpan';
    }
}

async function openLocalApiSettingsModal() {
    ensureLocalApiModal();
    const modal = document.getElementById('local-api-settings-modal');
    const fb = document.getElementById('api-settings-feedback');
    if (fb) fb.textContent = '';
    try {
        const res = await fetch('/api/local-settings');
        if (res.ok) {
            const state = await res.json();
            updateApiStatusPill(state);
            populateLocalApiModal(state);
        }
    } catch (_) {}
    if (modal) modal.style.display = 'flex';
}

async function initLocalApiSettings() {
    ensureLocalApiModal();
    document.getElementById('btn-open-api-settings')?.addEventListener('click', openLocalApiSettingsModal);
    try {
        const res = await fetch('/api/local-settings');
        if (res.ok) {
            const state = await res.json();
            updateApiStatusPill(state);
        }
    } catch (_) {}
}

window.initLocalApiSettings = initLocalApiSettings;
window.openLocalApiSettingsModal = openLocalApiSettingsModal;
window.refreshLocalApiWarningBanner = refreshLocalApiWarningBanner;
