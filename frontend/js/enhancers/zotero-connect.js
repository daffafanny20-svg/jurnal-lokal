// ============================================================================
// Enhancer: Koneksi 1-Klik ke Zotero Web (.env lokal)
// ============================================================================

let _zoteroState = null;

function _escZot(s) {
    return String(s ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function updateZoteroStatusPill(state) {
    _zoteroState = state;
    const pill = document.getElementById('zotero-status-pill');
    if (!pill) return;
    if (state && state.connected) {
        pill.classList.add('is-ok');
        const label = state.username ? `@${state.username}` : `ID ${state.user_id}`;
        pill.textContent = label;
        pill.title = `Zotero Web terhubung (${label})`;
    } else {
        pill.classList.remove('is-ok');
        pill.textContent = 'Off';
        pill.title = 'Klik untuk menghubungkan akun Zotero Web Anda';
    }
}

function ensureZoteroModal() {
    if (document.getElementById('local-zotero-modal')) return;
    const modal = document.createElement('div');
    modal.id = 'local-zotero-modal';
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
        <div class="card" style="width:100%; max-width:580px; max-height:92vh; overflow-y:auto; padding:22px; border-radius:14px; background:var(--ui-surface, #fff); color:var(--ui-text, #0f172a); box-shadow:0 20px 50px rgba(0,0,0,0.28);">
            <div style="display:flex; align-items:center; justify-content:space-between; gap:12px; margin-bottom:12px;">
                <div>
                    <h3 style="margin:0; font-size:1.15rem;">Integrasi Zotero Web (1-Klik)</h3>
                    <p style="margin:3px 0 0; font-size:12.5px; color:#64748b;">Sinkronkan referensi ke akun Zotero Anda agar footnote &amp; daftar pustaka di Word (<code>.docx</code>) bisa di-edit langsung dengan plugin Zotero.</p>
                </div>
                <button type="button" id="btn-close-zotero-modal" style="background:transparent; border:1px solid #cbd5e1; color:inherit; padding:6px 11px; border-radius:8px; cursor:pointer;">&#10005;</button>
            </div>

            <div id="zotero-connected-card" style="display:none; padding:12px 14px; border-radius:10px; border:1px solid #a7f3d0; background:#ecfdf5; color:#065f46; margin-bottom:14px;">
                <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap;">
                    <div>
                        <strong id="zotero-connected-label" style="font-size:13.5px;">Terhubung</strong>
                        <div id="zotero-connected-meta" style="font-size:12px; margin-top:2px;"></div>
                    </div>
                    <button type="button" id="btn-zotero-disconnect" style="background:#dc2626; color:#fff; border:none; padding:7px 12px; border-radius:8px; font-weight:700; font-size:12px; cursor:pointer;">Putuskan Koneksi</button>
                </div>
            </div>

            <div id="zotero-oauth-box" style="display:none; margin-bottom:14px; padding:12px 14px; border-radius:10px; border:1px solid #c7d2fe; background:#eef2ff;">
                <div style="font-size:12.5px; font-weight:700; color:#3730a3; margin-bottom:6px;">Opsi 1: Login Otomatis dengan Akun Zotero (OAuth)</div>
                <button type="button" id="btn-zotero-oauth-start" style="width:100%; background:#4f46e5; color:#fff; border:none; padding:10px 14px; border-radius:8px; font-weight:700; cursor:pointer;">Login 1-Klik dengan Akun Zotero &rarr;</button>
            </div>

            <div style="padding:13px 14px; border-radius:10px; border:1px solid #e2e8f0; background:rgba(148,163,184,0.06); margin-bottom:12px;">
                <div style="font-size:12.5px; font-weight:700; margin-bottom:6px;">Hubungkan via Zotero Web API Key (User ID Terdeteksi Otomatis)</div>
                <p style="font-size:12px; color:#64748b; margin:0 0 10px 0;">
                    1. Klik tombol di bawah untuk membuka Zotero Web (izin baca &amp; tulis sudah dicentang otomatis), klik <strong>Save Key</strong>, lalu salin API Key-nya.
                </p>
                <a id="btn-zotero-open-web" href="https://www.zotero.org/settings/keys/new?name=JurnalKu+Lokal&library_access=1&write_access=1" target="_blank" rel="noopener" style="display:inline-flex; align-items:center; justify-content:center; width:100%; box-sizing:border-box; text-decoration:none; background:#0284c7; color:#fff; padding:9px 14px; border-radius:8px; font-weight:700; font-size:13px; margin-bottom:12px;">
                    1. Buka Zotero Web &amp; Buat Key Otomatis &#8599;
                </a>

                <form id="zotero-key-connect-form" style="display:flex; flex-direction:column; gap:8px;">
                    <div>
                        <label style="font-size:12px; font-weight:700; display:block; margin-bottom:4px;">2. Tempel Zotero API Key Anda:</label>
                        <input type="password" id="zotero-api-key-input" placeholder="Tempel API Key dari Zotero Web di sini..." autocomplete="off" required style="width:100%; margin:0; box-sizing:border-box;">
                    </div>
                    <div>
                        <label style="font-size:11.5px; font-weight:600; display:block; margin-bottom:3px;">Collection Key Target (Opsional)</label>
                        <input type="text" id="zotero-collection-key-input" placeholder="Kosongkan untuk masuk ke My Library utama" style="width:100%; margin:0; box-sizing:border-box;">
                    </div>
                    <button type="submit" id="btn-zotero-connect-key" style="width:100%; margin-top:4px; background:#059669; color:#fff; border:none; padding:10px 14px; border-radius:8px; font-weight:700; cursor:pointer;">
                        Hubungkan &amp; Simpan ke .env
                    </button>
                </form>
            </div>

            <div id="zotero-connect-feedback" style="font-size:12.5px; font-weight:600; min-height:18px; margin-bottom:8px;"></div>

            <div style="font-size:11.5px; color:#475569; padding:10px 12px; border-radius:8px; background:#f8fafc; border:1px dashed #cbd5e1; line-height:1.45;">
                <strong>Cara Kerja di Microsoft Word:</strong><br>
                &bull; Setiap referensi otomatis disinkronkan ke Zotero Web Anda dan file <code>.docx</code> disuntikkan field Zotero asli (<code>ADDIN ZOTERO_ITEM</code> &amp; <code>ADDIN ZOTERO_BIBL</code>).<br>
                &bull; Anda <strong>tidak wajib</strong> membuka Zotero Desktop saat mengekspor dari web ini, tetapi untuk mengedit sitasi dengan tombol <em>Add/Edit Citation</em> di Microsoft Word, pastikan <strong>Zotero Desktop</strong> terpasang &amp; login ke akun Zotero yang sama.
            </div>
        </div>
    `;
    document.body.appendChild(modal);

    document.getElementById('btn-close-zotero-modal')?.addEventListener('click', () => {
        modal.style.display = 'none';
    });
    modal.addEventListener('click', (e) => {
        if (e.target === modal) modal.style.display = 'none';
    });

    document.getElementById('btn-zotero-disconnect')?.addEventListener('click', async () => {
        const fb = document.getElementById('zotero-connect-feedback');
        try {
            const res = await fetch('/api/zotero/disconnect', { method: 'POST' });
            if (res.ok) {
                await refreshZoteroStatus();
                if (fb) { fb.style.color = '#059669'; fb.textContent = 'Koneksi Zotero diputuskan.'; }
            }
        } catch (err) {
            if (fb) { fb.style.color = '#dc2626'; fb.textContent = `Gagal memutus koneksi: ${err.message}`; }
        }
    });

    document.getElementById('btn-zotero-oauth-start')?.addEventListener('click', async () => {
        const fb = document.getElementById('zotero-connect-feedback');
        try {
            const res = await fetch('/api/zotero/oauth/start', { method: 'POST' });
            const data = await res.json();
            if (!res.ok) {
                if (fb) { fb.style.color = '#dc2626'; fb.textContent = data.detail || 'OAuth gagal dimulai.'; }
                return;
            }
            window.open(data.authorize_url, 'zoteroOAuth', 'width=640,height=680');
        } catch (err) {
            if (fb) { fb.style.color = '#dc2626'; fb.textContent = `Gagal memulai OAuth: ${err.message}`; }
        }
    });

    document.getElementById('zotero-key-connect-form')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fb = document.getElementById('zotero-connect-feedback');
        const btn = document.getElementById('btn-zotero-connect-key');
        const apiKey = document.getElementById('zotero-api-key-input')?.value.trim() || '';
        const colKey = document.getElementById('zotero-collection-key-input')?.value.trim() || '';
        if (btn) { btn.disabled = true; btn.textContent = 'Memverifikasi ke Zotero Web...'; }
        if (fb) { fb.style.color = '#0284c7'; fb.textContent = 'Mendeteksi akun Zotero Anda...'; }
        try {
            const res = await fetch('/api/zotero/connect-key', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ api_key: apiKey, collection_key: colKey }),
            });
            const data = await res.json();
            if (!res.ok) {
                if (fb) { fb.style.color = '#dc2626'; fb.textContent = data.detail || 'Gagal menghubungkan Zotero.'; }
                return;
            }
            document.getElementById('zotero-api-key-input').value = '';
            await refreshZoteroStatus();
            if (fb) {
                fb.style.color = '#059669';
                fb.textContent = `Berhasil terhubung ke akun Zotero @${data.username || data.user_id} dan disimpan ke .env!`;
            }
        } catch (err) {
            if (fb) { fb.style.color = '#dc2626'; fb.textContent = `Gagal menghubungi server: ${err.message}`; }
        } finally {
            if (btn) { btn.disabled = false; btn.textContent = 'Hubungkan & Simpan ke .env'; }
        }
    });

    window.addEventListener('message', (ev) => {
        if (ev?.data?.type === 'zotero-connected') {
            refreshZoteroStatus();
            const fb = document.getElementById('zotero-connect-feedback');
            if (fb) {
                fb.style.color = '#059669';
                fb.textContent = `Zotero OAuth berhasil terhubung (@${ev.data.username || 'Zotero'})!`;
            }
        }
    });
}

function renderZoteroModalState(state) {
    const card = document.getElementById('zotero-connected-card');
    const lbl = document.getElementById('zotero-connected-label');
    const meta = document.getElementById('zotero-connected-meta');
    const oauthBox = document.getElementById('zotero-oauth-box');
    const colInp = document.getElementById('zotero-collection-key-input');
    const openBtn = document.getElementById('btn-zotero-open-web');

    if (openBtn && state?.quick_key_url) {
        openBtn.href = state.quick_key_url;
    }
    if (oauthBox) {
        oauthBox.style.display = state?.oauth_enabled ? 'block' : 'none';
    }
    if (colInp && state?.collection_key !== undefined) {
        colInp.value = state.collection_key || '';
    }
    if (card) {
        if (state && state.connected) {
            card.style.display = 'block';
            if (lbl) lbl.textContent = `Terhubung ke Zotero Web (${state.username ? '@' + state.username : 'User ' + state.user_id})`;
            if (meta) meta.textContent = `User ID: ${state.user_id} • API Key: ${state.api_key_masked || 'tersimpan'}`;
        } else {
            card.style.display = 'none';
        }
    }
}

async function refreshZoteroStatus() {
    try {
        const res = await fetch('/api/zotero/status');
        if (res.ok) {
            const state = await res.json();
            updateZoteroStatusPill(state);
            renderZoteroModalState(state);
            return state;
        }
    } catch (_) {}
    return null;
}

async function openZoteroConnectModal() {
    ensureZoteroModal();
    const fb = document.getElementById('zotero-connect-feedback');
    if (fb) fb.textContent = '';
    await refreshZoteroStatus();
    const modal = document.getElementById('local-zotero-modal');
    if (modal) modal.style.display = 'flex';
}

async function initZoteroConnect() {
    ensureZoteroModal();
    document.getElementById('btn-open-zotero-settings')?.addEventListener('click', openZoteroConnectModal);
    await refreshZoteroStatus();
}

window.initZoteroConnect = initZoteroConnect;
window.openZoteroConnectModal = openZoteroConnectModal;
