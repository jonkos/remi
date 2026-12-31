"""Katalog GGUF modela za ugradjeni llama-server (pinovani URL-ovi i SHA-256).

Svi modeli su Qwen3 (Apache-2.0) u GGUF formatu sa Hugging Face-a; velicine i
SHA-256 su preuzeti iz HF fajl-liste (LFS oid = SHA-256). Katalog je obican
Python spisak da bi bio dostupan i u frozen (PyInstaller) build-u bez mreze.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from ..hardware import HardwareInfo
from ..i18n import current_language


@dataclass(frozen=True)
class ModelInfo:
    id: str
    name: str
    description: str
    params_b: float
    quant: str
    size_bytes: int
    min_ram_gb: float
    min_vram_gb: float
    license: str
    repo: str
    filename: str
    sha256: str

    @property
    def size_gb(self) -> float:
        return round(self.size_bytes / (1024 ** 3), 2)

    @property
    def url(self) -> str:
        return f"https://huggingface.co/{self.repo}/resolve/main/{self.filename}?download=true"

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.update({"size_gb": self.size_gb, "url": self.url})
        if current_language() == "en" and self.id in _DESCRIPTIONS_EN:
            d["description"] = _DESCRIPTIONS_EN[self.id]
        return d


_DESCRIPTIONS_EN: dict[str, str] = {
    "qwen3-1.7b-q4": "Lightest model: runs on older computers without a graphics card.",
    "qwen3-4b-q4": "Recommended model for most computers: fast, smart and good enough for a conversation with a child.",
    "qwen3-8b-q4": "Better answer and story quality; needs 12 GB RAM or 6+ GB VRAM.",
}


MODELS: list[ModelInfo] = [
    ModelInfo(
        id="qwen3-1.7b-q4",
        name="Qwen3 1.7B",
        description="Najlaksi model: radi i na starijim racunarima bez graficke kartice.",
        params_b=1.7,
        quant="Q4_K_M",
        size_bytes=1107409472,
        min_ram_gb=4,
        min_vram_gb=0,
        license="Apache-2.0",
        repo="unsloth/Qwen3-1.7B-GGUF",
        filename="Qwen3-1.7B-Q4_K_M.gguf",
        sha256="b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897",
    ),
    ModelInfo(
        id="qwen3-4b-q4",
        name="Qwen3 4B Instruct",
        description="Preporuceni model za vecinu racunara: brz, pametan i dovoljan za razgovor sa detetom.",
        params_b=4.0,
        quant="Q4_K_M",
        size_bytes=2497281120,
        min_ram_gb=8,
        min_vram_gb=4,
        license="Apache-2.0",
        repo="unsloth/Qwen3-4B-Instruct-2507-GGUF",
        filename="Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
        sha256="3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597",
    ),
    ModelInfo(
        id="qwen3-8b-q4",
        name="Qwen3 8B",
        description="Bolji kvalitet odgovora i prica; trazi 12 GB RAM-a ili 6+ GB VRAM-a.",
        params_b=8.0,
        quant="Q4_K_M",
        size_bytes=5027784512,
        min_ram_gb=12,
        min_vram_gb=6,
        license="Apache-2.0",
        repo="unsloth/Qwen3-8B-GGUF",
        filename="Qwen3-8B-Q4_K_M.gguf",
        sha256="120307ba529eb2439d6c430d94104dabd578497bc7bfe7e322b5d9933b449bd4",
    ),
]

MODELS_BY_ID: dict[str, ModelInfo] = {m.id: m for m in MODELS}


def get_model(model_id: str) -> ModelInfo | None:
    return MODELS_BY_ID.get(model_id)


def model_ids() -> list[str]:
    return [m.id for m in MODELS]


def fits_on_gpu(model: ModelInfo, hw: HardwareInfo) -> bool:
    """Da li model (uz RAM za sistem) staje na graficku karticu."""
    return hw.vram_gb > 0 and hw.vram_gb >= model.min_vram_gb and hw.ram_gb >= model.min_ram_gb


def _fits(model: ModelInfo, hw: HardwareInfo) -> bool:
    """Da li model moze da se izvrsava na datom hardveru (GPU ili CPU)."""
    if fits_on_gpu(model, hw):
        return True
    return hw.ram_gb >= model.min_ram_gb


def recommend_models(hw: HardwareInfo) -> list[ModelInfo]:
    """Vrati modele koji staju, najveci/bolji prvi (prazno -> najlaksi).

    - Model koji staje na GPU uvek je kandidat.
    - Model koji bi isao na CPU kandidat je ako je mali (<= 4B) ili ako je
      masina bas jaka (24+ GB RAM i 8+ jezgara); inace bi bio pre spor.
    """
    strong_cpu = hw.ram_gb >= 24 and hw.cpu_count >= 8
    fits: list[ModelInfo] = []
    for m in MODELS:
        if hw.ram_gb < m.min_ram_gb:
            continue
        if fits_on_gpu(m, hw) or m.params_b <= 4.5 or strong_cpu:
            fits.append(m)
    fits.sort(key=lambda m: m.params_b, reverse=True)
    return fits or [MODELS[0]]


def recommended_ids(hw: HardwareInfo) -> list[str]:
    return [m.id for m in recommend_models(hw)]
