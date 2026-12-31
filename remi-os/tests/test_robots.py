"""Testovi za katalog robota (remi_os/robots.py)."""

from __future__ import annotations

from remi_os.robots import (
    DEFAULT_ROBOT_PROFILE,
    ROBOT_PROFILES,
    ROBOT_PROFILES_BY_ID,
    STATUS_PLANNED,
    STATUS_SUPPORTED,
    get_robot_profile,
    render_steps,
    robot_profile_ids,
)


def test_profiles_well_formed():
    ids = [p.id for p in ROBOT_PROFILES]
    assert len(ids) == len(set(ids))
    assert DEFAULT_ROBOT_PROFILE in ROBOT_PROFILES_BY_ID
    assert {"remi-esp32", "esp32-diy", "openai-compatible", "raspberry-pi"} <= set(ids)
    for p in ROBOT_PROFILES:
        assert p.name and p.description
        assert p.status in (STATUS_SUPPORTED, STATUS_PLANNED)
        assert p.steps
        d = p.as_dict(lang="sr")
        assert d["steps"] == list(p.steps)
        assert d["supported"] == (p.status == STATUS_SUPPORTED)
        assert d["id"] == p.id
        en = p.as_dict(lang="en")
        assert en["name"] and en["name"] != p.name


def test_render_steps_substitutes_placeholders():
    p = get_robot_profile("openai-compatible")
    assert p is not None
    steps = render_steps(p, {"api_base": "http://192.168.1.10:8770/v1", "token": "tajni-token", "model": "Qwen3 4B"})
    joined = "\n".join(steps)
    assert "http://192.168.1.10:8770/v1" in joined
    assert "tajni-token" in joined
    assert "Qwen3 4B" in joined
    assert "{api_base}" not in joined and "{token}" not in joined


def test_render_steps_missing_placeholder_left_as_is():
    p = get_robot_profile("openai-compatible")
    steps = render_steps(p, {"api_base": "http://x:8770/v1"})
    assert any("{token}" in s for s in steps)


def test_remi_profile_uses_host_and_port():
    p = get_robot_profile("remi-esp32")
    steps = render_steps(p, {"host": "192.168.1.10", "port": 8770})
    assert any("ws://192.168.1.10:8770/ws" in s for s in steps)


def test_unknown_profile():
    assert get_robot_profile("nema-ovog") is None
    assert get_robot_profile("") is None
    assert robot_profile_ids() == [p.id for p in ROBOT_PROFILES]


def test_simulator_profiles_supported_and_use_sim_url():
    values = {
        "sim_url": "http://192.168.1.10:8770/sim?token=tajni",
        "host": "192.168.1.10", "port": 8770,
    }
    pc = get_robot_profile("pc-audio")
    assert pc is not None and pc.supported
    joined = "\n".join(render_steps(pc, values))
    assert "http://192.168.1.10:8770/sim?token=tajni" in joined
    assert "ws://192.168.1.10:8770/ws" in joined

    phone = get_robot_profile("phone-pwa")
    assert phone is not None and phone.supported
    assert any("sim?token=tajni" in s for s in render_steps(phone, values))
