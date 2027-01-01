"""Jezik robota (sr/en/es): wake reč, fraze, persona, memorija i podrazumevani glas.

Ovo je odvojeno od ``config.language`` (jezik UI-a). Robot može da govori srpski,
engleski ili španski nezavisno od jezika wizard-a/panela. ``config.robot.language``
bira jezik; promena kroz wizard automatski sinhronizuje ``stt.language`` i
``tts.voice`` na podrazumevane vrednosti za taj jezik.
"""

from __future__ import annotations

from typing import Any

DEFAULT_ROBOT_LANGUAGE = "en"
ROBOT_LANGUAGES = ("sr", "en", "es", "de", "fr")

# ---------------------------------------------------------------------------
# Podaci po jeziku
# ---------------------------------------------------------------------------
_LANGUAGES: dict[str, dict[str, Any]] = {
    "sr": {
        "label": "Srpski",
        "voice": "sr_RS-serbski_institut-medium",
        "espeak_voice": "sr",
        "persona_filename": "remi.md",
        "wake_word": "Hej Remi",
        "wake_prefixes": ("hej", "ej", "e", "alo", "halo"),
        "wake_greetings": ("hej", "ej", "e", "hej hej", "ej ej"),
        "ack_texts": ["Hmm\u2026", "Aha, da vidimo\u2026", "Hmm, razmi\u0161ljam\u2026"],
        "wake_greeting": "Hej! Tu sam!",
        "block_texts": {
            "limit": "Uf, dosta za danas! Remi je umoran i ide da spava. Vidimo se sutra!",
            "bedtime": "Kasno je! Remi ide da spava. Laku noc!",
        },
        "test_question": "Zdravo! Kako se zoveš?",
        "test_llm_prompt": "Zdravo! Predstavi se u jednoj kratkoj recenici.",
        "test_tts_text": "Zdravo! Ja sam Remi, tvoj robotski drug.",
        "test_chat_system": "Ti si Remi, mali robotski drug za decu. Odgovori kratko, na srpskom.",
        "fallback_persona": "Ti si Remi, mali robotski drug za decu. Govoriš toplo, kratko i na srpskom.",
        "memory": {
            "name": "Detetovo ime je {v}.",
            "age": "Detetov uzrast: {v}.",
            "likes": "Dete voli: {v}.",
            "facts": "Zapamceno (koristi prirodno, ne nabrajaj): {v}.",
            "last_story": "Poslednja prica (za 'nastavi pricu'): {v}.",
            "heading": "Lokalna memorija o detetu (samo za tebe; nemoj je nabrajati naglas):",
        },
        "memory_child_label": "Dete",
        "memory_robot_label": "Robot",
        "memory_extract_prompt": (
            "Ti si pomoćnik koji beleži činjenice o detetu iz razgovora sa robotom Remijem.\n"
            "Pročitaj pitanje deteta i odgovor robota i vrati SAMO JSON (bez teksta okolo):\n"
            '{"child_name": "...", "age": "...", "interests": ["..."], "facts": ["..."], "last_story": "..."}\n'
            "Pravila:\n"
            "- child_name i age samo ako ih je dete jasno reklo.\n"
            "- interests = šta dete voli (dinosaurs, fudbal, likovi iz crtanih...).\n"
            "- facts = trajne činjenice o detetu (brat/sestra, kućni ljubimac, škola, omiljeni crtani...).\n"
            '- last_story = kratak opis priče ako je robot ispričao priču (za kasnije "nastavi priču").\n'
            "- Izostavi NEIZVESNA ili prazna polja. Ne nagađaj."
        ),
    },
    "en": {
        "label": "English",
        "voice": "en_US-amy-medium",
        "espeak_voice": "en",
        "persona_filename": "remi.en.md",
        "wake_word": "Hey Remi",
        "wake_prefixes": ("hey", "hi", "hello", "ok", "okay", "yo"),
        "wake_greetings": ("hey", "hi", "hello", "hey hey", "hi hi", "hello hello"),
        "ack_texts": ["Hmm\u2026", "Aha, let's see\u2026", "Hmm, thinking\u2026"],
        "wake_greeting": "Hey! I'm here!",
        "block_texts": {
            "limit": "Phew, that's enough for today! Remi is tired and going to sleep. See you tomorrow!",
            "bedtime": "It's late! Remi is going to sleep. Good night!",
        },
        "test_question": "Hello! What's your name?",
        "test_llm_prompt": "Hello! Introduce yourself in one short sentence.",
        "test_tts_text": "Hello! I am Remi, your robot friend.",
        "test_chat_system": "You are Remi, a little robot friend for children. Answer briefly, in English.",
        "fallback_persona": "You are Remi, a little robot friend for children. Speak warmly, briefly and in English.",
        "memory": {
            "name": "The child's name is {v}.",
            "age": "The child's age: {v}.",
            "likes": "The child likes: {v}.",
            "facts": "Remembered (use naturally, do not list): {v}.",
            "last_story": "Last story (for \u201ccontinue the story\u201d): {v}.",
            "heading": "Local memory about the child (for you only; do not say it out loud):",
        },
        "memory_child_label": "Child",
        "memory_robot_label": "Robot",
        "memory_extract_prompt": (
            "You are an assistant that records facts about a child from a conversation with the robot Remi.\n"
            "Read the child's question and the robot's answer and return ONLY JSON (no text around it):\n"
            '{"child_name": "...", "age": "...", "interests": ["..."], "facts": ["..."], "last_story": "..."}\n'
            "Rules:\n"
            "- child_name and age only if the child clearly said them.\n"
            "- interests = what the child likes (dinosaurs, football, cartoon characters...).\n"
            "- facts = lasting facts about the child (brother/sister, pet, school, favourite cartoon...).\n"
            "- last_story = a short description of the story if the robot told a story (for \u201ccontinue the story\u201d later).\n"
            "- Omit UNCERTAIN or empty fields. Do not guess."
        ),
    },
    "es": {
        "label": "Espa\u00f1ol",
        "voice": "es_ES-davefx-medium",
        "espeak_voice": "es",
        "persona_filename": "remi.es.md",
        "wake_word": "Hola Remi",
        "wake_prefixes": ("hola", "oye", "ey", "eh", "buenas"),
        "wake_greetings": ("hola", "oye", "ey", "hola hola", "oye oye", "buenas"),
        "ack_texts": ["Mmm\u2026", "A ver, veamos\u2026", "Mmm, pensando\u2026"],
        "wake_greeting": "\u00a1Hola! \u00a1Estoy aqu\u00ed!",
        "block_texts": {
            "limit": "\u00a1Uf, ya basta por hoy! Remi est\u00e1 cansado y se va a dormir. \u00a1Hasta ma\u00f1ana!",
            "bedtime": "\u00a1Es tarde! Remi se va a dormir. \u00a1Buenas noches!",
        },
        "test_question": "\u00a1Hola! \u00bfC\u00f3mo te llamas?",
        "test_llm_prompt": "\u00a1Hola! Pres\u00e9ntate en una frase corta.",
        "test_tts_text": "\u00a1Hola! Soy Remi, tu amigo robot.",
        "test_chat_system": "Eres Remi, un peque\u00f1o amigo robot para ni\u00f1os. Responde brevemente, en espa\u00f1ol.",
        "fallback_persona": "Eres Remi, un peque\u00f1o amigo robot para ni\u00f1os. Habla con calidez, brevemente y en espa\u00f1ol.",
        "memory": {
            "name": "El nombre del ni\u00f1o es {v}.",
            "age": "Edad del ni\u00f1o: {v}.",
            "likes": "Al ni\u00f1o le gusta: {v}.",
            "facts": "Recordado (úsalo con naturalidad, no lo enumeres): {v}.",
            "last_story": "\u00daltimo cuento (para \u00abcontin\u00faa el cuento\u00bb): {v}.",
            "heading": "Memoria local sobre el ni\u00f1o (solo para ti; no la digas en voz alta):",
        },
        "memory_child_label": "Ni\u00f1o",
        "memory_robot_label": "Robot",
        "memory_extract_prompt": (
            "Eres un asistente que anota datos sobre el ni\u00f1o a partir de una conversaci\u00f3n con el robot Remi.\n"
            "Lee la pregunta del ni\u00f1o y la respuesta del robot y devuelve SOLO JSON (sin texto alrededor):\n"
            '{"child_name": "...", "age": "...", "interests": ["..."], "facts": ["..."], "last_story": "..."}\n'
            "Reglas:\n"
            "- child_name y age solo si el ni\u00f1o los ha dicho claramente.\n"
            "- interests = lo que le gusta al ni\u00f1o (dinosaurios, f\u00fatbol, personajes de dibujos...).\n"
            "- facts = datos permanentes sobre el ni\u00f1o (hermano/hermana, mascota, escuela, dibujo favorito...).\n"
            "- last_story = una descripci\u00f3n corta del cuento si el robot cont\u00f3 un cuento (para \u00abcontin\u00faa el cuento\u00bb despu\u00e9s).\n"
            "- Omite los campos INCERTOS o vac\u00edos. No adivines."
        ),
    },
    "de": {
        "label": "Deutsch",
        "voice": "de_DE-thorsten-high",
        "espeak_voice": "de",
        "persona_filename": "remi.de.md",
        "wake_word": "Hallo Remi",
        "wake_prefixes": ("hallo", "hey", "hi", "moin", "servus", "guten tag"),
        "wake_greetings": ("hallo", "hey", "hi", "hallo hallo", "hey hey", "moin", "servus"),
        "ack_texts": ["Hmm\u2026", "Aha, mal sehen\u2026", "Hmm, ich denke nach\u2026"],
        "wake_greeting": "Hallo! Da bin ich!",
        "block_texts": {
            "limit": "Puh, das reicht f\u00fcr heute! Remi ist m\u00fcde und geht schlafen. Bis morgen!",
            "bedtime": "Es ist sp\u00e4t! Remi geht schlafen. Gute Nacht!",
        },
        "test_question": "Hallo! Wie hei\u00dft du?",
        "test_llm_prompt": "Hallo! Stell dich in einem kurzen Satz vor.",
        "test_tts_text": "Hallo! Ich bin Remi, dein Roboterfreund.",
        "test_chat_system": "Du bist Remi, ein kleiner Roboterfreund f\u00fcr Kinder. Antworte kurz auf Deutsch.",
        "fallback_persona": "Du bist Remi, ein kleiner Roboterfreund f\u00fcr Kinder. Sprich warm, kurz und auf Deutsch.",
        "memory": {
            "name": "Das Kind hei\u00dft {v}.",
            "age": "Alter des Kindes: {v}.",
            "likes": "Das Kind mag: {v}.",
            "facts": "Gemerkte Fakten (nutze sie nat\u00fcrlich, z\u00e4hle sie nicht auf): {v}.",
            "last_story": "Letzte Geschichte (f\u00fcr \u201eGeschichte weitererz\u00e4hlen\u201c): {v}.",
            "heading": "Lokales Ged\u00e4chtnis \u00fcber das Kind (nur f\u00fcr dich; sage es nicht laut):",
        },
        "memory_child_label": "Kind",
        "memory_robot_label": "Roboter",
        "memory_extract_prompt": (
            "Du bist ein Assistent, der Fakten \u00fcber ein Kind aus einem Gespr\u00e4ch mit dem Roboter Remi festh\u00e4lt.\n"
            "Lies die Frage des Kindes und die Antwort des Roboters und gib NUR JSON zur\u00fcck (keinen Text drumherum):\n"
            '{"child_name": "...", "age": "...", "interests": ["..."], "facts": ["..."], "last_story": "..."}\n'
            "Regeln:\n"
            "- child_name und age nur, wenn das Kind sie klar gesagt hat.\n"
            "- interests = was das Kind mag (Dinosaurier, Fu\u00dfball, Zeichentrickfiguren...).\n"
            "- facts = dauerhafte Fakten \u00fcber das Kind (Bruder/Schwester, Haustier, Schule, Lieblingszeichentrick...).\n"
            "- last_story = kurze Beschreibung der Geschichte, wenn der Roboter eine Geschichte erz\u00e4hlt hat (f\u00fcr sp\u00e4ter \u201eGeschichte weitererz\u00e4hlen\u201c).\n"
            "- Lass UNSICHERE oder leere Felder weg. Rate nicht."
        ),
    },
    "fr": {
        "label": "Fran\u00e7ais",
        "voice": "fr_FR-siwis-medium",
        "espeak_voice": "fr",
        "persona_filename": "remi.fr.md",
        "wake_word": "Salut R\u00e9mi",
        "wake_prefixes": ("salut", "bonjour", "coucou", "hey", "all\u00f4", "allo"),
        "wake_greetings": ("salut", "bonjour", "coucou", "salut salut", "coucou", "bonjour"),
        "ack_texts": ["Hmm\u2026", "Voyons voir\u2026", "Hmm, je r\u00e9fl\u00e9chis\u2026"],
        "wake_greeting": "Salut ! Je suis l\u00e0 !",
        "block_texts": {
            "limit": "Ouf, \u00e7a suffit pour aujourd'hui ! R\u00e9mi est fatigu\u00e9 et va dormir. \u00c0 demain !",
            "bedtime": "Il est tard ! R\u00e9mi va dormir. Bonne nuit !",
        },
        "test_question": "Bonjour ! Comment tu t'appelles ?",
        "test_llm_prompt": "Bonjour ! Pr\u00e9sente-toi en une phrase courte.",
        "test_tts_text": "Bonjour ! Je suis R\u00e9mi, ton ami robot.",
        "test_chat_system": "Tu es R\u00e9mi, un petit ami robot pour les enfants. R\u00e9ponds bri\u00e8vement en fran\u00e7ais.",
        "fallback_persona": "Tu es R\u00e9mi, un petit ami robot pour les enfants. Parle chaleureusement, bri\u00e8vement et en fran\u00e7ais.",
        "memory": {
            "name": "L'enfant s'appelle {v}.",
            "age": "\u00c2ge de l'enfant : {v}.",
            "likes": "L'enfant aime : {v}.",
            "facts": "M\u00e9moris\u00e9 (utilise-le naturellement, ne les \u00e9num\u00e8re pas) : {v}.",
            "last_story": "Derni\u00e8re histoire (pour \u00ab continue l'histoire \u00bb) : {v}.",
            "heading": "M\u00e9moire locale sur l'enfant (pour toi seulement ; ne la dis pas \u00e0 voix haute) :",
        },
        "memory_child_label": "Enfant",
        "memory_robot_label": "Robot",
        "memory_extract_prompt": (
            "Tu es un assistant qui note des faits sur un enfant \u00e0 partir d'une conversation avec le robot R\u00e9mi.\n"
            "Lis la question de l'enfant et la r\u00e9ponse du robot et renvoie UNIQUEMENT du JSON (sans texte autour) :\n"
            '{"child_name": "...", "age": "...", "interests": ["..."], "facts": ["..."], "last_story": "..."}\n'
            "R\u00e8gles :\n"
            "- child_name et age seulement si l'enfant les a clairement dits.\n"
            "- interests = ce que l'enfant aime (dinosaures, football, personnages de dessins anim\u00e9s...).\n"
            "- facts = faits durables sur l'enfant (fr\u00e8re/s\u0153ur, animal de compagnie, \u00e9cole, dessin anim\u00e9 pr\u00e9f\u00e9r\u00e9...).\n"
            "- last_story = br\u00e8ve description de l'histoire si le robot a racont\u00e9 une histoire (pour \u00ab continue l'histoire \u00bb plus tard).\n"
            "- Omets les champs INCERTAINS ou vides. Ne devine pas."
        ),
    },
}

