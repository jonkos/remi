#!/usr/bin/env python3
"""Roditeljski pregled za Remija - dnevnici, broj pitanja, preostalo vreme, memorija.

Pokretanje:
  python remi_report.py            # danas
  python remi_report.py 2026-12-30 # za datum
  python remi_report.py --json
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

WORKSPACE = Path(os.getenv("REMI_WORKSPACE", str(Path.home() / "remi-workspace")))
LOG = WORKSPACE / "logs/conversations.jsonl"
USAGE = WORKSPACE / "data/usage.json"
MEMORY = WORKSPACE / "data/memory.json"
PARENTAL = WORKSPACE / "data/parental.json"


def load(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def main():
    args = [a for a in sys.argv[1:]]
    want_json = "--json" in args
    args = [a for a in args if a != "--json"]
    day = args[0] if args else datetime.now().strftime("%Y-%m-%d")

    usage = load(USAGE, {}).get(day, {})
    cfg = {"daily_limit_min": 30, "bedtime_start": "21:00", "bedtime_end": "07:00"}
    cfg.update(load(PARENTAL, {}))
    mem = load(MEMORY, {})

    turns = []
    try:
        for ln in LOG.read_text().splitlines()[-1000:]:
            try:
                rec = json.loads(ln)
                d = datetime.fromisoformat(rec["ts"]).astimezone().strftime("%Y-%m-%d")
                if d == day:
                    turns.append(rec)
            except Exception:
                continue
    except FileNotFoundError:
        pass

    sec = float(usage.get("seconds", 0.0))
    lim = int(cfg.get("daily_limit_min", 0) or 0)
    out = {
        "date": day,
        "seconds": sec,
        "minutes": round(sec / 60.0, 1),
        "turns": len(turns),
        "wakes": int(usage.get("wakes", 0)),
        "daily_limit_min": lim,
        "remaining_min": max(0.0, lim - sec / 60.0) if lim else None,
        "bedtime": [cfg.get("bedtime_start"), cfg.get("bedtime_end")],
        "memory": mem,
        "questions": [{"q": t.get("user"), "a": (t.get("assistant") or "")[:120]} for t in turns],
    }
    if want_json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return

    print(f"=== Remi - pregled za {day} ===")
    print(f"Vreme sa robotom: {out['minutes']} min (dnevni limit: {lim} min"
          + (f", preostalo ~{out['remaining_min']:.1f} min" if lim else "") + ")")
    print(f"Pitanja: {out['turns']} | Buđenja: {out['wakes']} | Tiho vreme: {cfg.get('bedtime_start')}–{cfg.get('bedtime_end')}")
    if mem:
        print("\nZapamćeno o detetu:")
        if mem.get("child_name"):
            print("  Ime:", mem["child_name"])
        if mem.get("age"):
            print("  Uzrast:", mem["age"])
        if mem.get("interests"):
            print("  Interesovanja:", ", ".join(mem["interests"]))
        for f in mem.get("facts", [])[-8:]:
            print("  -", f)
        if mem.get("last_story"):
            print("  Poslednja priča:", mem["last_story"][:160])
    if turns:
        print("\nPoslednja pitanja:")
        for t in turns[-10:]:
            print(f"  • {t.get('user','')[:90]}")
            print(f"    → {(t.get('assistant') or '')[:100]}")


if __name__ == "__main__":
    main()
