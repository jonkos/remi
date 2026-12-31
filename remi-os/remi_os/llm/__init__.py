"""LLM backend sloj: katalog modela, download i manager."""

from .catalog import MODELS, ModelInfo, get_model, recommend_models, recommended_ids
from .downloader import DownloadCancelled, DownloadError, ModelDownloader, download_file, sha256_file
from .manager import BackendInfo, LLMManager

__all__ = [
    "MODELS", "ModelInfo", "get_model", "recommend_models", "recommended_ids",
    "DownloadCancelled", "DownloadError", "ModelDownloader", "download_file", "sha256_file",
    "BackendInfo", "LLMManager",
]
