#!/usr/bin/env python3
"""Generise engleske UI fajlove (``*.en.html`` / ``*.en.js``) iz srpskih izvora.

Srpski fajlovi u ``remi_os/wizard/static/`` ostaju izvor istine (i dalje se
serviraju za ``language=sr``). Ovaj skript pravi engleske kopije:

- HTML: prevodi tekstualne cvorove i atribute (title/placeholder/aria-label/alt),
  menja ``lang="sr-Latn"`` u ``lang="en"`` i reference ``/static/X.js`` u
  ``/static/X.en.js``.
- JS: prevodi string literale koji su u recniku (kljucevi su tacan sadrzaj
  literala, ukljucujuci razmake).

Recnik je jedini izvor prevoda za staticki UI; backend poruke se prevode preko
``remi_os.i18n.tr``. Pokreni iz ``remi-os/``:

    python3 scripts/build_ui_en.py           # upiši *.en.* fajlove
    python3 scripts/build_ui_en.py --check   # proveri da su fajlovi u sinhronizaciji
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "remi_os" / "wizard" / "static"

HTML_FILES = ("index.html", "panel.html", "sim.html")
JS_FILES = ("app.js", "panel.js", "sim.js")
TRANSLATABLE_ATTRS = ("title", "placeholder", "aria-label", "alt", "content")

# ---------------------------------------------------------------------------
# Recnik: srpski (normalizovan tekst za HTML / tacan literal za JS) -> engleski
# ---------------------------------------------------------------------------
HTML_EN: dict[str, str] = {
    # ---- index.html ----
    "Remi OS — Podešavanje": "Remi OS — Setup",
    "— podešavanje": "— setup",
    'Lokalni „mozak" za robotskog druga. Bez oblaka, bez naloga.':
        "A local brain for a robot companion. No cloud, no accounts.",
    "Podešavanje je već završeno. Možete proći kroz korake još jednom ili otići u":
        "Setup is already complete. You can go through the steps again or open the",
    "roditeljski panel": "parent panel",
    "Koraci podešavanja": "Setup steps",
    "Dobrodošli": "Welcome",
    "Mozak robota": "Robot brain",
    "Preuzimanje i pokretanje": "Download and start",
    "Test i glas": "Test and voice",
    "Poveži robota": "Connect the robot",
    "Napredak podešavanja": "Setup progress",
    "Korak 1 od 5": "Step 1 of 5",
    "Dobrodošli u Remi OS": "Welcome to Remi OS",
    "Remi OS pretvara ovaj računar u": "Remi OS turns this computer into a",
    "lokalni mozak": "local brain",
    "za robotskog druga: glas deteta → prepoznavanje govora → lokalni AI model → govorni odgovor.":
        "for a robot companion: a child's voice → speech recognition → local AI model → spoken answer.",
    "Sve se dešava": "Everything happens",
    "na ovom računaru": "on this computer",
    "— snimci govora, modeli i memorija razgovora ne napuštaju Vaš računar ni u kom trenutku. Nema oblaka, nema naloga, nema pretplate.":
        "— voice recordings, models and conversation memory never leave your computer. No cloud, no accounts, no subscription.",
    "Proverite hardver koji smo detektovali:": "Check the hardware we detected:",
    "Detektovanje hardvera…": "Detecting hardware…",
    "Izaberite gde će raditi AI model koji odgovara na pitanja.":
        "Choose where the AI model that answers questions will run.",
    "Izvor AI modela": "AI model source",
    "Ugrađeni model (preporučeno)": "Built-in model (recommended)",
    "Model se preuzima i pokreće na ovom računaru (llama.cpp).":
        "The model is downloaded and runs on this computer (llama.cpp).",
    "Dostupni modeli (automatski izbor po hardveru):":
        "Available models (auto-selected for your hardware):",
    "Učitavanje kataloga modela…": "Loading the model catalogue…",
    "Ako već koristite Ollama na ovom računaru.":
        "If you already run Ollama on this computer.",
    "Naziv modela": "Model name",
    "npr. qwen2.5:3b": "e.g. qwen2.5:3b",
    "Ako koristite LM Studio server na ovom računaru.":
        "If you use an LM Studio server on this computer.",
    "npr. local-model": "e.g. local-model",
    "Drugi server (remote)": "Another server (remote)",
    "Bilo koji OpenAI-kompatibilan endpoint (npr. na drugoj mašini).":
        "Any OpenAI-compatible endpoint (e.g. on another machine).",
    "API ključ (opciono)": "API key (optional)",
    "ostavite prazno ako nije potreban": "leave empty if not required",
    "npr. mistral-7b": "e.g. mistral-7b",
    "Učitavanje…": "Loading…",
    "⚠ Nastavljate bez pokretanja mozga — robot neće moći da odgovara na pitanja dok to ne rešite (možete je pokrenuti i kasnije iz panela).":
        "⚠ Continuing without starting the brain — the robot will not be able to answer questions until you fix this (you can start it later from the panel).",
    "Jezik robota": "Robot language",
    "Jezik koji robot govori (persona, glas, prepoznavanje govora i wake reč)":
        "Language the robot speaks (persona, voice, speech recognition and wake word)",
    "Preuzmi glas": "Download voice",
    "Test mozga": "Brain test",
    "Pošaljite probno pitanje izabranom modelu i proverite odgovor.":
        "Send a test question to the selected model and check the answer.",
    "Testiraj mozak": "Test the brain",
    "Glas (TTS)": "Voice (TTS)",
    "Sintetizator glasa": "Voice synthesizer",
    "Piper (srpski, preporučeno)": "Piper (Serbian, recommended)",
    "Bez glasa": "No voice",
    "Pusti glas": "Play voice",
    "Prepoznavanje govora (STT)": "Speech recognition (STT)",
    "Model pretvara dečji govor u tekst (faster-whisper, lokalno). Preuzmi ga sada da prvi razgovor radi odmah i da kasnije radi i bez interneta.":
        "The model turns a child's speech into text (faster-whisper, local). Download it now so the first conversation works right away and later works offline.",
    "Pripremi prepoznavanje govora": "Prepare speech recognition",
    "Ja sam roditelj/staratelj i saglasan/na sam da Remi OS čuva razgovore i memoriju":
        "I am the parent/guardian and I agree that Remi OS stores conversations and memory",
    "lokalno na ovom računaru": "locally on this computer",
    "(ništa se ne šalje u oblak).": "(nothing is sent to the cloud).",
    "Koji robot povezuješ?": "Which robot are you connecting?",
    "Izaberi robota / način povezivanja": "Choose a robot / connection method",
    "Uparivanje robota (QR za telefon)": "Robot pairing (QR for phone)",
    "Uključi robota; ako nema Wi-Fi, diže mrežu":
        "Turn the robot on; with no Wi-Fi it starts the",
    "(šifra": "(password",
    "Telefonom se poveži na": "On your phone, connect to",
    "Skeniraj ovaj QR — otvara se robot portal sa već upisanim podacima; izaberi Wi-Fi mrežu i pritisni":
        "Scan this QR — it opens the robot portal with the details already filled in; choose the Wi-Fi network and press",
    "Sačuvaj i poveži": "Save and connect",
    "QR kod za uparivanje robota": "QR code for robot pairing",
    "Polja na portalu: SSID, lozinka, host, port, token. Nakon restarta robot se sam povezuje na Wi-Fi i na Remi OS.":
        "Portal fields: SSID, password, host, port, token. After a restart the robot connects to Wi-Fi and Remi OS by itself.",
    "Roditeljski panel na telefonu": "Parent panel on your phone",
    "Skeniraj QR telefonom na istoj Wi-Fi mreži (Safari ili Chrome). Panel se otvara u browseru i može se dodati na početni ekran (PWA). Pristup je zaštićen tokenom; podešavanja (wizard) i dalje ostaju na računaru.":
        "Scan the QR with a phone on the same Wi-Fi network (Safari or Chrome). The panel opens in the browser and can be added to the home screen (PWA). Access is protected by a token; setup (wizard) still stays on the computer.",
    "QR za roditeljski panel na telefonu": "QR for the parent panel on a phone",
    "Otvori panel na telefonu": "Open the panel on your phone",
    "Simulator robota (računar ili telefon)": "Robot simulator (computer or phone)",
    "Isprobaj Remi OS bez robota: stranica": "Try Remi OS without a robot: the",
    "se povezuje na isti WebSocket protokol kao robot. Na računaru radi i mikrofon (push-to-talk) i zvučnik; na telefonu preko LAN-a radi tekst, a mikrofon traži HTTPS ili localhost. Roditeljski limiti važe i ovde.":
        "page connects over the same WebSocket protocol as the robot. On a computer, both the microphone (push-to-talk) and the speaker work; on a phone over LAN, text works and the microphone requires HTTPS or localhost. Parental limits apply here too.",
    "Otvori simulator": "Open the simulator",
    "Ručno (napredno)": "Manual (advanced)",
    "WS adresa": "WS address",
    "Kopiraj": "Copy",
    "API osnova (OpenAI-kompatibilno)": "API base (OpenAI-compatible)",
    "Prikaži": "Show",
    "Novi token": "New token",
    "Robot mora biti na istoj Wi-Fi mreži kao ovaj računar.":
        "The robot must be on the same Wi-Fi network as this computer.",
    "← Nazad": "← Back",
    "Počni →": "Start →",
    "Svi podaci ostaju na ovom računaru.": "All data stays on this computer.",
    "Roditeljski panel →": "Parent panel →",

    # ---- panel.html ----
    "Remi OS — Roditeljski panel": "Remi OS — Parent panel",
    "— roditeljski panel": "— parent panel",
    "Pregled upotrebe i podešavanja za roditelje. Svi podaci ostaju na ovom računaru.":
        "Usage overview and settings for parents. All data stays on this computer.",
    "Danas": "Today",
    "Razgovor (vreme)": "Conversation (time)",
    "Pitanja / odgovori": "Questions / answers",
    "Buđenja robota": "Robot wake-ups",
    "Preostalo za danas": "Remaining today",
    "Roditeljska podešavanja": "Parental settings",
    "Dnevni limit (minuta, 0 = bez limita)": "Daily limit (minutes, 0 = no limit)",
    "Tiho vreme — od": "Quiet hours — from",
    "Tiho vreme — do": "Quiet hours — until",
    "Sačuvaj": "Save",
    "Tiho vreme: robot ne odgovara u tom periodu (npr. 21:00–07:00). Ako su polja prazna, tiho vremena nema.":
        "Quiet hours: the robot does not answer during that period (e.g. 21:00–07:00). If the fields are empty, there are no quiet hours.",
    "Poslednji razgovori": "Recent conversations",
    "Ovi podaci ostaju samo na ovom računaru. Prikazana su poslednja pitanja i odgovori iz današnjeg dana.":
        "This data stays on this computer only. The latest questions and answers from today are shown.",
    "WebSocket adresa:": "WebSocket address:",
    "Telefon na mreži": "A phone on the",
    "skenira QR i otvara robot portal sa već popunjenim podacima (host, port, token). Zatim u portalu izaberi Wi-Fi mrežu i sačuvaj.":
        "network scans the QR and opens the robot portal with the details already filled in (host, port, token). Then choose the Wi-Fi network in the portal and save.",
    "Remi OS Pro licenca": "Remi OS Pro license",
    "Core je besplatan i open source. Pro licenca (Creem ključ) otključava Pro funkcije kad izađu i podržava razvoj. Jedan ključ se aktivira na do 3 uređaja; provera radi i offline do 14 dana od poslednje uspešne provere. Core nastavlja da radi i bez licence.":
        "Core is free and open source. The Pro license (Creem key) unlocks Pro features as they ship and supports development. One key activates on up to 3 devices; validation also works offline for up to 14 days after the last successful check. Core keeps working without a license.",
    "Licencni ključ": "License key",
    "Aktiviraj": "Activate",
    "Proveri licencu": "Check license",
    "Deaktiviraj ovaj uređaj": "Deactivate this device",
    "Ključ dobijaš na potvrdi kupovine i u e-pošti (Creem); ako ga izgubiš, potraži ga u Creem customer portalu.":
        "You get the key on the purchase confirmation and by email (Creem); if you lose it, look it up in the Creem customer portal.",
    "Osveži": "Refresh",
    "Podešavanja (setup)": "Setup",
    "Profili dece": "Child profiles",
    "Svako dete ima svoju memoriju i poslednje razgovore. Aktivan profil se menja odmah — robot koristi memoriju izabranog deteta. Core podržava 1 profil; Pro (Family) do 4.":
        "Each child has their own memory and recent conversations. The active profile takes effect immediately — the robot uses the selected child's memory. Core supports 1 profile; Pro (Family) up to 4.",
    "Core podržava 1 profil. Za više dece (do 4) aktiviraj Remi OS Pro licencu.":
        "Core supports 1 profile. Activate a Remi OS Pro license to add up to 4 children.",
    "Ime deteta": "Child's name",
    "Uzrast (opciono)": "Age (optional)",
    "Dodaj profil": "Add profile",
    "Remi OS — lokalni mozak za robotskog druga.":
        "Remi OS — a local brain for a robot companion.",

    # ---- sim.html ----
    "Remi OS — Simulator robota": "Remi OS — Robot simulator",
    "— Simulator robota": "— Robot simulator",
    "Računar ili telefon kao robot: isti WebSocket protokol kao ESP32 (audio 16 kHz PCM). Sve ostaje na tvom računaru.":
        "A computer or phone as a robot: the same WebSocket protocol as ESP32 (16 kHz PCM audio). Everything stays on your computer.",
    "nije povezan": "not connected",
    "token iz wizard-a": "token from the wizard",
    "Poveži": "Connect",
    "Upiši token i poveži se.": "Enter the token and connect.",
    "Token se čita iz linka (": "The token is read from the link (",
    ") ili se upiše ručno; pamti se u ovom browseru.":
        ") or entered manually; it is saved in this browser.",
    "Razgovor": "Conversation",
    "Napiši poruku Remiju…": "Write a message to Remi…",
    "Pošalji": "Send",
    "Drži i govori": "Hold and speak",
    "Mikrofon radi na": "The microphone works on",
    "(localhost) ili preko HTTPS-a; preko običnog LAN http-a browser blokira mikrofon, pa tada koristi tekst.":
        "(localhost) or over HTTPS; over plain LAN http the browser blocks the microphone, so use text instead.",
    "Istu stranicu možeš otvoriti i na telefonu (ista Wi-Fi):":
        "You can also open the same page on a phone (same Wi-Fi):",
    "http://&lt;IP-računara&gt;:8770/sim?token=...":
        "http://&lt;computer-IP&gt;:8770/sim?token=...",
    ". Dodaj na početni ekran da liči na aplikaciju.":
        ". Add it to the home screen to make it feel like an app.",
}

# JS literali: tacan sadrzaj stringa (bez navodnika) -> prevod.
JS_EN: dict[str, str] = {
    # ---- app.js ----
    "Zahtev je trajao previše (timeout).": "The request took too long (timeout).",
    "Korak ": "Step ",
    " od ": " of ",
    "Počni →": "Start →",
    "Dalje →": "Next →",
    "Završi podešavanje ✓": "Finish setup ✓",
    " jezgara": " cores",
    "Sistem": "System",
    "Procesor": "Processor",
    "Memorija (RAM)": "Memory (RAM)",
    "Grafička kartica": "Graphics card",
    "nepoznato": "unknown",
    "spremno": "ready",
    "dostupan": "available",
    "nije detektovana (radi na procesoru)": "not detected (running on the CPU)",
    "Katalog modela je prazan.": "The model catalogue is empty.",
    "Preporučeno": "Recommended",
    "Preuzeto": "Downloaded",
    "Malo RAM-a": "Low RAM",
    "Servis radi: ": "Service is running: ",
    "Servis nije dostupan": "Service is not available",
    "Izaberite model.": "Choose a model.",
    "Upišite naziv modela za ": "Enter a model name for ",
    "Base URL mora počinjati sa http:// ili https://":
        "Base URL must start with http:// or https://",
    "Upišite naziv modela.": "Enter a model name.",
    "Nepoznat backend.": "Unknown backend.",
    "Preuzimanje…": "Downloading…",
    " — Greška: ": " — Error: ",
    "Model je preuzet.": "Model downloaded.",
    "Greška: ": "Error: ",
    "Pokreni mozak": "Start the brain",
    "Pokrećem model… može potrajati i do 2 minuta.":
        "Starting the model… this can take up to 2 minutes.",
    "Mozak radi: ": "Brain running: ",
    "Mozak nije pokrenut: ": "Brain not started: ",
    "nepoznata greška": "unknown error",
    "Model nije izabran.": "No model selected.",
    "← Vrati se na izbor modela": "← Back to model selection",
    "Izabran je ": "Selected: ",
    "Wake reč: ": "Wake word: ",
    " · glas: ": " · voice: ",
    "glas je preuzet": "voice downloaded",
    "glas nije preuzet": "voice not downloaded",
    "Preuzmi glas": "Download voice",
    "Jezik robota je sačuvan: ": "Robot language saved: ",
    "Zdravo! Kako se zoveš?": "Zdravo! Kako se zoveš?",
    "Preuzimanje traje u zavisnosti od brzine interneta; može se nastaviti ako se prekine.":
        "The download time depends on your internet speed; it can resume if interrupted.",
    "Preuzmi model (": "Download model (",
    "Otkaži preuzimanje": "Cancel download",
    "Model je već preuzet: ": "Model already downloaded: ",
    "Spoljni (remote) server": "External (remote) server",
    "Adresa: ": "Address: ",
    "Proveri vezu sa mozgom": "Check the brain connection",
    "nije dostupan (proveri glas u voices/piper)":
        "not available (check the voice in voices/piper)",
    "nije dostupan": "not available",
    "espeak-ng: dostupan (rezerva)": "espeak-ng: available (fallback)",
    "STT model je spreman (faster-whisper: ": "STT model is ready (faster-whisper: ",
    "Preuzimam STT model…": "Downloading the STT model…",
    " Može potrajati par minuta.": " This can take a few minutes.",
    "Preuzimam…": "Downloading…",
    "Pokušaj ponovo": "Try again",
    "Model nije preuzet — bez njega prvo prepoznavanje govora traži internet.":
        "Model not downloaded — without it, the first speech recognition needs the internet.",
    "Pripremi prepoznavanje govora": "Prepare speech recognition",
    "bilo koji": "any",
    " (u pripremi)": " (planned)",
    "Prikaži": "Show",
    "Sakrij": "Hide",
    "QR kod za uparivanje robota (otvara Remi-Setup portal)":
        "QR code for robot pairing (opens the Remi-Setup portal)",
    "Remi OS je spreman! 🎉": "Remi OS is ready! 🎉",
    "Robot se sada može povezati na Remi OS preko Wi-Fi mreže.":
        "The robot can now connect to Remi OS over Wi-Fi.",
    "1) Uključi robota i (ako je nov) poveži telefon na Remi-Setup (šifra remi1234). ":
        "1) Turn the robot on and (if it is new) connect your phone to Remi-Setup (password remi1234). ",
    "2) Skeniraj QR iz koraka 5 ili upiši podatke. 3) Reci: „{wake}!“":
        "2) Scan the QR in step 5 or enter the details manually. 3) Say: “{wake}!”",
    "Otvori roditeljski panel →": "Open the parent panel →",
    "Podešavanje je završeno.": "Setup is complete.",
    "Potvrdite saglasnost roditelja/staratelja da nastavite.":
        "Confirm the parent/guardian consent to continue.",
    "Razmišljam…": "Thinking…",
    "Greška": "Error",
    "Glas je sačuvan.": "Voice saved.",
    "Sinteza…": "Synthesizing…",
    "Zvuk pušten.": "Sound played.",
    "Glas nije proizveo zvuk.": "The voice produced no sound.",
    "Kopirano u clipboard.": "Copied to clipboard.",
    "Kopiranje nije uspelo (izaberi tekst i kopiraj ručno).":
        "Copy failed (select the text and copy it manually).",
    "Novi token je napravljen (stari više ne važi).":
        "New token created (the old one is no longer valid).",
    "Robot je sačuvan: ": "Robot saved: ",
    "Ne mogu da učitam stanje Remi OS-a: ": "Cannot load Remi OS state: ",

    # ---- panel.js ----
    " · ključ: ": " · key: ",
    " · uređaj: ": " · device: ",
    " · važi do ": " · valid until ",
    "Promeni ključ": "Change key",
    "Aktiviraj": "Activate",
    "Ne mogu da pročitam licencu: ": "Cannot read the license: ",
    "Unesi licencni ključ.": "Enter a license key.",
    "Pro licenca je aktivirana. Hvala!": "Pro license activated. Thank you!",
    "Aktivacija nije uspela: ": "Activation failed: ",
    "Licenca je proverena (aktivna).": "License checked (active).",
    "Licenca nije aktivna.": "License is not active.",
    "Provera nije uspela: ": "Check failed: ",
    "Ovaj uređaj je deaktiviran. Ključ možeš aktivirati na drugom uređaju.":
        "This device was deactivated. You can activate the key on another device.",
    "Deaktivacija nije uspela: ": "Deactivation failed: ",
    "bez limita": "no limit",
    "Iskorišćeno ": "Used ",
    "% dnevnog limita (": "% of the daily limit (",
    " min).": " min).",
    "Dnevni limit nije podešen.": "No daily limit set.",
    "Dnevni limit je dostignut — robot je „umoran“ do sutra.":
        "Daily limit reached — the robot is “tired” until tomorrow.",
    "Tiho vreme je aktivno — robot ne odgovara u ovom periodu.":
        "Quiet hours are active — the robot does not answer during this period.",
    "Danas još nema zabeleženih razgovora.": "No conversations recorded today yet.",
    "Dete: ": "Child: ",
    "Povezanih robota: ": "Connected robots: ",
    "Trenutno nema povezanih robota.": "No robots connected right now.",
    "Pristup panelu sa telefona traži token iz QR koda (Remi OS wizard → Poveži robota → panel na telefonu).":
        "Accessing the panel from a phone requires the token from the QR code (Remi OS wizard → Connect the robot → phone panel).",
    "Ne mogu da osvežim podatke: ": "Cannot refresh data: ",
    "Limit mora biti između 0 i 1440 minuta.":
        "The limit must be between 0 and 1440 minutes.",
    "Profila: ": "Profiles: ",
    "Pro licenca je aktivna": "Pro license active",
    "Core (1 profil)": "Core (1 profile)",
    "Core podržava 1 profil. Za više dece (do 4) aktiviraj Remi OS Pro licencu.":
        "Core supports 1 profile. Activate a Remi OS Pro license to add up to 4 children.",
    "Aktivan": "Active",
    "Koristi": "Use",
    "Sačuvaj": "Save",
    "Obriši": "Delete",
    "Ime deteta": "Child's name",
    "Ime": "Name",
    "Uzrast": "Age",
    "Profil je izabran.": "Profile selected.",
    "Profil je sačuvan.": "Profile saved.",
    "Profil je obrisan.": "Profile deleted.",
    "Profil je dodat.": "Profile added.",
    "Unesi ime deteta.": "Enter the child's name.",
    "Obrisati profil „": "Delete profile “",
    "“? Memorija i razgovori ovog deteta biće uklonjeni.":
        "”? This child's memory and conversations will be removed.",
    "Čuvam…": "Saving…",
    "Sačuvano.": "Saved.",
    "Podešavanja su na računaru": "Setup is on the computer",

    # ---- sim.js ----
    "pokret: ": "move: ",
    "Upiši token i poveži se.": "Enter the token and connect.",
    "Povezivanje…": "Connecting…",
    "Povezivanje na ": "Connecting to ",
    "Povezan": "Connected",
    "Povezan na Remi OS.": "Connected to Remi OS.",
    "Pogrešan token": "Wrong token",
    "Pogrešan token — proveri token iz wizard-a (korak 5).":
        "Wrong token — check the token from the wizard (step 5).",
    "Nije povezan": "Not connected",
    "Veza je zatvorena.": "The connection is closed.",
    "nije povezan": "not connected",
    "Greška u vezi": "Connection error",
    "Prvo se poveži (dugme „Poveži“).": "Connect first (the “Connect” button).",
    "Prvo se poveži.": "Connect first.",
    "Mikrofon nije dostupan u ovom browseru/kontekstu (treba http://127.0.0.1 ili HTTPS).":
        "The microphone is not available in this browser/context (needs http://127.0.0.1 or HTTPS).",
    "AudioContext nije dostupan": "AudioContext is not available",
    "Snimam… (klikni za kraj)": "Recording… (click to stop)",
    "Snimam — reci pitanje (bez wake reči), pa klikni ponovo da pošalješ.":
        "Recording — say your question (no wake word), then click again to send.",
    "Snimanje…": "Recording…",
    "Mikrofon nije dozvoljen: ": "Microphone not allowed: ",
    "Drži i govori": "Hold and speak",
    "Snimak poslat Remiju.": "Recording sent to Remi.",
}


# ---------------------------------------------------------------------------
# Obrada HTML / JS
# ---------------------------------------------------------------------------
_TAG_RE = re.compile(r"(<[^>]+>)")
_ATTR_RE = re.compile(r'(\b(?:' + "|".join(TRANSLATABLE_ATTRS) + r')=")([^"]*)(")')
_STRING_RE = re.compile(r"""(['"])((?:\\.|(?!\1).)*)\1""")


def _normalize(text: str) -> str:
    return " ".join(text.split())


def _escape_like(original: str) -> str:
    return original.replace("\\", "\\\\").replace('"', '\\"')


def localize_html(source: str, name: str) -> str:
    parts = _TAG_RE.split(source)
    out: list[str] = []
    in_raw = 0  # unutar <style>/<script> ne diramo tekst
    for part in parts:
        if not part:
            continue
        if part.startswith("<"):
            tag = part
            lower = tag.lower()
            if lower.startswith("<style") or lower.startswith("<script"):
                in_raw += 1
            elif lower.startswith("</style") or lower.startswith("</script"):
                in_raw = max(0, in_raw - 1)
            if lower.startswith("<html"):
                tag = re.sub(r'lang="[^"]*"', 'lang="en"', tag)
            if lower.startswith("<script"):
                tag = re.sub(
                    r'src="/static/([A-Za-z0-9_.-]+)\.js"',
                    lambda m: f'src="/static/{m.group(1)}.en.js"',
                    tag,
                )

            def _attr(m: re.Match) -> str:
                value = m.group(2)
                translated = HTML_EN.get(_normalize(value))
                if translated is None:
                    return m.group(0)
                return m.group(1) + translated + m.group(3)

            tag = _ATTR_RE.sub(_attr, tag)
            out.append(tag)
            continue
        if in_raw:
            out.append(part)
            continue
        stripped = part.strip()
        if not stripped:
            out.append(part)
            continue
        translated = HTML_EN.get(_normalize(stripped))
        if translated is None:
            out.append(part)
            continue
        lead = part[: len(part) - len(part.lstrip())]
        trail = part[len(part.rstrip()):]
        out.append(lead + translated + trail)
    return "".join(out)


def localize_js(source: str, name: str) -> str:
    def repl(m: re.Match) -> str:
        quote, value = m.group(1), m.group(2)
        translated = JS_EN.get(value)
        if translated is None:
            return m.group(0)
        escaped = translated.replace("\\", "\\\\").replace(quote, "\\" + quote)
        return quote + escaped + quote

    return _STRING_RE.sub(repl, source)


def generate() -> dict[Path, str]:
    outputs: dict[Path, str] = {}
    for name in HTML_FILES:
        src = (STATIC / name).read_text(encoding="utf-8")
        outputs[STATIC / (name[:-5] + ".en.html")] = localize_html(src, name)
    for name in JS_FILES:
        src = (STATIC / name).read_text(encoding="utf-8")
        outputs[STATIC / (name[:-3] + ".en.js")] = localize_js(src, name)
    return outputs


def _untranslated(source: str, kind: str) -> list[str]:
    """Lista ocigledno neprevedenih stringova (za dijagnostiku)."""
    found: list[str] = []
    if kind == "js":
        for m in _STRING_RE.finditer(source):
            value = m.group(2)
            if value in JS_EN:
                continue
            if re.search(r"[čćšđžČĆŠĐŽ]", value) or re.search(
                r"\b(nije|nema|Greška|Kopiraj|Sačuvaj|Prikaži|Sakrij|Upiši|Pošalji|Preuzmi|Potvrdi|Izaberi)\b",
                value,
            ):
                found.append(value)
    else:
        parts = _TAG_RE.split(source)
        in_raw = 0
        for part in parts:
            if not part:
                continue
            if part.startswith("<"):
                lower = part.lower()
                if lower.startswith("<style") or lower.startswith("<script"):
                    in_raw += 1
                elif lower.startswith("</style") or lower.startswith("</script"):
                    in_raw = max(0, in_raw - 1)
                continue
            if in_raw:
                continue
            norm = _normalize(part)
            if not norm or norm in HTML_EN:
                continue
            if re.search(r"[čćšđžČĆŠĐŽ]", norm) or re.search(
                r"\b(nije|nema|Greška|Kopiraj|Sačuvaj|Prikaži|Sakrij|Upiši|Pošalji|Preuzmi|Potvrdi|Izaberi|Korak|Danas)\b",
                norm,
            ):
                found.append(norm)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generisi engleske UI fajlove.")
    parser.add_argument("--check", action="store_true", help="samo proveri da li su *.en.* u sinhronizaciji")
    args = parser.parse_args(argv)

    outputs = generate()
    changed = 0
    for path, text in outputs.items():
        if args.check:
            current = path.read_text(encoding="utf-8") if path.exists() else None
            if current != text:
                print(f"[FAIL] {path.name} nije u sinhronizaciji (pokreni scripts/build_ui_en.py)")
                changed += 1
        else:
            path.write_text(text, encoding="utf-8")
            print(f"[OK] {path.name}")
    if args.check:
        if changed == 0:
            print("EN UI fajlovi su u sinhronizaciji.")
        return 1 if changed else 0

    # Dijagnostika: sta iz izvora nije prevedeno (nije greska, ali pomaze)
    misses: list[str] = []
    for name in HTML_FILES:
        misses += [f"{name}: {x}" for x in _untranslated((STATIC / name).read_text(encoding="utf-8"), "html")]
    for name in JS_FILES:
        misses += [f"{name}: {x}" for x in _untranslated((STATIC / name).read_text(encoding="utf-8"), "js")]
    if misses:
        print("\nNeprevedeni kandidati (proveri rucno):")
        for item in sorted(set(misses)):
            print("  -", item)
    return 0


if __name__ == "__main__":
    sys.exit(main())
