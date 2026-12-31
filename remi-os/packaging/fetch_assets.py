#!/usr/bin/env python3
"""Preuzmi pinovane eksterne alate za Remi OS paket (iz packaging/manifest.json).

Primer:
    python packaging/fetch_assets.py --platform windows
    python packaging/fetch_assets.py --platform windows --only llama-server-vulkan
    python packaging/fetch_assets.py --platform windows --list
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import platform as _platform_mod
import shutil
import sys
import tarfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

PACKAGING_DIR = Path(__file__).resolve().parent
DEFAULT_ROOT = PACKAGING_DIR.parent
CHUNK = 256 * 1024


class FetchError(RuntimeError):
    pass


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            data = fh.read(chunk)
            if not data:
                break
            h.update(data)
    return h.hexdigest()


def _norm_platform(name: str) -> str:
    n = (name or "").strip().lower()
    if n in ("win32", "windows", "win"):
        return "windows"
    if n in ("linux", "linux2"):
        return "linux"
    if n in ("darwin", "macos", "mac"):
        return "macos"
    return n


def detect_platform(platforms: dict) -> str:
    """Platforma bez --platform: na Linux arm64 -> 'linux-arm64' ako manifest ima taj kljuc."""
    plat = _norm_platform(sys.platform)
    if plat == "linux":
        machine = _platform_mod.machine().lower()
        if machine in ("aarch64", "arm64") and "linux-arm64" in platforms:
            return "linux-arm64"
    return plat


def download(url: str, dest: Path, sha256: str | None = None, size: int | None = None,
             force: bool = False) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        ok_size = size is None or dest.stat().st_size == size
        ok_sha = sha256 is None or sha256_file(dest).lower() == sha256.lower()
        if ok_size and ok_sha:
            print(f"  (postoji) {dest.name}")
            return dest
        print(f"  (neispravan, skidam ponovo) {dest.name}")
        try:
            dest.unlink()
        except OSError:
            pass
    part = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "RemiOS-fetch/0.2"})
    try:
        resp = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as exc:
        raise FetchError(f"HTTP {exc.code} za {url}") from exc
    except urllib.error.URLError as exc:
        raise FetchError(f"Ne mogu da preuzmem {url}: {exc.reason}") from exc
    with resp, open(part, "wb") as fh:
        total = int(resp.headers.get("Content-Length") or 0) or (size or 0)
        done = 0
        last_report = 0
        print(f"  skidam {dest.name} ({total / 1048576:.1f} MB) ..." if total else f"  skidam {dest.name} ...")
        while True:
            chunk = resp.read(CHUNK)
            if not chunk:
                break
            fh.write(chunk)
            done += len(chunk)
            if total and (done - last_report >= 8 * 1048576 or done == total):
                last_report = done
                print(f"    {done / 1048576:.1f}/{total / 1048576:.1f} MB ({done * 100.0 / total:.0f}%)")
            elif not total and done - last_report >= 8 * 1048576:
                last_report = done
                print(f"    {done / 1048576:.1f} MB")
    if size is not None and part.stat().st_size != size:
        got = part.stat().st_size
        part.unlink(missing_ok=True)
        raise FetchError(f"{dest.name}: velicina {got} != {size}")
    if sha256 is not None:
        got = sha256_file(part)
        if got.lower() != sha256.lower():
            part.unlink(missing_ok=True)
            raise FetchError(f"{dest.name}: SHA-256 ne odgovara ({got} != {sha256})")
    os.replace(part, dest)
    return dest


def _match_member(name: str, patterns: list[str]) -> bool:
    base = Path(name).name
    for pat in patterns:
        if "/" in pat or "\\" in pat:
            if fnmatch.fnmatch(name.replace("\\", "/"), pat.replace("\\", "/")):
                return True
        elif fnmatch.fnmatch(base, pat):
            return True
    return False


def _safe_member(name: str) -> bool:
    if name.startswith("/") or name.startswith("\\"):
        return False
    parts = Path(name).parts
    if ".." in parts or (parts and parts[0] == ".."):
        return False
    return True


def install_zip(asset: dict, root: Path, platform: str, force: bool) -> None:
    url = asset["url"]
    sha = asset.get("sha256")
    size = asset.get("size")
    archive_name = url.rsplit("/", 1)[-1].split("?")[0]
    cache_dir = root / "packaging" / "cache" / platform / asset["name"]
    archive = download(url, cache_dir / archive_name, sha, size, force)
    dest = root / "packaging" / "assets" / platform / asset["dest"]
    dest.mkdir(parents=True, exist_ok=True)
    patterns = asset.get("files") or ["*"]
    found = 0
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            if info.is_dir() or not _safe_member(info.filename):
                continue
            if not _match_member(info.filename, patterns):
                continue
            out = dest / Path(info.filename).name
            out.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
            found += 1
    if found == 0:
        raise FetchError(f"{asset['name']}: nijedan fajl u arhivi ne odgovara {patterns}")
    print(f"  -> {dest} ({found} fajlova)")


def install_tar(asset: dict, root: Path, platform: str, force: bool) -> None:
    """Instaliraj asset iz .tar.gz/.tar.xz (Linux). Simlinkovi se upisuju kao obicni fajlovi."""
    url = asset["url"]
    sha = asset.get("sha256")
    size = asset.get("size")
    archive_name = url.rsplit("/", 1)[-1].split("?")[0]
    cache_dir = root / "packaging" / "cache" / platform / asset["name"]
    archive = download(url, cache_dir / archive_name, sha, size, force)
    dest = root / "packaging" / "assets" / platform / asset["dest"]
    dest.mkdir(parents=True, exist_ok=True)
    patterns = asset.get("files") or ["*"]
    found = 0
    with tarfile.open(archive, mode="r:*") as tf:
        for member in tf.getmembers():
            if not member.isfile() and not member.issym() and not member.islnk():
                continue
            if not _safe_member(member.name):
                continue
            if not _match_member(member.name, patterns):
                continue
            src = tf.extractfile(member)
            if src is None:
                continue
            out = dest / Path(member.name).name
            out.parent.mkdir(parents=True, exist_ok=True)
            with src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
            is_exec = bool(member.mode & 0o111) or member.issym() or member.islnk()
            try:
                out.chmod(0o755 if is_exec else 0o644)
            except OSError:
                pass
            found += 1
    if found == 0:
        raise FetchError(f"{asset['name']}: nijedan fajl u arhivi ne odgovara {patterns}")
    print(f"  -> {dest} ({found} fajlova)")


def install_files(asset: dict, root: Path, platform: str, force: bool) -> None:
    dest = root / "packaging" / "assets" / platform / asset["dest"]
    dest.mkdir(parents=True, exist_ok=True)
    entries = asset.get("files") or []
    if not entries:
        raise FetchError(f"{asset['name']}: nema fajlova u manifestu")
    for entry in entries:
        if isinstance(entry, str):
            entry = {"url": entry}
        url = entry["url"]
        filename = entry.get("filename") or url.rsplit("/", 1)[-1].split("?")[0]
        download(url, dest / filename, entry.get("sha256"), entry.get("size"), force)
        print(f"  -> {dest / filename}")


def verify_existing(asset: dict, root: Path, platform: str) -> bool:
    dest = root / "packaging" / "assets" / platform / asset["dest"]
    ok = True
    if asset["kind"] in ("zip", "tar"):
        patterns = asset.get("files") or ["*"]
        expected = [p for p in patterns if "*" not in p and "?" not in p]
        if not dest.is_dir():
            print(f"  [x] {asset['name']}: nema {dest}")
            return False
        for name in expected:
            f = dest / Path(name).name
            if not f.is_file():
                print(f"  [x] {asset['name']}: nedostaje {f}")
                ok = False
        if ok:
            print(f"  [ok] {asset['name']} -> {dest}")
    else:
        for entry in asset.get("files") or []:
            if isinstance(entry, str):
                entry = {"url": entry}
            fn = entry.get("filename") or entry["url"].rsplit("/", 1)[-1].split("?")[0]
            f = dest / fn
            if not f.is_file():
                print(f"  [x] {asset['name']}: nedostaje {f}")
                ok = False
            elif entry.get("sha256") and sha256_file(f).lower() != entry["sha256"].lower():
                print(f"  [x] {asset['name']}: SHA-256 se ne poklapa za {f}")
                ok = False
        if ok:
            print(f"  [ok] {asset['name']} -> {dest}")
    return ok


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Preuzmi alate za Remi OS paket (manifest.json)")
    ap.add_argument("--platform", default=None,
                    help="windows | linux | macos (podrazumevano trenutna platforma; ako nema asseta -> windows)")
    ap.add_argument("--root", default=str(DEFAULT_ROOT), help="remi-os direktorijum (podrazumevano ..)")
    ap.add_argument("--only", action="append", default=[], help="preuzmi samo ove assete (moze vise puta)")
    ap.add_argument("--include-optional", action="store_true", help="ukljuci i opcione assete (npr. vulkan/cuda)")
    ap.add_argument("--list", action="store_true", help="samo prikazi listu")
    ap.add_argument("--check", action="store_true", help="samo proveri da li su fajlovi na mestu")
    ap.add_argument("--force", action="store_true", help="skini ponovo i ako fajl postoji")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    manifest_path = root / "packaging" / "manifest.json"
    if not manifest_path.is_file():
        print(f"Ne nalazim {manifest_path}", file=sys.stderr)
        return 2
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    platforms = manifest.get("platforms", {})
    platform = _norm_platform(args.platform) if args.platform else detect_platform(platforms)
    if platform not in platforms and not args.platform and "windows" in platforms:
        print(f"Napomena: u manifestu nema asseta za '{platform}' - koristim 'windows' paket.")
        platform = "windows"
    plat = platforms.get(platform)
    if not plat:
        print(f"Platforma '{platform}' nije u manifestu (dostupne: {', '.join(platforms)}).",
              file=sys.stderr)
        return 1
    assets: list[dict] = plat.get("assets", [])

    if args.list:
        print(f"Asseti za {platform}:")
        for a in assets:
            kind = "opciono" if not a.get("required", True) else "obavezno"
            files = a.get("files") or []
            n = len(files)
            print(f"  - {a['name']:<24} [{kind:<8}] -> {a['dest']:<16} ({n} fajl(a))")
            if a.get("notes"):
                print(f"      {a['notes']}")
        return 0

    if args.only:
        known = {a["name"] for a in assets}
        unknown = [n for n in args.only if n not in known]
        if unknown:
            print(f"Nepoznati asset(i): {', '.join(unknown)} (vidi --list)", file=sys.stderr)
            return 1
        selected = [a for a in assets if a["name"] in args.only]
    else:
        selected = [a for a in assets if args.include_optional or a.get("required", True)]

    if args.check:
        ok = True
        for a in selected:
            ok = verify_existing(a, root, platform) and ok
        return 0 if ok else 1

    print(f"Remi OS assets za {platform} -> {root / 'packaging' / 'assets' / platform}")
    failures = 0
    for a in selected:
        print(f"[{a['name']}]")
        try:
            if a["kind"] == "zip":
                install_zip(a, root, platform, args.force)
            elif a["kind"] == "tar":
                install_tar(a, root, platform, args.force)
            elif a["kind"] == "files":
                install_files(a, root, platform, args.force)
            else:
                raise FetchError(f"nepoznat kind: {a['kind']}")
        except FetchError as exc:
            failures += 1
            print(f"  GRESKA: {exc}", file=sys.stderr)
    if failures:
        print(f"Neuspesno: {failures} asset(a).", file=sys.stderr)
        return 1
    print("Gotovo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