# Unija wake prefiksa/pozdrava za sve jezike: dete može da pozove robota i na
# drugom jeziku (ili Whisper napiše "Hej" umesto "Hey").
ALL_WAKE_PREFIXES: tuple[str, ...] = tuple(dict.fromkeys(
    p for info in _LANGUAGES.values() for p in info["wake_prefixes"]
))
ALL_WAKE_GREETINGS: set[str] = {
    g for info in _LANGUAGES.values() for g in info["wake_greetings"]
}


def normalize_robot_language(value: object, default: str = DEFAULT_ROBOT_LANGUAGE) -> str:
    text = str(value or "").strip().lower().replace("_", "-")
    if text in ROBOT_LANGUAGES:
        return text
    if text.startswith("sr"):
        return "sr"
    if text.startswith("es"):
        return "es"
    if text.startswith("de"):
        return "de"
    if text.startswith("fr"):
        return "fr"
    if text.startswith("en"):
        return "en"
    return default


def get_robot_language(value: object) -> dict[str, Any]:
    """Podaci za jezik robota (nepoznat/ prazan -> podrazumevani)."""
    lang = normalize_robot_language(value)
    info = dict(_LANGUAGES[lang])
    info["language"] = lang
    return info


def voice_for_language(value: object) -> str:
    return str(get_robot_language(value)["voice"])


