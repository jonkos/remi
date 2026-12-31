/* Remi OS — roditeljski panel (vanilla JS). Podaci: GET /api/parental/state, refresh 10 s. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const state = { data: null, timer: null, tokenVisible: false };
  const FORM_IDS = ["dailyLimit", "bedtimeStart", "bedtimeEnd"];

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
      const res = await fetch(path, {
        method,
        headers: body !== null ? { "Content-Type": "application/json" } : undefined,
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

  function fmtMinutes(seconds) { return (Number(seconds || 0) / 60).toFixed(1); }

  function fmtTime(ts) {
    try {
      const d = new Date(ts);
      return isNaN(d.getTime()) ? String(ts) : d.toLocaleString("sr-RS");
    } catch (_) { return String(ts); }
  }

  function maskToken(token) { return "•".repeat(Math.min(24, (token || "").length || 0)); }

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
      const data = await api("/api/parental/state");
      render(data);
    } catch (err) {
      setMsg("Ne mogu da osvežim podatke: " + err.message, "err");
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
      await api("/api/parental/settings", { method: "POST", body });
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

    window.addEventListener("pagehide", () => {
      if (state.timer) { clearInterval(state.timer); state.timer = null; }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    refresh();
    state.timer = setInterval(refresh, 10000);
  });
})();
