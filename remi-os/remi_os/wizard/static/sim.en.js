/* Remi OS simulator robota: WS klijent (/ws) + tekst/mikrofon + audio 16 kHz PCM. */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const FACE = { idle: "🙂", listening: "👂", thinking: "🤔", speaking: "🗣️" };
  const EMOTE = {
    neutral: "🙂", happy: "😄", sad: "😢", surprised: "😮",
    thinking: "🤔", sleepy: "😴", curious: "🧐", love: "🥰",
  };
  const TARGET_RATE = 16000;

  let ws = null;
  let audioCtx = null;
  let audioChunks = [];
  let audioActive = false;
  let mic = null;
  let micActive = false;

  const tokenEl = $("simToken");
  const statusEl = $("simStatus");
  const logEl = $("simLog");
  const stateEl = $("simState");
  const faceEl = $("simFace");
  const textEl = $("simText");
  const sendEl = $("simSend");
  const connectEl = $("simConnect");
  const micEl = $("simMic");
  const micHintEl = $("simMicHint");

  function setStatus(text) { statusEl.textContent = text; }
  function setState(name) {
    stateEl.textContent = name ? String(name) : "idle";
    if (FACE[name]) faceEl.textContent = FACE[name];
  }
  function setFace(emote) { if (EMOTE[emote]) faceEl.textContent = EMOTE[emote]; }

  function addMessage(kind, text) {
    const div = document.createElement("div");
    div.className = "sim-msg " + kind;
    div.textContent = text;
    logEl.appendChild(div);
    logEl.scrollTop = logEl.scrollHeight;
    return div;
  }

  function ensureAudio() {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return null;
    if (!audioCtx) audioCtx = new Ctx();
    if (audioCtx.state === "suspended") audioCtx.resume().catch(() => {});
    return audioCtx;
  }

  function playPcm(chunks) {
    if (!chunks || !chunks.length) return;
    let total = 0;
    for (const c of chunks) total += c.byteLength;
    if (!total) return;
    const merged = new Uint8Array(total);
    let off = 0;
    for (const c of chunks) {
      merged.set(new Uint8Array(c), off);
      off += c.byteLength;
    }
    const pcm = new Int16Array(merged.buffer, 0, Math.floor(total / 2));
    if (!pcm.length) return;
    const ctx = ensureAudio();
    if (!ctx) return;
    const f32 = new Float32Array(pcm.length);
    for (let i = 0; i < pcm.length; i++) f32[i] = pcm[i] / 32768;
    const buf = ctx.createBuffer(1, f32.length, TARGET_RATE);
    buf.copyToChannel(f32, 0);
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);
    src.start();
  }

  function handleJson(msg) {
    if (!msg || typeof msg !== "object") return;
    switch (msg.cmd) {
      case "state":
        setState(msg.state);
        break;
      case "say":
        setState("speaking");
        if (msg.text) addMessage("assistant", msg.text);
        if (msg.emote) setFace(msg.emote);
        break;
      case "emote":
        setFace(msg.emote);
        break;
      case "audio_start":
        audioChunks = [];
        audioActive = true;
        break;
      case "audio_end":
        audioActive = false;
        playPcm(audioChunks);
        audioChunks = [];
        break;
      case "move":
        addMessage("sys", "move: " + msg.dir + " " + msg.ms + " ms");
        break;
      default:
        break;
    }
  }

  function handleBinary(data) {
    if (data instanceof ArrayBuffer) {
      audioChunks.push(data);
    } else if (data && data.buffer instanceof ArrayBuffer) {
      audioChunks.push(data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength));
    }
  }

  function connect() {
    const token = (tokenEl.value || "").trim();
    if (token) {
      try { localStorage.setItem("remi_sim_token", token); } catch (e) { /* ignore */ }
    }
    if (!token) {
      setStatus("Enter the token and connect.");
      return;
    }
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
      try { ws.close(); } catch (e) { /* ignore */ }
    }
    const scheme = location.protocol === "https:" ? "wss://" : "ws://";
    setStatus("Connecting…");
    addMessage("sys", "Connecting to " + scheme + location.host + "/ws …");
    ws = new WebSocket(scheme + location.host + "/ws");
    ws.binaryType = "arraybuffer";
    ws.onopen = () => {
      ws.send(JSON.stringify({ hello: "remi", token }));
      setStatus("Connected");
      setState("idle");
      addMessage("sys", "Connected to Remi OS.");
    };
    ws.onmessage = (ev) => {
      if (typeof ev.data === "string") {
        try {
          handleJson(JSON.parse(ev.data));
        } catch (e) { /* ignore */ }
      } else {
        handleBinary(ev.data);
      }
    };
    ws.onclose = (ev) => {
      audioActive = false;
      if (ev && ev.code === 4401) {
        setStatus("Wrong token");
        addMessage("sys", "Wrong token — check the token from the wizard (step 5).");
      } else {
        setStatus("Not connected");
        addMessage("sys", "The connection is closed.");
      }
      setState("not connected");
    };
    ws.onerror = () => setStatus("Connection error");
  }

  function sendAsk() {
    const text = (textEl.value || "").trim();
    if (!text) return;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      addMessage("sys", "Connect first (the “Connect” button).");
      return;
    }
    ensureAudio();
    addMessage("user", text);
    textEl.value = "";
    ws.send(JSON.stringify({ ask: text }));
  }

  function downsampleTo16k(samples, inRate) {
    if (inRate === TARGET_RATE) {
      const out = new Int16Array(samples.length);
      for (let i = 0; i < samples.length; i++) {
        const c = Math.max(-1, Math.min(1, samples[i]));
        out[i] = c < 0 ? c * 32768 : c * 32767;
      }
      return out;
    }
    const ratio = inRate / TARGET_RATE;
    const outLen = Math.max(1, Math.floor(samples.length / ratio));
    const out = new Int16Array(outLen);
    for (let i = 0; i < outLen; i++) {
      const pos = i * ratio;
      const i0 = Math.floor(pos);
      const i1 = Math.min(samples.length - 1, i0 + 1);
      const frac = pos - i0;
      const v = samples[i0] + (samples[i1] - samples[i0]) * frac;
      const c = Math.max(-1, Math.min(1, v));
      out[i] = c < 0 ? c * 32768 : c * 32767;
    }
    return out;
  }

  async function toggleMic() {
    if (micActive) {
      stopMic();
      return;
    }
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      micHintEl.textContent = "Connect first.";
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      micHintEl.textContent = "The microphone is not available in this browser/context (needs http://127.0.0.1 or HTTPS).";
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
      });
      const ctx = ensureAudio();
      if (!ctx) throw new Error("AudioContext is not available");
      const source = ctx.createMediaStreamSource(stream);
      const proc = ctx.createScriptProcessor(4096, 1, 1);
      proc.onaudioprocess = (e) => {
        if (!micActive || !ws || ws.readyState !== WebSocket.OPEN) return;
        const input = e.inputBuffer.getChannelData(0);
        const pcm = downsampleTo16k(input, ctx.sampleRate);
        try {
          ws.send(pcm.buffer);
        } catch (err) { /* ignore */ }
      };
      source.connect(proc);
      proc.connect(ctx.destination);
      mic = { stream, ctx, source, proc };
      micActive = true;
      micEl.textContent = "Recording… (click to stop)";
      micEl.classList.add("recording");
      micHintEl.textContent = "Recording — say your question (no wake word), then click again to send.";
      addMessage("sys", "Recording…");
    } catch (err) {
      micHintEl.textContent = "Microphone not allowed: " + (err && err.message ? err.message : err);
    }
  }

  function stopMic() {
    if (!micActive) return;
    micActive = false;
    const m = mic;
    mic = null;
    if (m) {
      try { m.proc.disconnect(); } catch (e) { /* ignore */ }
      try { m.source.disconnect(); } catch (e) { /* ignore */ }
      try { m.stream.getTracks().forEach((t) => t.stop()); } catch (e) { /* ignore */ }
      try { m.ctx.close(); } catch (e) { /* ignore */ }
    }
    micEl.textContent = "Hold and speak";
    micEl.classList.remove("recording");
    micHintEl.textContent = "Recording sent to Remi.";
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ end: true }));
    }
  }

  function initToken() {
    let urlToken = "";
    try {
      const params = new URLSearchParams(location.search);
      urlToken = params.get("token") || "";
      if (urlToken) {
        try { localStorage.setItem("remi_sim_token", urlToken); } catch (e) { /* ignore */ }
        params.delete("token");
        const q = params.toString();
        const clean = location.pathname + (q ? "?" + q : "") + location.hash;
        history.replaceState(null, "", clean);
      }
    } catch (e) { /* ignore */ }
    tokenEl.value = urlToken || (() => {
      try { return localStorage.getItem("remi_sim_token") || ""; } catch (e) { return ""; }
    })();
  }

  connectEl.addEventListener("click", () => { ensureAudio(); connect(); });
  tokenEl.addEventListener("keydown", (e) => { if (e.key === "Enter") { ensureAudio(); connect(); } });
  sendEl.addEventListener("click", sendAsk);
  textEl.addEventListener("keydown", (e) => { if (e.key === "Enter") sendAsk(); });
  micEl.addEventListener("click", toggleMic);
  window.addEventListener("beforeunload", () => {
    stopMic();
    if (ws) { try { ws.close(); } catch (e) { /* ignore */ } }
  });

  initToken();
  if (tokenEl.value) connect();
})();
