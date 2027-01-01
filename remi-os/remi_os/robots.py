"""Katalog robota i nacina povezivanja (profili za setup wizard).

Svaki profil opisuje jednu vrstu robota/uredjaja i korake za povezivanje. Koraci
mogu da sadrze placeholdere ``{api_base}``, ``{ws_url}``, ``{token}``,
``{host}``, ``{port}``, ``{model}`` koje wizard popunjava iz pairing podataka.

Ovo je podatak, ne kod: novi robot = novi unos ovde (eventualno novi adapter u
serveru). Vidi docs/PLATFORMS.md i docs/PROTOCOL.md.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .i18n import current_language

STATUS_SUPPORTED = "supported"
STATUS_PLANNED = "planned"


@dataclass(frozen=True)
class RobotProfile:
    id: str
    name: str
    description: str
    status: str = STATUS_SUPPORTED
    protocol: str = ""
    steps: tuple[str, ...] = ()
    notes: str = ""

    @property
    def supported(self) -> bool:
        return self.status == STATUS_SUPPORTED

    def as_dict(self, lang: str | None = None) -> dict[str, Any]:
        d = asdict(self)
        d["steps"] = list(self.steps)
        d["supported"] = self.supported
        chosen = (lang or current_language()).lower()
        if chosen.startswith("en"):
            en = _PROFILES_EN.get(self.id)
            if en:
                d.update(en)
        return d


ROBOT_PROFILES: list[RobotProfile] = [
    RobotProfile(
        id="remi-esp32",
        name="Remi robot (ESP32-S3, naš firmware)",
        description=("Waveshare ESP32-S3 1.85C-BOX sa Remi firmware-om (v4). Najlakše: flešuj "
                     "firmware jednim klikom iz Chrome/Edge browsera, pa upari QR-om."),
        status=STATUS_SUPPORTED,
        protocol="Remi WebSocket (/ws) + QR",
        steps=(
            "Flešuj Remi firmware: otvori stranicu za flešovanje na računaru (Chrome/Edge, USB kabl) "
            "i pritisni „Install“ — factory build je već bez Wi-Fi/server podataka.",
            "Uključi robota. Ako nema Wi-Fi, diže mrežu Remi-Setup (šifra remi1234).",
            "Telefonom se poveži na Remi-Setup i skeniraj QR iz ovog koraka — otvara se robot portal "
            "sa već upisanim host/port/token.",
            "U portalu izaberi Wi-Fi mrežu i pritisni „Sačuvaj i poveži“. Robot se restartuje i "
            "povezuje na Remi OS (ws://{host}:{port}/ws).",
        ),
        notes="Ako robot već ima naš firmware, preskoči flešovanje. WAKE reč: „{wake_word}“.",
    ),
    RobotProfile(
        id="esp32-diy",
        name="DIY ESP32-S3 robot (naš firmware)",
        description=("Bilo koji ESP32-S3 na koji flešuješ Remi firmware (pinovi u firmware/src/pins.h). "
                     "Portal i uparivanje su isti kao za Remi."),
        status=STATUS_SUPPORTED,
        protocol="Remi WebSocket (/ws) + QR",
        steps=(
            "Podesi pinove svog hardvera u firmware/src/pins.h i build-uj: pio run -e remi185_factory -t upload "
            "(ili pio run -t upload uz sopstvene build flag-ove).",
            "Uključi robota: bez Wi-Fi diže Remi-Setup (šifra remi1234).",
            "Telefonom na Remi-Setup skeniraj QR iz ovog koraka ili ručno upiši host/port/token.",
            "Izaberi Wi-Fi i sačuvaj — robot se povezuje na ws://{host}:{port}/ws.",
        ),
        notes="Za gotove ekrane/audio module treba odgovarajući drajver u firmware-u; mi održavamo 1.85C-BOX.",
    ),
    RobotProfile(
        id="openai-compatible",
        name="Gotov robot / firmware sa OpenAI API-jem",
        description=("StackChan, razni ESP32 AI chatbot firmware-i i svaki robot koji u podešavanjima "
                     "traži „OpenAI Base URL“ i API key. Nema našeg firmware-a — koristi se /v1 proxy."),
        status=STATUS_SUPPORTED,
        protocol="OpenAI API (/v1) + token",
        steps=(
            "U aplikaciji/podešavanjima robota potraži polje „OpenAI Base URL“ (ili API Base).",
            "Upiši Base URL: {api_base}",
            "Upiši API key / token: {token}",
            "Za model upiši bilo koji naziv (npr. {model}) — proxy uvek koristi model izabran u Remi OS-u.",
            "Ako robot koristi i OpenAI Audio API (Whisper/TTS), uključi ga — radi na /v1/audio/transcriptions "
            "i /v1/audio/speech sa istim tokenom (lokalni faster-whisper i Piper).",
        ),
        notes=("Na /v1 važi sirov model: naša persona, pravila i roditeljski režim se ne primenjuju. "
               "Podržani su i /v1/audio/transcriptions (json/text) i /v1/audio/speech (wav/pcm/mp3) — "
               "za firmware-e koji zovu OpenAI Whisper/TTS umesto WS protokola. "
               "Ako robot traži sopstveni protokol (npr. Xiaozhi WS/MQTT), potreban je adapter — još nije podržan."),
    ),
    RobotProfile(
        id="raspberry-pi",
        name="Raspberry Pi kao Remi OS mozak",
        description=("Remi OS se instalira direktno na Raspberry Pi (isti Wi-Fi); Pi je mozak za "
                     "robota ili za drugi računar/telefon."),
        status=STATUS_SUPPORTED,
        protocol="Remi WebSocket (/ws) + OpenAI /v1",
        steps=(
            "Na Pi-ju (u repou remi-os) pokreni: bash installer/linux-rpi/install.sh",
            "Na Pi-ju otvori http://127.0.0.1:8770/setup i prođi wizard (izbor modela prema RAM-u Pi-ja).",
            "Robot poveži na ws://{host}:{port}/ws sa tokenom, ili u OpenAI-kompatibilni robot upiši {api_base}.",
            "Za rad bez prijave: loginctl enable-linger $USER",
        ),
        notes="RPi 4/5 sa 4+ GB RAM: koristi qwen3-1.7b-q4 ili 4B (sporije na CPU). Lokalni mic/zvučnik na Pi-ju je u pripremi.",
    ),
    RobotProfile(
        id="pc-audio",
        name="Računar kao robot (mikrofon + zvučnik u browseru)",
        description=("Bez robota: otvori simulator u browseru na računaru — mikrofon računara je ulaz, "
                     "zvučnik izlaz, a lice prati stanje/emocije. Isti WS protokol i pravila kao robot."),
        status=STATUS_SUPPORTED,
        protocol="Simulator /sim (PWA, Remi WebSocket + PCM)",
        steps=(
            "Otvori simulator u browseru na ovom računaru: {sim_url}",
            "Sačekaj da piše „Povezan“ (stranica se sama povezuje na ws://{host}:{port}/ws tokenom iz linka).",
            "Kucaj poruku i pritisni „Pošalji“, ili pritisni „Drži i govori“ (mikrofon) — browser šalje "
            "16 kHz PCM i pušta Remijev odgovor.",
            "Mikrofon u browseru radi na http://127.0.0.1 (localhost); preko LAN-a/telefona traži HTTPS.",
        ),
        notes=("Simulator je obična web stranica (/sim) — radi u Chrome/Edge/Firefox; odgovor stiže kao "
               "isti audio tok kao na robotu. Roditeljski limiti i tiho vreme važe i ovde."),
    ),
    RobotProfile(
        id="phone-pwa",
        name="Telefon/tablet kao lice robota (PWA)",
        description=("Telefon u browseru (i na iPhone-u preko Safari-ja) kao ekran/lice robota: simulator "
                     "otvoren sa telefona na istoj Wi-Fi mreži; tekstualni unos radi odmah."),
        status=STATUS_SUPPORTED,
        protocol="PWA /sim (WS + tekst; mikrofon traži HTTPS)",
        steps=(
            "Na telefonu (ista Wi-Fi mreža) otvori: {sim_url}",
            "Dodaj na početni ekran (Share → Add to Home Screen) — token se pamti u browseru.",
            "Kucaj poruku i pritisni „Pošalji“ — odgovor stiže kao tekst (i audio ako je glas podešen).",
            "Mikrofon na telefonu preko običnog http:// LAN-a browser blokira (traži HTTPS); za glas "
            "koristi Remi robota ili računar (profil „Računar kao robot“).",
        ),
        notes=("Telefon kao „lice“ pokazuje stanje (idle/listening/thinking/speaking) i emocije; "
               "upravljanje roditeljskim panelom je na /companion (token)."),
    ),
    RobotProfile(
        id="xiaozhi",
        name="Xiaozhi / slični specifični firmware",
        description="Adapter za xiaozhi-esp32 (WebSocket/MQTT) i slične kineske firmware-e.",
        status=STATUS_PLANNED,
        protocol="Xiaozhi adapter (u pripremi)",
        steps=("U pripremi. Za sada radi ako robot podržava OpenAI Base URL (profil „Gotov robot“).",),
    ),
]

ROBOT_PROFILES_BY_ID: dict[str, RobotProfile] = {p.id: p for p in ROBOT_PROFILES}

# Engleski prevodi profila (kratki opis, koraci, napomene). Srpski ostaje u ROBOT_PROFILES.
_PROFILES_EN: dict[str, dict[str, Any]] = {
    "remi-esp32": {
        "name": "Remi robot (ESP32-S3, our firmware)",
        "description": ("Waveshare ESP32-S3 1.85C-BOX with Remi firmware (v4). Easiest: flash the "
                        "firmware with one click in Chrome/Edge, then pair with the QR code."),
        "protocol": "Remi WebSocket (/ws) + QR",
        "steps": [
            "Flash the Remi firmware: open the flashing page on your computer (Chrome/Edge, USB cable) "
            "and press “Install” — the factory build already has no Wi-Fi/server details.",
            "Turn the robot on. With no Wi-Fi it starts the Remi-Setup network (password remi1234).",
            "Connect your phone to Remi-Setup and scan the QR from this step — the robot portal opens "
            "with host/port/token already filled in.",
            "In the portal choose the Wi-Fi network and press “Save and connect”. The robot restarts and "
            "connects to Remi OS (ws://{host}:{port}/ws).",
        ],
        "notes": "If the robot already has our firmware, skip flashing. WAKE word: “{wake_word}”.",
    },
    "esp32-diy": {
        "name": "DIY ESP32-S3 robot (our firmware)",
        "description": ("Any ESP32-S3 you flash the Remi firmware onto (pins in firmware/src/pins.h). "
                        "The portal and pairing are the same as for Remi."),
        "protocol": "Remi WebSocket (/ws) + QR",
        "steps": [
            "Set your hardware pins in firmware/src/pins.h and build: pio run -e remi185_factory -t upload "
            "(or pio run -t upload with your own build flags).",
            "Turn the robot on: with no Wi-Fi it starts Remi-Setup (password remi1234).",
            "On your phone, connect to Remi-Setup and scan the QR from this step or enter host/port/token manually.",
            "Choose Wi-Fi and save — the robot connects to ws://{host}:{port}/ws.",
        ],
        "notes": "Ready-made screens/audio modules need the matching driver in the firmware; we maintain the 1.85C-BOX.",
    },
    "openai-compatible": {
        "name": "Ready-made robot / firmware with an OpenAI API",
        "description": ("StackChan, various ESP32 AI chatbot firmwares and any robot whose settings "
                        "ask for an “OpenAI Base URL” and API key. No firmware of ours — the /v1 proxy is used."),
        "protocol": "OpenAI API (/v1) + token",
        "steps": [
            "In the robot's app/settings look for the “OpenAI Base URL” (or API Base) field.",
            "Enter the Base URL: {api_base}",
            "Enter the API key / token: {token}",
            "For the model enter any name (e.g. {model}) — the proxy always uses the model selected in Remi OS.",
            "If the robot also uses the OpenAI Audio API (Whisper/TTS), enable it — it works on /v1/audio/transcriptions "
            "and /v1/audio/speech with the same token (local faster-whisper and Piper).",
        ],
        "notes": ("On /v1 the raw model applies: our persona, rules and parental mode do not apply. "
                  "Also supported are /v1/audio/transcriptions (json/text) and /v1/audio/speech (wav/pcm/mp3) — "
                  "for firmwares that call OpenAI Whisper/TTS instead of the WS protocol. "
                  "If the robot asks for its own protocol (e.g. Xiaozhi WS/MQTT), an adapter is needed — not supported yet."),
    },
    "raspberry-pi": {
        "name": "Raspberry Pi as the Remi OS brain",
        "description": ("Remi OS installs directly on a Raspberry Pi (same Wi-Fi); the Pi is the brain for "
                        "the robot or for another computer/phone."),
        "protocol": "Remi WebSocket (/ws) + OpenAI /v1",
        "steps": [
            "On the Pi (in the remi-os repo) run: bash installer/linux-rpi/install.sh",
            "On the Pi open http://127.0.0.1:8770/setup and go through the wizard (model choice depends on the Pi's RAM).",
            "Connect the robot to ws://{host}:{port}/ws with the token, or enter {api_base} in an OpenAI-compatible robot.",
            "To run without logging in: loginctl enable-linger $USER",
        ],
        "notes": "RPi 4/5 with 4+ GB RAM: use qwen3-1.7b-q4 or 4B (slower on CPU). A local mic/speaker on the Pi is in development.",
    },
    "pc-audio": {
        "name": "Computer as a robot (browser microphone + speaker)",
        "description": ("No robot: open the simulator in the browser on your computer — the computer microphone is the input, "
                        "the speaker the output, and the face follows state/emotions. Same WS protocol and rules as the robot."),
        "protocol": "Simulator /sim (PWA, Remi WebSocket + PCM)",
        "steps": [
            "Open the simulator in the browser on this computer: {sim_url}",
            "Wait until it says “Connected” (the page connects to ws://{host}:{port}/ws by itself with the token from the link).",
            "Type a message and press “Send”, or press “Hold and speak” (microphone) — the browser sends "
            "16 kHz PCM and plays Remi's answer.",
            "The browser microphone works on http://127.0.0.1 (localhost); over LAN/phone it requires HTTPS.",
        ],
        "notes": ("The simulator is a plain web page (/sim) — it works in Chrome/Edge/Firefox; the answer arrives as the "
                  "same audio stream as on the robot. Parental limits and quiet hours apply here too."),
    },
    "phone-pwa": {
        "name": "Phone/tablet as the robot's face (PWA)",
        "description": ("A phone in the browser (including iPhone via Safari) as the robot's screen/face: the simulator "
                        "opened from a phone on the same Wi-Fi network; text input works right away."),
        "protocol": "PWA /sim (WS + text; microphone requires HTTPS)",
        "steps": [
            "On the phone (same Wi-Fi network) open: {sim_url}",
            "Add to the home screen (Share → Add to Home Screen) — the token is saved in the browser.",
            "Type a message and press “Send” — the answer arrives as text (and audio if a voice is configured).",
            "On a phone over plain http:// LAN the browser blocks the microphone (HTTPS is required); for voice "
            "use the Remi robot or a computer (profile “Computer as a robot”).",
        ],
        "notes": ("The phone as the “face” shows the state (idle/listening/thinking/speaking) and emotions; "
                  "parental panel management is on /companion (token)."),
    },
    "xiaozhi": {
        "name": "Xiaozhi / similar specific firmware",
        "description": "Adapter for xiaozhi-esp32 (WebSocket/MQTT) and similar Chinese firmwares.",
        "protocol": "Xiaozhi adapter (planned)",
        "steps": ["Planned. For now it works if the robot supports an OpenAI Base URL (the “Ready-made robot” profile)."],
        "notes": "",
    },
}

DEFAULT_ROBOT_PROFILE = "remi-esp32"


def get_robot_profile(profile_id: str) -> RobotProfile | None:
    return ROBOT_PROFILES_BY_ID.get((profile_id or "").strip())


def robot_profile_ids() -> list[str]:
    return [p.id for p in ROBOT_PROFILES]


def render_steps(profile: RobotProfile, values: dict[str, Any]) -> list[str]:
    """Zameni {placeholder} u koracima (nepoznati placeholder ostaje kakav jeste)."""
    out: list[str] = []
    for step in profile.steps:
        try:
            out.append(step.format(**values))
        except (KeyError, IndexError, ValueError):
            out.append(step)
    return out