def espeak_voice_for_language(value: object) -> str:
    return str(get_robot_language(value)["espeak_voice"])


def stt_language_for(value: object) -> str:
    return normalize_robot_language(value)


def infer_robot_language(config_data: dict[str, Any]) -> str:
    """Za stari config bez ``robot.language``: izvedi jezik iz stt.language/tts.voice."""
    if not isinstance(config_data, dict):
        return DEFAULT_ROBOT_LANGUAGE
    stt = config_data.get("stt") if isinstance(config_data.get("stt"), dict) else {}
    lang = str(stt.get("language") or "").strip().lower()
    if lang.startswith("sr"):
        return "sr"
    if lang.startswith("es"):
        return "es"
    if lang.startswith("de"):
        return "de"
    if lang.startswith("fr"):
        return "fr"
    if lang.startswith("en"):
        return "en"
    tts = config_data.get("tts") if isinstance(config_data.get("tts"), dict) else {}
    voice = str(tts.get("voice") or "").strip().lower()
    if voice.startswith("sr_"):
        return "sr"
    if voice.startswith("es_"):
        return "es"
    if voice.startswith("de_"):
        return "de"
    if voice.startswith("fr_"):
        return "fr"
    if voice.startswith("en_"):
        return "en"
    return DEFAULT_ROBOT_LANGUAGE


def language_options() -> list[dict[str, Any]]:
    """Lista za UI (id, label, voice, wake_word)."""
    out = []
    for lang in ROBOT_LANGUAGES:
        info = get_robot_language(lang)
        out.append({
            "id": lang,
            "label": info["label"],
            "voice": info["voice"],
            "wake_word": info["wake_word"],
        })
    return out
