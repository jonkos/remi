/* Remi OS — setup wizard (vanilla JS, bez spoljnih biblioteka).
   API ugovor: remi_os/wizard/routes.py + docs/REMiOS.md */
(() => {
  "use strict";

  const MAX_STEPS = 5;
  const $ = (id) => document.getElementById(id);
  // Jezik stranice dolazi iz <html lang="...">; saljemo ga API-ju da bi poruke bile na istom jeziku.
  const LANG = (document.documentElement.lang || "").toLowerCase().startsWith("sr") ? "sr" : "en";

  const state = {
    data: null,
    step: 1,
    backend: "builtin",
    builtinModel: "",
    robotProfile: "remi-esp32",
    dlTimer: null,
    sttTimer: null,
    voiceTimer: null,
    startedOk: false,
    tokenVisible: false,
  };

  // ------------------------------------------------------------ pomocne
  function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else if (k === "onclick" && typeof v === "function") node.addEventListener("click", v);
      else if (k === "checked" || k === "disabled" || k === "hidden") node[k] = Boolean(v);
      else if (k === "value") node.value = v;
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

  function setSetupError(text) {
    const e = $("setupError");
    e.hidden = !text;
    e.textContent = text || "";
  }

  function fmtSize(bytes) {
    if (!bytes) return "?";
    const gb = bytes / 1073741824;
    if (gb >= 1) return gb.toFixed(2) + " GB";
    return Math.max(1, Math.round(bytes / 1048576)) + " MB";
  }

  async function api(path, { method = "GET", body = null, timeoutMs = 30000 } = {}) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const headers = { "X-Remi-Lang": LANG };
      if (body !== null) headers["Content-Type"] = "application/json";
      const res = await fetch(path, {
        method,
        headers,
        body: body !== null ? JSON.stringify(body) : undefined,
        signal: ctrl.signal,
      });
      const text = await res.text();
      let data = {};
      try { data = text ? JSON.parse(text) : {}; } catch (_) { data = { detail: text.slice(0, 300) }; }
      if (!res.ok) throw new Error((data && data.detail) || ("HTTP " + res.status));
      return data;
    } catch (err) {
      if (err && err.name === "AbortError") throw new Error("Zahtev je trajao previše (timeout).");
      throw err;
    } finally {
      clearTimeout(timer);
    }
  }

  function clearDlTimer() {
    if (state.dlTimer) { clearInterval(state.dlTimer); state.dlTimer = null; }
  }

  function clearSttTimer() {
    if (state.sttTimer) { clearInterval(state.sttTimer); state.sttTimer = null; }
  }

  function clearVoiceTimer() {
    if (state.voiceTimer) { clearInterval(state.voiceTimer); state.voiceTimer = null; }
  }

  function robotLanguage() {
    return ((state.data && state.data.config && state.data.config.robot) || {}).language || "en";
  }

  function languageRow(lang) {
    return ((state.data && state.data.robot_languages) || []).find((x) => x.id === lang) || {};
  }

  function wakeWord() {
    return (state.data && state.data.wake_word) || languageRow(robotLanguage()).wake_word || "Hey Remi";
  }

  // ------------------------------------------------------------ koraci
  function setStep(n) {
    if (!state.data) return;
    state.step = Math.max(1, Math.min(MAX_STEPS, n));
    for (let i = 1; i <= MAX_STEPS; i++) {
      const sec = $("step-" + i);
      if (sec) sec.classList.toggle("active", i === state.step);
      const li = document.querySelector('.stepper li[data-step="' + i + '"]');
      if (li) {
        li.classList.toggle("active", i === state.step);
        li.classList.toggle("done", i < state.step);
      }
    }
    const pct = Math.round((state.step / MAX_STEPS) * 100);
    $("progressFill").style.width = pct + "%";
    $("progress").setAttribute("aria-valuenow", String(pct));
    $("progressLabel").textContent = "Korak " + state.step + " od " + MAX_STEPS;
    $("btnBack").disabled = state.step === 1;
    const labels = ["Počni →", "Dalje →", "Dalje →", "Dalje →", "Završi podešavanje ✓"];
    $("btnNext").textContent = labels[state.step - 1];
    if (state.step !== 3) clearDlTimer();
    if (state.step !== 4) { clearSttTimer(); clearVoiceTimer(); }
    setMsg("");
    setSetupError("");
    if (state.step === 3) renderStep3();
    if (state.step === 4) renderStep4();
    if (state.step === 5) renderPairing();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // ------------------------------------------------------------ korak 1
  function renderHardware() {
    const hw = (state.data && state.data.hardware) || {};
    const kv = el("table", { class: "kv" });
    const rows = [
      ["Sistem", (hw.os || "?") + " " + (hw.arch || "")],
      ["Procesor", (hw.cpu_count || "?") + " jezgara"],
      ["Memorija (RAM)", hw.ram_gb ? hw.ram_gb + " GB" : "nepoznato"],
      ["Grafička kartica", hw.gpu_name
        ? hw.gpu_name + (hw.vram_gb ? " (" + hw.vram_gb + " GB VRAM)" : "")
        : "nije detektovana (radi na procesoru)"],
    ];
    for (const [k, v] of rows) {
      kv.appendChild(el("tr", {}, [el("td", { text: k }), el("td", { text: v })]));
    }
    $("hwSummary").replaceChildren(kv);
  }

  // ------------------------------------------------------------ korak 2
  function currentBackendFromConfig() {
    return (state.data.config.llm && state.data.config.llm.backend) || "builtin";
  }

  function selectBackend(backend, { quiet = false } = {}) {
    state.backend = backend;
    const names = ["builtin", "ollama", "lmstudio", "remote"];
    for (const b of names) {
      const radio = document.querySelector('input[name="backend"][value="' + b + '"]');
      if (radio) radio.checked = b === backend;
      const card = document.querySelector('.opt-card[data-backend="' + b + '"]');
      if (card) card.classList.toggle("selected", b === backend);
    }
    $("builtinModels").hidden = backend !== "builtin";
    $("ollamaPanel").hidden = backend !== "ollama";
    $("lmstudioPanel").hidden = backend !== "lmstudio";
    $("remotePanel").hidden = backend !== "remote";
    if (!quiet) setMsg("");
  }

  function renderBuiltinModels() {
    const list = $("builtinList");
    list.replaceChildren();
    const models = state.data.models || [];
    const recs = state.data.recommended_model_ids || [];
    const cfgModel = (state.data.config.llm && state.data.config.llm.model) || "";
    let selected = state.builtinModel;
    if (!selected) {
      if (models.some((m) => m.id === cfgModel)) selected = cfgModel;
      else if (recs.length) selected = recs[0];
      else if (models.length) selected = models[0].id;
    }
    if (!selected && models.length) selected = models[0].id;
    state.builtinModel = selected || "";
    if (!models.length) {
      list.appendChild(el("p", { class: "muted", text: "Katalog modela je prazan." }));
      return;
    }
    for (const m of models) {
      const title = el("span", { class: "title", text: m.name });
      if (m.recommended) title.appendChild(el("span", { class: "badge rec", text: "Preporučeno" }));
      if (m.downloaded) title.appendChild(el("span", { class: "badge dl", text: "Preuzeto" }));
      const hw = state.data.hardware || {};
      if (hw.ram_gb && m.min_ram_gb && hw.ram_gb < m.min_ram_gb) {
        title.appendChild(el("span", { class: "badge warn", text: "Malo RAM-a" }));
      }
      const meta = el("span", { class: "meta",
        text: m.description + " · " + m.quant + " · " + fmtSize(m.size_bytes) +
          (m.min_ram_gb ? " · min. RAM " + m.min_ram_gb + " GB" : "") });
      const input = el("input", { type: "radio", name: "builtinModel", value: m.id, checked: m.id === state.builtinModel });
      const card = el("label", { class: "opt-card" + (m.id === state.builtinModel ? " selected" : "") }, [input, title, meta]);
      input.addEventListener("change", () => {
        if (!input.checked) return;
        state.builtinModel = m.id;
        for (const c of list.querySelectorAll(".opt-card")) c.classList.remove("selected");
        card.classList.add("selected");
      });
      list.appendChild(card);
    }
  }

  function renderModelSelect(backend) {
    const isOllama = backend === "ollama";
    const statusEl = $(isOllama ? "ollamaStatus" : "lmstudioStatus");
    const selectWrap = $(isOllama ? "ollamaSelectWrap" : "lmstudioSelectWrap");
    const select = $(isOllama ? "ollamaModel" : "lmstudioModel");
    const inputWrap = $(isOllama ? "ollamaInputWrap" : "lmstudioInputWrap");
    const input = $(isOllama ? "ollamaModelInput" : "lmstudioModelInput");
    const b = ((state.data.llm || {}).backends || {})[backend] || {};
    statusEl.textContent = b.available ? "Servis radi: " + (b.detail || "ok") : (b.detail || "Servis nije dostupan");
    const models = b.models || [];
    select.replaceChildren();
    if (models.length) {
      for (const name of models) select.appendChild(el("option", { value: name, text: name }));
      selectWrap.hidden = false;
      inputWrap.hidden = true;
      const cfgModel = state.data.config.llm && state.data.config.llm.backend === backend ? state.data.config.llm.model : "";
      if (cfgModel && models.includes(cfgModel)) select.value = cfgModel;
    } else {
      selectWrap.hidden = true;
      inputWrap.hidden = false;
      input.value = state.data.config.llm && state.data.config.llm.backend === backend
        ? (state.data.config.llm.model || "") : "";
    }
  }

  function pickedModel(backend) {
    const b = ((state.data.llm || {}).backends || {})[backend] || {};
    const models = b.models || [];
    if (models.length) {
      return $(backend === "ollama" ? "ollamaModel" : "lmstudioModel").value.trim();
    }
    return $(backend === "ollama" ? "ollamaModelInput" : "lmstudioModelInput").value.trim();
  }

  function renderBackendUi() {
    const llm = state.data.config.llm || {};
    state.backend = currentBackendFromConfig();
    if (llm.backend === "builtin") state.builtinModel = llm.model || "";
    renderBuiltinModels();
    renderModelSelect("ollama");
    renderModelSelect("lmstudio");
    $("remoteBaseUrl").value = llm.backend === "remote" ? (llm.base_url || "") : "";
    $("remoteApiKey").value = llm.backend === "remote" ? (llm.api_key || "") : "";
    $("remoteModel").value = llm.backend === "remote" ? (llm.model || "") : "";
    selectBackend(state.backend, { quiet: true });
  }

  function collectStep2() {
    const backend = state.backend;
    if (backend === "builtin") {
      if (!state.builtinModel) throw new Error("Izaberite model.");
      return { llm: { backend: "builtin", model: state.builtinModel, base_url: "", api_key: "local" } };
    }
    if (backend === "ollama" || backend === "lmstudio") {
      const model = pickedModel(backend);
      if (!model) throw new Error("Upišite naziv modela za " + (backend === "ollama" ? "Ollama" : "LM Studio") + ".");
      return { llm: { backend, model, base_url: "" } };
    }
    if (backend === "remote") {
      const base = $("remoteBaseUrl").value.trim();
      const model = $("remoteModel").value.trim();
      const key = $("remoteApiKey").value.trim() || "local";
      if (!/^https?:\/\//i.test(base)) throw new Error("Base URL mora počinjati sa http:// ili https://");
      if (!model) throw new Error("Upišite naziv modela.");
      return { llm: { backend: "remote", base_url: base, api_key: key, model } };
    }
    throw new Error("Nepoznat backend.");
  }

  // ------------------------------------------------------------ korak 3
  function renderDownloadStatus(st) {
    const area = $("dlArea");
    if (!area || !st) return;
    area.hidden = false;
    const fill = $("dlFill");
    const text = $("dlText");
    if (fill) fill.style.width = Math.max(0, Math.min(100, Number(st.percent) || 0)) + "%";
    if (text) {
      let s = (st.message || "Preuzimanje…");
      if (st.total_bytes) s += " " + fmtSize(st.done_bytes || 0) + " / " + fmtSize(st.total_bytes) +
        " (" + (Number(st.percent) || 0).toFixed(1) + "%)";
      if (st.error) s += " — Greška: " + st.error;
      text.textContent = s;
      text.className = st.error ? "err-text" : "muted";
    }
    const cancel = $("dlCancel");
    if (cancel) cancel.disabled = !st.active;
  }

  async function pollDownload() {
    try {
      const st = await api("/api/setup/download", { timeoutMs: 15000 });
      renderDownloadStatus(st);
      if (!st.active) {
        clearDlTimer();
        if (!st.error && st.percent >= 100 && state.data) {
          const m = (state.data.models || []).find((x) => x.id === st.model_id);
          if (m) m.downloaded = true;
          setMsg("Model je preuzet.", "ok");
          renderStep3();
        }
      }
    } catch (_) { /* sledeci poll */ }
  }

  async function maybeResumeDownload() {
    try {
      const st = await api("/api/setup/download", { timeoutMs: 15000 });
      if (st.active) {
        renderDownloadStatus(st);
        clearDlTimer();
        state.dlTimer = setInterval(pollDownload, 1000);
      }
    } catch (_) { /* ignore */ }
  }

  async function startDownload(modelId) {
    const area = $("dlArea");
    if (area) area.hidden = false;
    try {
      await api("/api/setup/download-model", {
        method: "POST", body: { model_id: modelId }, timeoutMs: 60000,
      });
      clearDlTimer();
      state.dlTimer = setInterval(pollDownload, 1000);
      await pollDownload();
    } catch (err) {
      const text = $("dlText");
      if (text) { text.className = "err-text"; text.textContent = "Greška: " + err.message; }
    }
  }

  function addStartLlmButton(box, label = "Pokreni mozak") {
    const btn = el("button", { type: "button", text: label });
    const status = el("p", { id: "llmStartStatus", class: "muted", "aria-live": "polite" });
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      status.className = "muted";
      status.textContent = "Pokrećem model… može potrajati i do 2 minuta.";
      try {
        const res = await api("/api/setup/start-llm", { method: "POST", timeoutMs: 200000 });
        if (res.ok) {
          state.startedOk = true;
          status.className = "ok-text";
          status.textContent = "Mozak radi: " + ((res.status && res.status.model) || (res.status && res.status.backend) || "spremno");
          $("step3Warn").hidden = true;
        } else {
          state.startedOk = false;
          status.className = "err-text";
          status.textContent = "Mozak nije pokrenut: " + ((res.status && res.status.detail) || "nepoznata greška");
          $("step3Warn").hidden = false;
        }
      } catch (err) {
        state.startedOk = false;
        status.className = "err-text";
        status.textContent = "Greška: " + err.message;
        $("step3Warn").hidden = false;
      } finally {
        btn.disabled = false;
      }
    });
    box.appendChild(btn);
    box.appendChild(status);
  }

  function renderStep3() {
    if (!state.data) return;
    clearDlTimer();
    const box = $("step3Info");
    box.replaceChildren();
    $("step3Warn").hidden = true;
    const backend = state.data.config.llm.backend;

    if (backend === "builtin") {
      const id = state.builtinModel || state.data.config.llm.model;
      const model = (state.data.models || []).find((m) => m.id === id);
      if (!model) {
        box.appendChild(el("p", { class: "err-text", text: "Model nije izabran." }));
        box.appendChild(el("button", { type: "button", text: "← Vrati se na izbor modela", onclick: () => setStep(2) }));
        return;
      }
      if (!model.downloaded) {
        box.appendChild(el("p", { class: "fg",
          text: "Izabran je " + model.name + " (" + model.quant + ", " + fmtSize(model.size_bytes) + ")." }));
        box.appendChild(el("p", { class: "muted",
          text: "Preuzimanje traje u zavisnosti od brzine interneta; može se nastaviti ako se prekine." }));
        const btn = el("button", { type: "button", text: "Preuzmi model (" + fmtSize(model.size_bytes) + ")" });
        btn.addEventListener("click", () => startDownload(model.id));
        box.appendChild(btn);
        const area = el("div", { id: "dlArea", hidden: true }, [
          el("div", { class: "dl-track" }, [el("div", { id: "dlFill" })]),
          el("p", { id: "dlText", class: "muted", "aria-live": "polite" }),
          el("button", { type: "button", class: "btn secondary small", id: "dlCancel", text: "Otkaži preuzimanje",
            onclick: async () => { try { await api("/api/setup/download-cancel", { method: "POST" }); } catch (_) {} } }),
        ]);
        box.appendChild(area);
        maybeResumeDownload();
      } else {
        box.appendChild(el("p", { class: "ok-text",
          text: "Model je već preuzet: " + model.name + " (" + model.quant + ", " + fmtSize(model.size_bytes) + ")." }));
        addStartLlmButton(box);
      }
      return;
    }

    const cfg = state.data.config.llm;
    const names = { ollama: "Ollama", lmstudio: "LM Studio", remote: "Spoljni (remote) server" };
    box.appendChild(el("p", { class: "fg", text: "Backend: " + (names[backend] || backend) }));
    box.appendChild(el("p", { class: "muted", text: "Model: " + (cfg.model || "-") }));
    box.appendChild(el("p", { class: "muted",
      text: "Adresa: " + (backend === "remote" ? (cfg.base_url || "-") : (backend === "ollama" ? "http://127.0.0.1:11434/v1" : "http://127.0.0.1:1234/v1")) }));
    addStartLlmButton(box, "Proveri vezu sa mozgom");
  }

  // ------------------------------------------------------------ korak 4
  function renderRobotLanguage() {
    const sel = $("robotLanguage");
    if (!sel) return;
    const lang = robotLanguage();
    const row = languageRow(lang);
    if (!Array.from(sel.options).some((o) => o.value === lang)) {
      sel.appendChild(el("option", { value: lang, text: row.label || lang }));
    }
    sel.value = lang;
    const info = $("robotLanguageInfo");
    if (info) {
      info.textContent = "Wake reč: " + (row.wake_word || wakeWord())
        + " · glas: " + (row.voice || "")
        + " · " + (row.voice_ready ? "glas je preuzet" : "glas nije preuzet");
    }
  }

  function renderTtsInfo() {
    const info = ((state.data || {}).tts || {}).info || {};
    const parts = [];
    parts.push("Piper: " + (info.piper ? "dostupan" : "nije dostupan (proveri glas u voices/piper)"));
    parts.push("ffmpeg: " + (info.ffmpeg ? "dostupan" : "nije dostupan"));
    if (info.espeak) parts.push("espeak-ng: dostupan (rezerva)");
    $("ttsInfo").textContent = parts.join(" · ");
  }

  function renderVoice() {
    const statusEl = $("voiceStatus");
    const btn = $("btnPrepareVoice");
    const st = (state.data && state.data.voice) || {};
    if (statusEl) {
      let text = st.message || "";
      if (st.active) {
        const pct = Math.max(0, Math.min(100, Number(st.percent) || 0));
        text += " " + Math.round(pct) + "%";
        if (st.total_bytes) text += " (" + fmtSize(st.done_bytes || 0) + " / " + fmtSize(st.total_bytes) + ")";
      }
      if (st.error) text += " — Greška: " + st.error;
      statusEl.className = st.error ? "err-text" : (st.ready ? "ok-text" : "muted small");
      statusEl.textContent = text;
    }
    if (btn) {
      btn.hidden = Boolean(st.ready);
      btn.disabled = Boolean(st.active);
      btn.textContent = st.active ? "Preuzimam…" : "Preuzmi glas";
    }
  }

  function applyVoicePayload(res) {
    if (!res || !state.data) return;
    if (res.voice) state.data.voice = res.voice;
    if (res.wake_word) state.data.wake_word = res.wake_word;
    if (res.languages) state.data.robot_languages = res.languages;
    if (res.robot_language) state.data.robot_language = res.robot_language;
    if (typeof res.piper === "boolean") {
      state.data.tts = state.data.tts || {};
      state.data.tts.info = state.data.tts.info || {};
      state.data.tts.info.piper = res.piper;
    }
  }

  async function pollVoice() {
    try {
      const res = await api("/api/setup/voice", { timeoutMs: 15000 });
      applyVoicePayload(res);
      renderVoice();
      renderRobotLanguage();
      renderTtsInfo();
      if (!(res.voice && res.voice.active)) clearVoiceTimer();
    } catch (_) { /* sledeci poll */ }
  }

  async function refreshVoice() {
    try {
      const res = await api("/api/setup/voice", { timeoutMs: 15000 });
      applyVoicePayload(res);
      renderVoice();
      renderRobotLanguage();
      renderTtsInfo();
      if (res.voice && res.voice.active && !state.voiceTimer) {
        state.voiceTimer = setInterval(pollVoice, 1000);
      }
    } catch (_) { /* ignore */ }
  }

  async function startVoicePrepare() {
    try {
      const res = await api("/api/setup/prepare-voice", {
        method: "POST", body: { language: robotLanguage() }, timeoutMs: 30000,
      });
      applyVoicePayload(res);
      renderVoice();
      renderRobotLanguage();
      clearVoiceTimer();
      state.voiceTimer = setInterval(pollVoice, 1000);
      await pollVoice();
    } catch (err) {
      const statusEl = $("voiceStatus");
      if (statusEl) { statusEl.className = "err-text"; statusEl.textContent = "Greška: " + err.message; }
    }
  }

  function renderStep4() {
    if (!state.data) return;
    clearVoiceTimer();
    const cfg = state.data.config;
    const sel = $("ttsEngine");
    const engine = (cfg.tts && cfg.tts.engine) || "piper";
    if (!Array.from(sel.options).some((o) => o.value === engine)) {
      if (engine !== "none") sel.appendChild(el("option", { value: engine, text: engine }));
    }
    sel.value = engine;
    renderRobotLanguage();
    renderTtsInfo();
    renderVoice();
    $("consentCheck").checked = Boolean(cfg.consent && cfg.consent.parent_ack);
    $("testResult").replaceChildren();
    $("ttsStatus").textContent = "";
    renderStt();
    refreshVoice();
  }

  // ------------------------------------------------------------ STT priprema (korak 4)
  function renderStt() {
    const stt = (state.data && state.data.stt) || {};
    const status = stt.status || {};
    const statusEl = $("sttStatus");
    const btn = $("btnPrepareStt");
    if (!statusEl || !btn) return;
    const model = stt.model || "small";
    if (stt.ready) {
      statusEl.className = "ok-text";
      statusEl.textContent = "STT model je spreman (faster-whisper: " + model + ").";
      btn.disabled = true;
      btn.textContent = "Preuzeto";
      return;
    }
    if (status.active) {
      statusEl.className = "muted small";
      statusEl.textContent = (status.message || "Preuzimam STT model…") + " Može potrajati par minuta.";
      btn.disabled = true;
      btn.textContent = "Preuzimam…";
      if (!state.sttTimer) state.sttTimer = setInterval(pollStt, 1500);
      return;
    }
    if (status.error) {
      statusEl.className = "err-text";
      statusEl.textContent = "Greška: " + status.error;
      btn.disabled = false;
      btn.textContent = "Pokušaj ponovo";
      return;
    }
    statusEl.className = "muted small";
    statusEl.textContent = "Model nije preuzet — bez njega prvo prepoznavanje govora traži internet.";
    btn.disabled = false;
    btn.textContent = "Pripremi prepoznavanje govora";
  }

  async function pollStt() {
    try {
      const st = await api("/api/setup/stt", { timeoutMs: 15000 });
      if (!state.data) return;
      state.data.stt = Object.assign({}, state.data.stt, st);
      renderStt();
      if (!(st.status && st.status.active)) clearSttTimer();
    } catch (_) { /* sledeci poll */ }
  }

  async function startSttPrepare() {
    const btn = $("btnPrepareStt");
    if (btn) btn.disabled = true;
    try {
      const res = await api("/api/setup/prepare-stt", { method: "POST", timeoutMs: 30000 });
      if (state.data) {
        state.data.stt = Object.assign({}, state.data.stt, {
          model: res.model, ready: false, status: res.status || {},
        });
      }
      renderStt();
      clearSttTimer();
      state.sttTimer = setInterval(pollStt, 1500);
      await pollStt();
    } catch (err) {
      if (state.data) {
        state.data.stt = Object.assign({}, state.data.stt, {
          status: { active: false, error: err.message, message: "" },
        });
      }
      renderStt();
    }
  }

  // ------------------------------------------------------------ korak 5
  function profileValues() {
    const pairing = (state.data && state.data.pairing) || {};
    const cfg = (state.data && state.data.config) || {};
    const modelId = (cfg.llm && cfg.llm.model) || "";
    const modelObj = ((state.data && state.data.models) || []).find((m) => m.id === modelId);
    return {
      api_base: pairing.api_base || "",
      ws_url: pairing.ws_url || "",
      token: pairing.token || "",
      host: pairing.host || "",
      port: String(pairing.port || ""),
      model: modelObj ? modelObj.name : (modelId || "bilo koji"),
      sim_url: pairing.sim_url || "",
      wake_word: wakeWord(),
    };
  }

  function renderRobotProfileDetails() {
    const profiles = (state.data && state.data.robot_profiles) || [];
    const p = profiles.find((x) => x.id === state.robotProfile);
    const values = profileValues();
    $("robotProfileDesc").textContent = p ? (p.description || "") : "";
    const stepsEl = $("robotSteps");
    stepsEl.replaceChildren();
    if (p) {
      for (const s of (p.steps || [])) {
        const text = String(s).replace(/\{(\w+)\}/g, (m, k) => (values[k] !== undefined ? values[k] : m));
        stepsEl.appendChild(el("li", { text }));
      }
    }
    $("robotProfileNote").textContent = p && p.notes
      ? String(p.notes).replace(/\{(\w+)\}/g, (m, k) => (values[k] !== undefined ? values[k] : m))
      : "";
    const qrCard = $("qrPairingCard");
    if (qrCard) qrCard.hidden = !(p && (p.id === "remi-esp32" || p.id === "esp32-diy"));
  }

  function renderRobotProfiles() {
    const sel = $("robotProfile");
    if (!sel) return;
    const profiles = (state.data && state.data.robot_profiles) || [];
    sel.replaceChildren();
    for (const p of profiles) {
      sel.appendChild(el("option", { value: p.id, text: p.name + (p.status === "planned" ? " (u pripremi)" : "") }));
    }
    if (!profiles.some((p) => p.id === state.robotProfile)) {
      state.robotProfile = profiles.length ? profiles[0].id : "";
    }
    sel.value = state.robotProfile;
    renderRobotProfileDetails();
  }

  function renderPairing() {
    const p = (state.data && state.data.pairing) || {};
    state.tokenVisible = false;
    $("wsUrl").textContent = p.ws_url || "";
    $("apiBase").textContent = p.api_base || "";
    $("pairToken").textContent = "•".repeat(Math.min(24, (p.token || "").length || 0));
    $("btnShowToken").textContent = "Prikaži";
    const qr = $("qrImg");
    qr.src = "/api/setup/qr.svg?data=" + encodeURIComponent(p.portal_url || p.qr || "");
    qr.alt = "QR kod za uparivanje robota (otvara Remi-Setup portal)";
    const cq = $("companionQr");
    const cl = $("companionLink");
    const cc = $("companionCard");
    if (cq) {
      cq.src = "/api/setup/qr.svg?data=" + encodeURIComponent(p.companion_url || p.qr || "");
      cq.hidden = !(p.companion_url || p.qr);
    }
    if (cl) cl.href = p.companion_url || "#";
    if (cc) cc.hidden = !(p.companion_url || p.qr);
    const sl = $("simLink");
    if (sl) sl.href = p.sim_url || "/sim";
    renderRobotProfiles();
  }

  function showDone() {
    const steps = $("steps");
    steps.replaceChildren(el("section", { class: "card" }, [
      el("h2", { text: "Remi OS je spreman! 🎉" }),
      el("p", { class: "fg", text: "Robot se sada može povezati na Remi OS preko Wi-Fi mreže." }),
      el("p", { class: "muted",
        text: ("1) Uključi robota i (ako je nov) poveži telefon na Remi-Setup (šifra remi1234). " +
              "2) Skeniraj QR iz koraka 5 ili upiši podatke. 3) Reci: „{wake}!“").replace("{wake}", wakeWord()) }),
      el("p", {}, [el("a", { href: "/panel", class: "btn primary", text: "Otvori roditeljski panel →" })]),
    ]));
    $("stepper").hidden = true;
    $("progress").hidden = true;
    $("progressLabel").hidden = true;
    $("doneBanner").hidden = false;
    $("btnNext").disabled = true;
    $("btnBack").disabled = true;
    setMsg("Podešavanje je završeno.", "ok");
  }

  // ------------------------------------------------------------ tokovi
  async function onNext() {
    const step = state.step;
    setMsg("");
    setSetupError("");
    try {
      if (step === 1) {
        setStep(2);
      } else if (step === 2) {
        const patch = collectStep2();
        const res = await api("/api/setup/config", { method: "POST", body: patch, timeoutMs: 30000 });
        state.data.config = res.config;
        state.startedOk = false;
        setStep(3);
      } else if (step === 3) {
        if (!state.startedOk) $("step3Warn").hidden = false;
        setStep(4);
      } else if (step === 4) {
        if (!$("consentCheck").checked) {
          setMsg("Potvrdite saglasnost roditelja/staratelja da nastavite.", "err");
          return;
        }
        const res = await api("/api/setup/config", { method: "POST",
          body: { consent: { parent_ack: true } }, timeoutMs: 30000 });
        state.data.config = res.config;
        setStep(5);
      } else if (step === 5) {
        await api("/api/setup/complete", { method: "POST", timeoutMs: 30000 });
        state.data.setup_complete = true;
        showDone();
      }
    } catch (err) {
      if (step === 5) setSetupError("Greška: " + err.message);
      else setMsg("Greška: " + err.message, "err");
    }
  }

  // ------------------------------------------------------------ inicijalizacija
  function bindEvents() {
    $("btnNext").addEventListener("click", onNext);
    $("btnBack").addEventListener("click", () => setStep(state.step - 1));

    for (const radio of document.querySelectorAll('input[name="backend"]')) {
      radio.addEventListener("change", () => { if (radio.checked) selectBackend(radio.value); });
    }

    $("btnTestLlm").addEventListener("click", async () => {
      const out = $("testResult");
      out.replaceChildren();
      const btn = $("btnTestLlm");
      btn.disabled = true;
      const questions = {
        sr: "Zdravo! Kako se zoveš?",
        en: "Hello! What's your name?",
        es: "¡Hola! ¿Cómo te llamas?",
        de: "Hallo! Wie heißt du?",
        fr: "Bonjour ! Comment tu t'appelles ?",
      };
      const q = questions[robotLanguage()] || questions.en;
      out.appendChild(el("div", { class: "bubble user", text: q }));
      const wait = el("div", { class: "bubble ai muted", text: "Razmišljam…" });
      out.appendChild(wait);
      try {
        const res = await api("/api/setup/test-llm", { method: "POST", body: { prompt: q }, timeoutMs: 120000 });
        if (res.ok) { wait.className = "bubble ai"; wait.textContent = res.reply; }
        else { wait.className = "bubble ai err-text"; wait.textContent = res.error || "Greška"; }
      } catch (err) {
        wait.className = "bubble ai err-text";
        wait.textContent = "Greška: " + err.message;
      } finally {
        btn.disabled = false;
      }
    });

    $("ttsEngine").addEventListener("change", async () => {
      const engine = $("ttsEngine").value;
      try {
        const res = await api("/api/setup/config", { method: "POST", body: { tts: { engine } }, timeoutMs: 30000 });
        state.data.config = res.config;
        setMsg("Glas je sačuvan.", "ok");
      } catch (err) { setMsg("Greška: " + err.message, "err"); }
    });

    $("btnTestTts").addEventListener("click", async () => {
      const btn = $("btnTestTts");
      const status = $("ttsStatus");
      btn.disabled = true;
      status.className = "muted";
      status.textContent = "Sinteza…";
      try {
        const res = await api("/api/setup/test-tts", { method: "POST", body: {}, timeoutMs: 60000 });
        if (res && res.ok) {
          try { await new Audio(res.audio_url).play(); } catch (_) { /* autoplay blokada */ }
          status.className = "ok-text";
          status.textContent = "Zvuk pušten.";
        } else {
          status.className = "err-text";
          status.textContent = (res && res.error) || "Glas nije proizveo zvuk.";
        }
      } catch (err) {
        status.className = "err-text";
        status.textContent = "Greška: " + err.message;
      } finally {
        btn.disabled = false;
      }
    });

    const langSel = $("robotLanguage");
    if (langSel) {
      langSel.addEventListener("change", async () => {
        const lang = langSel.value;
        try {
          const res = await api("/api/setup/config", { method: "POST", body: { robot: { language: lang } }, timeoutMs: 30000 });
          state.data.config = res.config;
          setMsg("Jezik robota je sačuvan: " + lang, "ok");
          await refreshVoice();
          renderRobotLanguage();
          if (state.data.voice && !state.data.voice.ready && !state.data.voice.active) {
            startVoicePrepare();
          }
        } catch (err) { setMsg("Greška: " + err.message, "err"); }
      });
    }

    const btnVoice = $("btnPrepareVoice");
    if (btnVoice) btnVoice.addEventListener("click", startVoicePrepare);

    $("consentCheck").addEventListener("change", async () => {
      const val = $("consentCheck").checked;
      try {
        const res = await api("/api/setup/config", { method: "POST",
          body: { consent: { parent_ack: val } }, timeoutMs: 30000 });
        state.data.config = res.config;
      } catch (err) { setMsg("Greška: " + err.message, "err"); }
    });

    const btnStt = $("btnPrepareStt");
    if (btnStt) btnStt.addEventListener("click", startSttPrepare);

    $("btnShowToken").addEventListener("click", () => {
      const p = (state.data && state.data.pairing) || {};
      state.tokenVisible = !state.tokenVisible;
      $("pairToken").textContent = state.tokenVisible ? (p.token || "") : "•".repeat(Math.min(24, (p.token || "").length || 0));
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
        const res = await api("/api/setup/token/rotate", { method: "POST", timeoutMs: 30000 });
        state.data.pairing = res.pairing;
        state.data.config.server.token = res.token;
        renderPairing();
        setMsg("Novi token je napravljen (stari više ne važi).", "ok");
      } catch (err) { setSetupError("Greška: " + err.message); }
    });

    const profileSel = $("robotProfile");
    if (profileSel) {
      profileSel.addEventListener("change", async () => {
        state.robotProfile = profileSel.value;
        try {
          const res = await api("/api/setup/config", {
            method: "POST", body: { robot: { profile: state.robotProfile } }, timeoutMs: 30000,
          });
          state.data.config = res.config;
          setMsg("Robot je sačuvan: " + state.robotProfile, "ok");
        } catch (err) { setMsg("Greška: " + err.message, "err"); }
        renderRobotProfileDetails();
      });
    }

    bindLanguageSwitch();

    window.addEventListener("pagehide", () => { clearDlTimer(); clearSttTimer(); clearVoiceTimer(); });
  }

  function bindLanguageSwitch() {
    for (const link of document.querySelectorAll("[data-set-lang]")) {
      link.addEventListener("click", async (ev) => {
        ev.preventDefault();
        const lang = link.getAttribute("data-set-lang");
        let saved = false;
        try {
          await api("/api/setup/config", { method: "POST", body: { language: lang }, timeoutMs: 10000 });
          saved = true;
        } catch (_) { /* ostaje ?lang= u URL-u */ }
        const url = new URL(window.location.href);
        if (saved) url.searchParams.delete("lang");
        else url.searchParams.set("lang", lang);
        window.location.href = url.toString();
      });
    }
  }

  async function init() {
    bindEvents();
    try {
      state.data = await api("/api/setup/state", { timeoutMs: 90000 });
    } catch (err) {
      setMsg("Ne mogu da učitam stanje Remi OS-a: " + err.message, "err");
      $("step-1").classList.add("active");
      $("btnNext").disabled = true;
      $("btnBack").disabled = true;
      return;
    }
    $("doneBanner").hidden = !state.data.setup_complete;
    state.robotProfile = ((state.data.config || {}).robot || {}).profile || "remi-esp32";
    renderHardware();
    renderBackendUi();
    setStep(1);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
