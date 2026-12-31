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

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["steps"] = list(self.steps)
        d["supported"] = self.supported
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
        notes="Ako robot već ima naš firmware, preskoči flešovanje. WAKE reč: „Hej Remi“.",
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
