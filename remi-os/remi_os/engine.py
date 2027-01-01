"""Remi engine: STT -> LLM (streaming) -> TTS po recenici -> robot (WebSocket).

Port legacy servera (server/remi_server.py) u Remi OS paket:
- sve putanje iz AppPaths (radi na Windows/Linux/macOS),
- LLM podesavanja i base_url/api_key se citaju u vreme odgovora (wizard ih menja bez restarta),
- roditeljski rezim iz config.parental (config.json),
- protokol prema robotu je identican (state/say/emote/audio_start/audio_end/move).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from openai import AsyncOpenAI, OpenAI

from .paths import AppPaths, package_dir
from .profiles import ProfileStore
from .robot_language import (
    ALL_WAKE_GREETINGS,
    ALL_WAKE_PREFIXES,
    get_robot_language,
    normalize_robot_language,
)
from .stt import STT
from .tts import TTS, clean_for_tts

TTS_SAMPLE_RATE = 16000
TTS_AUDIO_CHUNK = 1024              # 32 ms @16k mono s16le
TTS_LEAD_AHEAD_S = 0.7              # koliko audio-a sme da ide ispred reprodukcije

# Wake word: Whisper ume da napise "Remi" kao "Rimi"/"Remy" - zato varijante.
# Pozdravni prefiks i pozdravi su unija za sr/en/es (dete moze da pozove i na
# drugom jeziku, a Whisper nekad napise "Hej" umesto "Hey").
WAKE_RE = re.compile(r"(?i)\b(r[éeèê]mi|r[éeèê]my|rimi|reni|remmi|renmi)\b")
WAKE_PREFIXES = ALL_WAKE_PREFIXES
WAKE_GREETING_TEXTS = ALL_WAKE_GREETINGS
_PUNCT = " ,.!?;:-\n\t¡¿"
_WAKE_PREFIX_RE = re.compile(
    r"(?i)^[\s,.:;!?¡¿-]*(?:" + "|".join(re.escape(p) for p in WAKE_PREFIXES) + r")\b"
    r"[\s,.:;!?¡¿-]*"
)
MOVE_RE = re.compile(r"<move:(\w+):(\d+)>")
EMOTE_RE = re.compile(r"<emote:(\w+)>")
EMOTES = {"neutral", "happy", "sad", "surprised", "thinking", "sleepy", "curious", "love"}
_SENTENCE_RE = re.compile(r"[.!?\u2026]+(?=\s|$)")

MEM_EXTRACT_PROMPT = get_robot_language("sr")["memory_extract_prompt"]


# ------------------------------------------------------------------ tekst/tagovi
def extract_moves(answer: str):
    """Izdvoji <move:dir:ms> i <emote:ime> tagove; vrati (pokreti, emocija, cist tekst)."""
    moves = [(m.group(1), int(m.group(2))) for m in MOVE_RE.finditer(answer)]
    emote = None
    for m in EMOTE_RE.finditer(answer):
        if m.group(1).lower() in EMOTES:
            emote = m.group(1).lower()
            break
    clean = EMOTE_RE.sub("", MOVE_RE.sub("", answer)).strip()
    return moves, emote, clean


def parse_emote(text: str):
    for m in EMOTE_RE.finditer(text or ""):
        e = m.group(1).lower()
        if e in EMOTES:
            return e
    return None


def strip_tags(text: str) -> str:
    return MOVE_RE.sub("", EMOTE_RE.sub("", text or "")).strip()


def strip_wake(text: str, language: str | None = None):
    """'hej/hey/hola remi' -> ostatak pitanja ('' = samo poziv); None = nema wake.

    Prihvata pozdravne prefikse svih podrzanih jezika (sr/en/es) bez obzira na
    ``language``; parametar je tu radi citljivosti na mestima poziva.
    """
    m = WAKE_RE.search(text or "")
    if not m:
        return None
    rest = (text[:m.start()] + " " + text[m.end():]).strip(_PUNCT)
    rest = re.sub(r"\s+", " ", rest).strip()
    rest = _WAKE_PREFIX_RE.sub("", rest, count=1).strip(_PUNCT)
    if rest.lower() in WAKE_GREETING_TEXTS:
        rest = ""
    return rest


def _hhmm(s: str):
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", str(s or ""))
    return (int(m.group(1)) * 60 + int(m.group(2))) if m else None


class RemiEngine:
    """Obrada razgovora sa robotom; drzi memoriju, upotrebu i logove u paths."""

    def __init__(self, config, paths: AppPaths, llm):
        self.config = config
        self.paths = paths
        self.llm = llm
        self.stt = STT(config, paths)
        self.tts = TTS(config, paths)
        self.profiles = ProfileStore(paths)
        self._sync_client: OpenAI | None = None
        self._sync_key: tuple[str, str] | None = None
        self._async_client: AsyncOpenAI | None = None
        self._async_key: tuple[str, str] | None = None

    # ------------------------------------------------------------------ LLM klijenti
    def _llm_key(self) -> tuple[str, str]:
        return (self.llm.effective_base_url(), self.llm.effective_api_key())

    def _sync_llm(self) -> OpenAI:
        key = self._llm_key()
        if self._sync_client is None or self._sync_key != key:
            self._sync_client = OpenAI(base_url=key[0], api_key=key[1], timeout=120)
            self._sync_key = key
        return self._sync_client

    def _async_llm(self) -> AsyncOpenAI:
        key = self._llm_key()
        if self._async_client is None or self._async_key != key:
            self._async_client = AsyncOpenAI(base_url=key[0], api_key=key[1], timeout=120)
            self._async_key = key
        return self._async_client

    # ------------------------------------------------------------------ jezik / persona / memorija
    def robot_language(self) -> str:
        return normalize_robot_language(getattr(self.config.robot, "language", "en"))

    def language_info(self) -> dict:
        return get_robot_language(self.robot_language())

    def _persona_path(self) -> Path:
        lang = self.robot_language()
        info = self.language_info()
        filename = str(info["persona_filename"])
        if lang == "sr":
            # Za srpski je legacy ime remi.md (kompatibilnost sa postojećim podacima).
            if self.paths.persona_file.exists():
                return self.paths.persona_file
        else:
            candidate = self.paths.personas_dir / filename
            if candidate.exists():
                return candidate
        packaged = package_dir() / "persona" / filename
        if packaged.exists():
            return packaged
        return package_dir() / "persona" / "remi.md"

    def load_memory(self, profile_id: str | None = None) -> dict:
        return self.profiles.memory(profile_id)

    def save_memory(self, mem: dict, profile_id: str | None = None) -> None:
        self.profiles.set_memory(mem, profile_id)

    def system_prompt(self, profile_id: str | None = None) -> str:
        info = self.language_info()
        labels = info["memory"]
        try:
            base = self._persona_path().read_text(encoding="utf-8").strip()
        except OSError:
            base = info["fallback_persona"]
        mem = self.load_memory(profile_id)
        extra = []
        if mem.get("child_name"):
            extra.append(labels["name"].format(v=mem["child_name"]))
        if mem.get("age"):
            extra.append(labels["age"].format(v=mem["age"]))
        if mem.get("interests"):
            extra.append(labels["likes"].format(v=", ".join(mem["interests"][:12])))
        if mem.get("facts"):
            extra.append(labels["facts"].format(v="; ".join(mem["facts"][-12:])))
        if mem.get("last_story"):
            extra.append(labels["last_story"].format(v=str(mem["last_story"])[:500]))
        if extra:
            base += "\n\n" + labels["heading"] + "\n" + "\n".join(extra)
        return base

    def memory_update(self, q: str, a: str) -> None:
        """Poziva se u pozadini posle odgovora: izdvoji cinjenice i sacuvaj."""
        try:
            llm_cfg = self.config.llm
            info = self.language_info()
            profile_id = self.profiles.active_id()
            resp = self._sync_llm().chat.completions.create(
                model=llm_cfg.model,
                messages=[{"role": "system", "content": info["memory_extract_prompt"]},
                          {"role": "user", "content": (
                              f"{info['memory_child_label']}: {q}\n"
                              f"{info['memory_robot_label']}: {a}"
                          )}],
                temperature=0.2, max_tokens=200,
                **({"reasoning_effort": "none"} if llm_cfg.reasoning_effort else {}),
            )
            raw = (resp.choices[0].message.content or "").strip()
            m = re.search(r"\{.*\}", raw, re.S)
            if not m:
                return
            data = json.loads(m.group(0))
            mem = self.load_memory(profile_id)
            changed = False
            for k in ("child_name", "age"):
                v = data.get(k)
                if isinstance(v, str) and v.strip() and len(v) <= 60:
                    mem[k] = v.strip()
                    changed = True
            for k, limit in (("interests", 20), ("facts", 30)):
                v = data.get(k)
                if isinstance(v, list):
                    cur = mem.get(k, [])
                    for item in v:
                        if isinstance(item, str) and item.strip() and item.strip() not in cur:
                            cur.append(item.strip()[:160])
                    mem[k] = cur[-limit:]
                    changed = True
            st = data.get("last_story")
            if isinstance(st, str) and st.strip():
                mem["last_story"] = st.strip()[:500]
                changed = True
            if changed:
                self.save_memory(mem, profile_id)
                print("[mem] azurirano:", json.dumps(mem, ensure_ascii=False)[:200])
        except Exception as exc:  # noqa: BLE001
            print("[mem] greska:", repr(exc)[:160])

    # ------------------------------------------------------------------ upotreba / roditeljski rezim
    def _load_usage(self) -> dict:
        try:
            return json.loads(self.paths.usage_file.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}

    def _save_usage(self, u: dict) -> None:
        self.paths.usage_file.parent.mkdir(parents=True, exist_ok=True)
        self.paths.usage_file.write_text(json.dumps(u, ensure_ascii=False, indent=2), encoding="utf-8")

    def today(self) -> str:
        return datetime.now().strftime("%Y-%m-%d")

    def usage_today(self) -> dict:
        u = self._load_usage().get(self.today(), {})
        return {
            "seconds": float(u.get("seconds", 0.0)),
            "turns": int(u.get("turns", 0)),
            "wakes": int(u.get("wakes", 0)),
        }

    def add_usage(self, seconds: float = 0.0, turns: int = 0, wakes: int = 0) -> None:
        try:
            allu = self._load_usage()
            d = allu.get(self.today()) or {}
            d["seconds"] = round(float(d.get("seconds", 0.0)) + seconds, 1)
            d["turns"] = int(d.get("turns", 0)) + turns
            d["wakes"] = int(d.get("wakes", 0)) + wakes
            allu[self.today()] = d
            self._save_usage(allu)
        except Exception as exc:  # noqa: BLE001
            print("[usage] greska:", repr(exc)[:160])

    def parental_config(self) -> dict:
        p = self.config.parental
        return {
            "daily_limit_min": int(p.daily_limit_min or 0),
            "bedtime_start": p.bedtime_start,
            "bedtime_end": p.bedtime_end,
        }

    def check_blocked(self):
        cfg = self.parental_config()
        bs, be = _hhmm(cfg.get("bedtime_start", "")), _hhmm(cfg.get("bedtime_end", ""))
        if bs is not None and be is not None:
            now = datetime.now()
            cur = now.hour * 60 + now.minute
            in_window = (bs <= cur < be) if bs <= be else (cur >= bs or cur < be)
            if in_window:
                return "bedtime"
        lim = int(cfg.get("daily_limit_min", 0) or 0)
        if lim > 0 and self.usage_today()["seconds"] >= lim * 60:
            return "limit"
        return None

    def recent_questions(self, n: int = 10, profile_id: str | None = None) -> list[dict]:
        out: list[dict] = []
        pid = profile_id or self.profiles.active_id()
        try:
            lines = self.paths.conversations_log.read_text(encoding="utf-8", errors="ignore").splitlines()[-1000:]
        except Exception:  # noqa: BLE001
            return out
        today = datetime.now().astimezone().date()
        for ln in lines:
            try:
                rec = json.loads(ln)
                if str(rec.get("profile") or "default") != pid:
                    continue
                ts = datetime.fromisoformat(rec["ts"]).astimezone().date()
                if ts == today:
                    out.append({"ts": rec["ts"], "user": rec.get("user", ""), "assistant": rec.get("assistant", "")})
            except Exception:  # noqa: BLE001
                continue
        return out[-n:]

    def log_turn(self, user_text: str, answer: str, profile_id: str | None = None) -> None:
        try:
            self.paths.conversations_log.parent.mkdir(parents=True, exist_ok=True)
            rec = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "user": user_text,
                "assistant": answer,
                "profile": profile_id or self.profiles.active_id(),
            }
            with self.paths.conversations_log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            try:
                os.chmod(self.paths.conversations_log, 0o600)
            except OSError:
                pass
        except Exception as exc:  # noqa: BLE001
            print("[log] greska:", repr(exc)[:160])

    def purge_profile_history(self, profile_id: str) -> None:
        """Obrisi razgovore jednog profila iz lokalnog conversations.jsonl."""
        path = self.paths.conversations_log
        try:
            if not path.exists():
                return
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
            kept = []
            for ln in lines:
                try:
                    rec = json.loads(ln)
                except Exception:  # noqa: BLE001
                    kept.append(ln)
                    continue
                if not isinstance(rec, dict) or str(rec.get("profile") or "default") != profile_id:
                    kept.append(ln)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(("\n".join(kept) + "\n") if kept else "", encoding="utf-8")
            os.replace(tmp, path)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
        except OSError:
            pass

    # ------------------------------------------------------------------ audio streaming
    async def stream_pcm(self, ws, pcm: bytes, t0: float, sent_ms: float,
                         lead_s: float = TTS_LEAD_AHEAD_S) -> float:
        """Salje PCM chunkove, drzeci se ~realnog vremena (ne pretici reprodukciju)."""
        for i in range(0, len(pcm), TTS_AUDIO_CHUNK):
            piece = pcm[i:i + TTS_AUDIO_CHUNK]
            await ws.send_bytes(piece)
            sent_ms += len(piece) / (TTS_SAMPLE_RATE * 2.0) * 1000.0
            ahead = sent_ms - (time.monotonic() - t0) * 1000.0
            if ahead > lead_s * 1000.0:
                await asyncio.sleep((ahead - lead_s * 1000.0) / 1000.0)
        return sent_ms

    async def send_ack(self, ws) -> None:
        """Kratak 'Hmm...' dok se LLM jos misli (subjektivno smanjuje cekanje)."""
        try:
            ack_texts = self.language_info()["ack_texts"]
            cands = [self.tts.cached(t, f"ack{i}") for i, t in enumerate(ack_texts)]
        except Exception:  # noqa: BLE001
            cands = []
        cands = [p for p in cands if p]
        if not cands:
            return
        pcm = cands[int(time.time()) % len(cands)]
        await ws.send_json({"cmd": "audio_start", "fmt": "s16le", "rate": TTS_SAMPLE_RATE,
                            "channels": 1, "bytes": len(pcm)})
        t0 = time.monotonic()
        await self.stream_pcm(ws, pcm, t0, 0.0)
        await ws.send_json({"cmd": "audio_end"})

    async def send_say(self, ws, spoken: str, emote: str, pcm_tts: bytes) -> int:
        """Posalji say + (ako ima) audio stream + state idle. Vraca trajanje u ms."""
        if pcm_tts:
            speaking_ms = int(len(pcm_tts) * 1000.0 / (TTS_SAMPLE_RATE * 2))
        else:
            speaking_ms = max(1600, min(12000, len(spoken) * 55))
        await ws.send_json({"cmd": "say", "text": spoken, "emote": emote, "speaking_ms": speaking_ms})
        if pcm_tts:
            await ws.send_json({"cmd": "audio_start", "fmt": "s16le", "rate": TTS_SAMPLE_RATE,
                                "channels": 1, "bytes": len(pcm_tts)})
            t0 = time.monotonic()
            sent = await self.stream_pcm(ws, pcm_tts, t0, 0.0)
            await ws.send_json({"cmd": "audio_end"})
            elapsed_ms = (time.monotonic() - t0) * 1000.0
            backlog_s = max(0.0, (sent - elapsed_ms) / 1000.0)
            await asyncio.sleep(backlog_s + 0.35)
            await ws.send_json({"cmd": "state", "state": "idle"})
        return speaking_ms

    # ------------------------------------------------------------------ odgovor (streaming po recenici)
    async def run_streaming_answer(self, ws, text: str, history: list):
        """LLM stream -> TTS po recenici -> audio chunkovi. Vraca (spoken, broj_pokreta, emote)."""
        llm_cfg = self.config.llm
        profile_id = self.profiles.active_id()
        msgs = [{"role": "system", "content": self.system_prompt(profile_id)}] + history[-20:] + [
            {"role": "user", "content": text}
        ]
        history.append({"role": "user", "content": text})

        kwargs = dict(
            model=llm_cfg.model, messages=msgs,
            temperature=float(llm_cfg.temperature), max_tokens=int(llm_cfg.max_tokens), stream=True,
        )
        if llm_cfg.reasoning_effort:
            kwargs["reasoning_effort"] = llm_cfg.reasoning_effort
        stream = await self._async_llm().chat.completions.create(**kwargs)

        q: asyncio.Queue = asyncio.Queue()
        full = {"text": ""}

        async def producer():
            buf = ""
            try:
                async for chunk in stream:
                    try:
                        delta = chunk.choices[0].delta.content or ""
                    except Exception:  # noqa: BLE001
                        delta = ""
                    if not delta:
                        continue
                    full["text"] += delta
                    buf += delta
                    while True:
                        m = _SENTENCE_RE.search(buf)
                        if not m:
                            break
                        sent = buf[:m.end()]
                        buf = buf[m.end():]
                        clean = strip_tags(sent)
                        if clean:
                            await q.put(clean)
                if buf.strip():
                    clean = strip_tags(buf)
                    if clean:
                        await q.put(clean)
            except Exception as exc:  # noqa: BLE001
                print("[llm] stream greska:", repr(exc)[:200])
            finally:
                await q.put(None)

        async def consumer():
            first = True
            t0 = None
            sent_ms = 0.0
            while True:
                sent = await q.get()
                if sent is None:
                    break
                sent_tts = clean_for_tts(sent)
                if not sent_tts:
                    continue
                pcm = await asyncio.to_thread(self.tts.synth, sent_tts)
                if not pcm:
                    continue
                if first:
                    first = False
                    emote_now = parse_emote(full["text"]) or "neutral"
                    await ws.send_json({"cmd": "say", "text": "", "emote": emote_now, "speaking_ms": 60000})
                    await ws.send_json({"cmd": "audio_start", "fmt": "s16le", "rate": TTS_SAMPLE_RATE,
                                        "channels": 1, "bytes": 0})
                    t0 = time.monotonic()
                sent_ms = await self.stream_pcm(ws, pcm, t0, sent_ms)

            moves, emote, spoken = extract_moves(full["text"])
            if not first:
                if emote:
                    await ws.send_json({"cmd": "emote", "emote": emote})
                await ws.send_json({"cmd": "audio_end"})
                if t0 is not None:
                    elapsed_ms = (time.monotonic() - t0) * 1000.0
                    ahead = sent_ms - elapsed_ms
                    if ahead > 0:
                        await asyncio.sleep(ahead / 1000.0)
                await asyncio.sleep(0.35)
                await ws.send_json({"cmd": "state", "state": "idle"})
            else:
                await ws.send_json({"cmd": "say", "text": spoken, "emote": emote or "neutral",
                                    "speaking_ms": max(1600, min(12000, len(spoken) * 55))})
            history.append({"role": "assistant", "content": spoken})
            self.log_turn(text, spoken, profile_id)
            for d, ms in moves:
                await ws.send_json({"cmd": "move", "dir": d, "ms": ms})
            return spoken, len(moves), emote

        prod = asyncio.create_task(producer())
        cons = asyncio.create_task(consumer())
        await asyncio.gather(prod, cons)
        result = cons.result()
        spoken, n_moves, emote = result
        print(f"[llm] {spoken!r} emote={emote} moves={n_moves} (streaming)")
        return spoken, n_moves, emote

    # ------------------------------------------------------------------ obrada iskaza
    async def _answer(self, ws, text: str, history: list, greet_on_empty: bool) -> None:
        """Zajednicki odgovor (LLM+TTS) za glasovni i tekstualni unos."""
        info = self.language_info()
        blocked = self.check_blocked()
        if blocked:
            spoke = info["block_texts"][blocked]
            pcm_tts = await asyncio.to_thread(self.tts.cached, spoke, f"block_{blocked}")
            await self.send_say(ws, spoke, "sleepy", pcm_tts)
            return

        if not text:
            if not greet_on_empty:
                await ws.send_json({"cmd": "state", "state": "idle"})
                return
            spoke = info["wake_greeting"]
            pcm_tts = await asyncio.to_thread(self.tts.cached, spoke, "wake_greeting")
            await self.send_say(ws, spoke, "happy", pcm_tts)
            self.add_usage(seconds=3.0, wakes=1)
            return

        self.add_usage(wakes=1)
        await self.send_ack(ws)

        t_ans = time.monotonic()
        spoken, _n_moves, _emote = await self.run_streaming_answer(ws, text, history)
        dur_s = time.monotonic() - t_ans
        self.add_usage(seconds=dur_s + 4.0, turns=1)

        asyncio.create_task(asyncio.to_thread(self.memory_update, text, spoken))

    async def process_utterance(self, ws, pcm_bytes: bytes, history: list, require_wake: bool) -> None:
        await ws.send_json({"cmd": "state", "state": "thinking"})
        text = await asyncio.to_thread(self.stt.transcribe, pcm_bytes)
        print(f"[stt] {text!r} (require_wake={require_wake})")

        if require_wake:
            question = strip_wake(text, self.robot_language())
            if question is None:
                print(f"[wake] nije prepoznat wake ('{self.language_info()['wake_word']}') - ignorišem")
                await ws.send_json({"cmd": "state", "state": "idle"})
                return
            text = question

        await self._answer(ws, text, history, greet_on_empty=True)

    async def process_text(self, ws, text: str, history: list) -> None:
        """Tekstualni unos (PWA /sim, telefon, test klijenti): bez STT-a i wake reci."""
        await ws.send_json({"cmd": "state", "state": "thinking"})
        text = (text or "").strip()
        if not text:
            await ws.send_json({"cmd": "state", "state": "idle"})
            return
        print(f"[text] {text!r}")
        await self._answer(ws, text, history, greet_on_empty=False)

    async def handle_utterance(self, ws, pcm_bytes: bytes, history: list, require_wake: bool) -> None:
        """Ulaz iz ws_routes.py; na gresku vrati robot u idle (da ne ostane 'thinking')."""
        try:
            await self.process_utterance(ws, pcm_bytes, history, require_wake)
        except Exception as exc:  # noqa: BLE001
            print("[engine] greska:", repr(exc)[:200])
            try:
                await ws.send_json({"cmd": "state", "state": "idle"})
            except Exception:  # noqa: BLE001
                pass

    async def handle_text(self, ws, text: str, history: list) -> None:
        """Ulaz iz ws_routes.py za tekstualne poruke ({"ask": "..."} / {"cmd":"ask","text":...})."""
        try:
            await self.process_text(ws, text, history)
        except Exception as exc:  # noqa: BLE001
            print("[engine] greska (text):", repr(exc)[:200])
            try:
                await ws.send_json({"cmd": "state", "state": "idle"})
            except Exception:  # noqa: BLE001
                pass

    # ------------------------------------------------------------------ zivotni ciklus
    def warm(self) -> None:
        """Sinhrono (poziva se iz thread-a): zagrej TTS kes za ceste fraze."""
        try:
            self.tts.warm()
        except Exception as exc:  # noqa: BLE001
            print("[engine] warm greska:", repr(exc)[:160])

    def shutdown(self) -> None:
        try:
            self.tts.shutdown()
        except Exception:  # noqa: BLE001
            pass
