"""Testovi za hardverske preporuke i katalog modela."""

from __future__ import annotations

import re

from remi_os.hardware import HardwareInfo
from remi_os.llm.catalog import MODELS, fits_on_gpu, get_model, model_ids, recommend_models, recommended_ids


def hw(ram=8.0, vram=0.0, cpu=4, gpu_kind="none", gpu_name=""):
    return HardwareInfo(os="Test", arch="x64", cpu_count=cpu, ram_gb=ram,
                        gpu_name=gpu_name, vram_gb=vram, gpu_kind=gpu_kind)


def test_catalog_entries_are_well_formed():
    assert len(MODELS) >= 3
    ids = model_ids()
    assert len(ids) == len(set(ids))
    for m in MODELS:
        assert m.id and m.name and m.filename.endswith(".gguf")
        assert m.license == "Apache-2.0"
        assert re.fullmatch(r"[0-9a-f]{64}", m.sha256)
        assert m.url.startswith("https://huggingface.co/")
        assert m.url.endswith("?download=true")
        assert m.size_bytes > 500_000_000
        assert m.min_ram_gb > 0


def test_get_model():
    m = get_model("qwen3-4b-q4")
    assert m is not None and "4B" in m.name
    assert get_model("nema-ovog") is None


def test_weak_machine_gets_lightest():
    recs = recommend_models(hw(ram=4, vram=0, cpu=2))
    assert recs[0].id == "qwen3-1.7b-q4"


def test_8gb_no_gpu_gets_4b():
    recs = recommend_models(hw(ram=8, vram=0, cpu=4))
    assert recs[0].id == "qwen3-4b-q4"
    assert all(r.params_b <= 4.5 for r in recs)


def test_8gb_gpu_4gb_gets_4b():
    recs = recommend_models(hw(ram=8, vram=4, cpu=8, gpu_kind="nvidia", gpu_name="GTX 1650"))
    assert recs[0].id == "qwen3-4b-q4"
    assert fits_on_gpu(recs[0], hw(ram=8, vram=4))


def test_16gb_gpu_8gb_gets_8b():
    recs = recommend_models(hw(ram=16, vram=8, cpu=8, gpu_kind="nvidia", gpu_name="RTX 3060 Ti"))
    assert recs[0].id == "qwen3-8b-q4"
    assert recommended_ids(hw(ram=16, vram=8))[0] == "qwen3-8b-q4"


def test_small_gpu_with_lots_of_ram_does_not_force_big_gpu_fit():
    h = hw(ram=32, vram=2, cpu=8, gpu_kind="nvidia", gpu_name="Quadro P600")
    recs = recommend_models(h)
    # 8B ne staje na 2 GB VRAM, ali staje na CPU (32 GB RAM, 8 jezgara)
    assert recs[0].id == "qwen3-8b-q4"
    assert not fits_on_gpu(recs[0], h)


def test_small_gpu_modest_cpu_gets_4b():
    h = hw(ram=16, vram=2, cpu=4, gpu_kind="nvidia")
    recs = recommend_models(h)
    assert recs[0].id == "qwen3-4b-q4"
