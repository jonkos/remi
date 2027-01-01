/* Remi OS — roditeljski panel (vanilla JS).
   Na računaru (/panel): loopback API /api/parental/* bez tokena.
   Na telefonu (/companion?token=...): LAN companion API /api/companion/* sa tokenom. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  // Jezik stranice dolazi iz <html lang="...">; saljemo ga API-ju da bi poruke bile na istom jeziku.
  const LANG = (document.documentElement.lang || "").toLowerCase().startsWith("sr") ? "sr" : "en";
  const LOCALE = LANG === "sr" ? "sr-RS" : "en-US";
  const state = { data: null, timer: null, tokenVisible: false, profiles: null };
  const FORM_IDS = ["dailyLimit", "bedtimeStart", "bedtimeEnd"];
  const params = new URLSearchParams(window.location.search);
  let TOKEN = (params.get("token") || "").trim();
  if (TOKEN) {
    try { localStorage.setItem("remi_token", TOKEN); } catch (_) {}
    try {
      params.delete("token");
      const q = params.toString();
      history.replaceState(null, "", location.pathname + (q ? "?" + q : "") + location.hash);
    } catch (_) {}
  } else {
    try { TOKEN = (localStorage.getItem("remi_token") || "").trim(); } catch (_) { TOKEN = ""; }
  }
  const API = TOKEN ? "/api/companion" : "/api/parental";

  function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else if (k === "hidden" || k === "disabled") node[k] = Boolean(v);
      else node.setAttribute(k, v === true ? "" : String(v));
    }
    for (const c of [].concat(children)) {
      if (c === null || c === undefined) continue;
      node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    }
    return node;
  }

  function setMsg(text, kind = "") {
    const m = $("msg");
    m.className = "msg" + (kind ? " " + kind : "");
    m.textContent = text || "";
  }

  async function api(path, { method = "GET", body = null, timeoutMs = 20000 } = {}) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const headers = { "X-Remi-Lang": LANG };
      if (body !== null) headers["Content-Type"] = "application/json";
      if (TOKEN) headers["Authorization"] = "Bearer " + TOKEN;
      const res = await fetch(path, {
        method,
        headers: Object.keys(headers).length ? headers : undefined,
        body: body !== null ? JSON.stringify(body) : undefined,
        signal: ctrl.signal,
      });
      const text = await res.text();
      let data = {};
      try { data = text ? JSON.parse(text) : {}; } catch (_) { data = { detail: text.slice(0, 300) }; }
      if (!res.ok) {
        const e = new Error((data && data.detail) || ("HTTP " + res.status));
        e.status = res.status;
        throw e;
      }
      return data;
    } catch (err) {
      if (err && err.name === "AbortError") throw new Error("Zahtev je trajao previše (timeout).");
      throw err;
    } finally {
      clearTimeout(timer);
    }
  }

  function fmtMinutes(seconds) { return (Number(seconds || 0) / 60).toFixed(1); }

  function fmtTime(ts) {
    try {
      const d = new Date(ts);
      return isNaN(d.getTime()) ? String(ts) : d.toLocaleString(LOCALE);
    } catch (_) { return String(ts); }
  }

  function maskToken(token) { return "•".repeat(Math.min(24, (token || "").length || 0)); }

  // ------------------------------------------------------------ Pro licenca (samo loopback)
  function renderLicense(st) {
    const status = $("licenseStatus");
    if (!status || !st) return;
    let text = st.message || "";
    if (st.key_masked) {
      text += " · ključ: " + st.key_masked;
      if (st.instance_name) text += " · uređaj: " + st.instance_name;
    }
    if (st.pro && st.valid_until) {
      try { text += " · važi do " + new Date(st.valid_until).toLocaleDateString(LOCALE); } catch (_) {}
    }
    status.className = "small " + (st.pro ? "ok-text" : "muted");
    status.textContent = text;
    const deact = $("btnLicenseDeactivate");
    if (deact) deact.hidden = !(st.key_masked && st.instance_name);
    const btnA = $("btnLicenseActivate");
    if (btnA) btnA.textContent = st.pro ? "Promeni ključ" : "Aktiviraj";
  }

  async function loadLicense() {
    if (TOKEN) return;
    const status = $("licenseStatus");
    try {
      renderLicense(await api("/api/license"));
    } catch (err) {
      if (status) { status.className = "small err-text"; status.textContent = "Ne mogu da pročitam licencu: " + err.message; }
    }
  }

  async function activateLicense() {
    const key = ($("licenseKey").value || "").trim();
    if (!key) { setMsg("Unesi licencni ključ.", "err"); return; }
    const btn = $("btnLicenseActivate");
    btn.disabled = true;
    try {
      const st = await api("/api/license/activate", { method: "POST", body: { key }, timeoutMs: 30000 });
      $("licenseKey").value = "";
      renderLicense(st);
      setMsg(st.pro ? "Pro licenca je aktivirana. Hvala!" : (st.message || ""), st.pro ? "ok" : "err");
      await refresh();
    } catch (err) {
      setMsg("Aktivacija nije uspela: " + err.message, "err");
    } finally { btn.disabled = false; }
  }

  async function checkLicense() {
    const btn = $("btnLicenseCheck");
    btn.disabled = true;
    try {
      const st = await api("/api/license/validate", { method: "POST", timeoutMs: 30000 });
      renderLicense(st);
      setMsg(st.pro ? "Licenca je proverena (aktivna)." : (st.message || "Licenca nije aktivna."), st.pro ? "ok" : "err");
    } catch (err) {
      setMsg("Provera nije uspela: " + err.message, "err");
    } finally { btn.disabled = false; }
  }

  async function deactivateLicense() {
    const btn = $("btnLicenseDeactivate");
    btn.disabled = true;
    try {
      const st = await api("/api/license/deactivate", { method: "POST", timeoutMs: 30000 });
      renderLicense(st);
      setMsg("Ovaj uređaj je deaktiviran. Ključ možeš aktivirati na drugom uređaju.", "ok");
      await refresh();
    } catch (err) {
      setMsg("Deaktivacija nije uspela: " + err.message, "err");
    } finally { btn.disabled = false; }
  }

  // ------------------------------------------------------------ profili dece
  function renderProfiles(p) {
    state.profiles = p;
    const items = (p && p.items) || [];
    const box = $("profilesList");
    const summary = $("profilesSummary");
    const hint = $("profilesProHint");
    const add = $("btnAddProfile");
    if (!box) return;
    const limit = Number((p && p.limit) || 1);
    if (summary) {
      summary.textContent = "Profila: " + items.length + " / " + limit + " · "
        + (p && p.pro ? "Pro licenca je aktivna" : "Core (1 profil)");
    }
    const atLimit = items.length >= limit;
    if (hint) {
      hint.hidden = Boolean(p && p.pro) || !atLimit;
      if (p && !p.pro && atLimit) hint.textContent = "Core podržava 1 profil. Za više dece (do 4) aktiviraj Remi OS Pro licencu.";
    }
    if (add) add.disabled = atLimit;
    box.replaceChildren();
    for (const item of items) {
      const active = p && item.id === p.active_id;
      const nameInput = el("input", { type: "text", value: item.name || "", maxlength: 40,
        placeholder: "Ime", "aria-label": "Ime deteta" });
      const ageInput = el("input", { type: "text", value: item.age || "", maxlength: 20,
        placeholder: "Uzrast", "aria-label": "Uzrast" });
      box.appendChild(el("div", { class: "profile-row" + (active ? " active" : "") }, [
        nameInput,
        ageInput,
        el("button", { type: "button", class: "btn small secondary", text: active ? "Aktivan" : "Koristi",
          disabled: active, onclick: () => selectProfile(item.id) }),
        el("button", { type: "button", class: "btn small secondary", text: "Sačuvaj",
          onclick: () => saveProfile(item.id, nameInput, ageInput) }),
        el("button", { type: "button", class: "btn small danger", text: "Obriši",
          disabled: items.length <= 1, onclick: () => deleteProfile(item) }),
      ]));
    }
  }

  async function selectProfile(id) {
    try {
      await api(API + "/profiles/select", { method: "POST", body: { id }, timeoutMs: 15000 });
      setMsg("Profil je izabran.", "ok");
      await refresh();
    } catch (err) { setMsg("Greška: " + err.message, "err"); }
  }

  async function saveProfile(id, nameInput, ageInput) {
    const name = (nameInput.value || "").trim();
    if (!name) { setMsg("Unesi ime deteta.", "err"); return; }
    try {
      await api(API + "/profiles/update", {
        method: "POST", body: { id, name, age: (ageInput.value || "").trim() }, timeoutMs: 15000,
      });
      setMsg("Profil je sačuvan.", "ok");
      await refresh();
    } catch (err) { setMsg("Greška: " + err.message, "err"); }
  }

  async function deleteProfile(item) {
    const ok = window.confirm("Obrisati profil „" + (item.name || "") + "“? Memorija i razgovori ovog deteta biće uklonjeni.");
    if (!ok) return;
    try {
      await api(API + "/profiles/delete", { method: "POST", body: { id: item.id }, timeoutMs: 15000 });
      setMsg("Profil je obrisan.", "ok");
      await refresh();
    } catch (err) { setMsg("Greška: " + err.message, "err"); }
  }

  async function addProfile() {
    const nameInput = $("newProfileName");
    const ageInput = $("newProfileAge");
    if (!nameInput) return;
    const name = (nameInput.value || "").trim();
    if (!name) { setMsg("Unesi ime deteta.", "err"); return; }
    const btn = $("btnAddProfile");
    if (btn) btn.disabled = true;
    try {
      await api(API + "/profiles", {
        method: "POST", body: { name, age: (ageInput && ageInput.value || "").trim() }, timeoutMs: 15000,
      });
      nameInput.value = "";
      if (ageInput) ageInput.value = "";
      setMsg("Profil je dodat.", "ok");
      await refresh();
    } catch (err) {
      setMsg("Greška: " + err.message, "err");
    } finally {
      const p = state.profiles || {};
      if (btn) btn.disabled = ((p.items || []).length >= Number(p.limit || 1));
    }
  }

  function render(data) {
    state.data = data;

    // --- upotreba danas
    const used = Number(data.seconds_used || 0);
    const lim = Number(data.daily_limit_min || 0);
    $("usedText").textContent = fmtMinutes(used) + " min";
    $("turnsText").textContent = String(data.turns || 0);
    $("wakesText").textContent = String(data.wakes || 0);
    $("remainingText").textContent = lim > 0 && data.remaining_min !== null && data.remaining_min !== undefined
      ? Number(data.remaining_min).toFixed(1) + " min" : "bez limita";
    const pct = lim > 0 ? Math.min(100, (used / (lim * 60)) * 100) : 0;
    $("limitFill").style.width = pct + "%";
    $("limitText").textContent = lim > 0
      ? "Iskorišćeno " + pct.toFixed(0) + "% dnevnog limita (" + lim + " min)."
      : "Dnevni limit nije podešen.";

    // --- obaveštenje o blokadi
    const banner = $("blockedBanner");
    if (data.blocked === "limit") {
      banner.hidden = false;
      banner.textContent = "Dnevni limit je dostignut — robot je „umoran“ do sutra.";
    } else if (data.blocked === "bedtime") {
      banner.hidden = false;
      banner.textContent = "Tiho vreme je aktivno — robot ne odgovara u ovom periodu.";
    } else {
      banner.hidden = true;
      banner.textContent = "";
    }

    // --- forma (ne diraj dok roditelj kuca)
    const editing = document.activeElement && FORM_IDS.includes(document.activeElement.id);
    if (!editing) {
      $("dailyLimit").value = String(lim);
      $("bedtimeStart").value = (data.bedtime && data.bedtime.start) || "";
      $("bedtimeEnd").value = (data.bedtime && data.bedtime.end) || "";
    }

    // --- poslednji razgovori
    const activeProf = ((state.profiles && state.profiles.items) || []).find(
      (x) => state.profiles && x.id === state.profiles.active_id
    );
    const activeLabel = $("activeProfileLabel");
    if (activeLabel) activeLabel.textContent = activeProf ? "— " + activeProf.name : "";
    const box = $("recentList");
    box.replaceChildren();
    const recent = data.recent || [];
    if (!recent.length) {
      box.appendChild(el("p", { class: "muted", text: "Danas još nema zabeleženih razgovora." }));
    } else {
      for (const rec of recent.slice().reverse()) {
        box.appendChild(el("div", { class: "recent-item" }, [
          el("div", { class: "who", text: fmtTime(rec.ts) }),
          el("div", { class: "txt", text: "Dete: " + (rec.user || "") }),
          el("div", { class: "txt", text: "Remi: " + (rec.assistant || "") }),
        ]));
      }
    }

    // --- roboti
    const robots = data.robots || [];
    $("robotsStatus").textContent = robots.length
      ? "Povezanih robota: " + robots.length + " (" + robots.map((r) => fmtTime(r.connected_at)).join(", ") + ")"
      : "Trenutno nema povezanih robota.";

    // --- uparivanje
    const p = data.pairing || {};
    $("wsUrl").textContent = p.ws_url || "";
    state.tokenVisible = false;
    $("pairToken").textContent = maskToken(p.token);
    $("btnShowToken").textContent = "Prikaži";
    $("qrImg").src = "/api/setup/qr.svg?data=" + encodeURIComponent(p.portal_url || p.qr || "");
  }

  async function refresh() {
    try {
      const [data, profiles] = await Promise.all([api(API + "/state"), api(API + "/profiles")]);
      renderProfiles(profiles);
      render(data);
    } catch (err) {
      if (err && (err.status === 401 || err.status === 403)) {
        setMsg("Pristup panelu sa telefona traži token iz QR koda (Remi OS wizard → Poveži robota → panel na telefonu).", "err");
      } else {
        setMsg("Ne mogu da osvežim podatke: " + err.message, "err");
      }
    }
  }

  async function saveSettings() {
    const status = $("saveStatus");
    const btn = $("btnSave");
    const limit = Number($("dailyLimit").value || 0);
    if (!Number.isFinite(limit) || limit < 0 || limit > 1440) {
      status.className = "err-text";
      status.textContent = "Limit mora biti između 0 i 1440 minuta.";
      return;
    }
    const body = {
      daily_limit_min: Math.round(limit),
      bedtime_start: $("bedtimeStart").value || "",
      bedtime_end: $("bedtimeEnd").value || "",
    };
    btn.disabled = true;
    status.className = "muted";
    status.textContent = "Čuvam…";
    try {
      await api(API + "/settings", { method: "POST", body });
      status.className = "ok-text";
      status.textContent = "Sačuvano.";
      setMsg("");
      await refresh();
    } catch (err) {
      status.className = "err-text";
      status.textContent = "Greška: " + err.message;
    } finally {
      btn.disabled = false;
    }
  }

  function bindEvents() {
    $("btnRefresh").addEventListener("click", refresh);
    $("btnSave").addEventListener("click", saveSettings);
    const addProfileBtn = $("btnAddProfile");
    if (addProfileBtn) addProfileBtn.addEventListener("click", addProfile);
    const newProfileName = $("newProfileName");
    if (newProfileName) {
      newProfileName.addEventListener("keydown", (e) => { if (e.key === "Enter") addProfile(); });
    }
    if ($("btnLicenseActivate")) {
      $("btnLicenseActivate").addEventListener("click", activateLicense);
      $("btnLicenseCheck").addEventListener("click", checkLicense);
      $("btnLicenseDeactivate").addEventListener("click", deactivateLicense);
      $("licenseKey").addEventListener("keydown", (e) => { if (e.key === "Enter") activateLicense(); });
    }

    if (TOKEN) {
      const setupLink = document.querySelector('a[href="/setup"]');
      if (setupLink) {
        setupLink.removeAttribute("href");
        setupLink.textContent = "Podešavanja su na računaru";
        setupLink.style.opacity = "0.6";
        setupLink.style.cursor = "default";
      }
      const rotate = $("btnRotateToken");
      if (rotate) rotate.hidden = true;
      const qr = $("qrImg");
      if (qr) qr.hidden = true;
      const lic = $("licenseCard");
      if (lic) lic.hidden = true;
    }

    $("btnShowToken").addEventListener("click", () => {
      const p = ((state.data && state.data.pairing) || {});
      state.tokenVisible = !state.tokenVisible;
      $("pairToken").textContent = state.tokenVisible ? (p.token || "") : maskToken(p.token);
      $("btnShowToken").textContent = state.tokenVisible ? "Sakrij" : "Prikaži";
    });

    for (const btn of document.querySelectorAll("[data-copy]")) {
      btn.addEventListener("click", async () => {
        const target = btn.getAttribute("data-copy");
        let text = "";
        if (target === "pairToken") text = ((state.data && state.data.pairing) || {}).token || "";
        else { const node = $(target); text = node ? node.textContent : ""; }
        try {
          await navigator.clipboard.writeText(text);
          setMsg("Kopirano u clipboard.", "ok");
        } catch (_) {
          setMsg("Kopiranje nije uspelo (izaberi tekst i kopiraj ručno).", "err");
        }
      });
    }

    $("btnRotateToken").addEventListener("click", async () => {
      try {
        await api("/api/setup/token/rotate", { method: "POST", timeoutMs: 30000 });
        setMsg("Novi token je napravljen (stari više ne važi).", "ok");
        await refresh();
      } catch (err) {
        setMsg("Greška: " + err.message, "err");
      }
    });

    for (const link of document.querySelectorAll("[data-set-lang]")) {
      link.addEventListener("click", async (ev) => {
        ev.preventDefault();
        const lang = link.getAttribute("data-set-lang");
        let saved = false;
        if (!TOKEN) {
          try {
            await api("/api/setup/config", { method: "POST", body: { language: lang }, timeoutMs: 10000 });
            saved = true;
          } catch (_) { /* ostaje ?lang= u URL-u */ }
        }
        const url = new URL(window.location.href);
        if (saved) url.searchParams.delete("lang");
        else url.searchParams.set("lang", lang);
        window.location.href = url.toString();
      });
    }

    window.addEventListener("pagehide", () => {
      if (state.timer) { clearInterval(state.timer); state.timer = null; }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    refresh();
    loadLicense();
    state.timer = setInterval(refresh, 10000);
  });
})();
