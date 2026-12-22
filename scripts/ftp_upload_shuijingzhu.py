# -*- coding: utf-8 -*-
"""
FTP Upload script for 水經注 (Shuijingzhu Interactive Historical River GIS)
Target: ftp://ftp.aki-asahi.com/public_html/hobby/史書/水経注
"""

import argparse
import ftplib
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT_DIR = Path(__file__).resolve().parent.parent
PORTAL_HTML = ROOT_DIR.parent / "史書.html"
REMOTE_BASE = "/public_html/hobby/史書/水経注"
REMOTE_PORTAL_DIR = "/public_html/hobby/史書"
REMOTE_PORTAL_PATH = f"{REMOTE_PORTAL_DIR}/史書.html"

SKIP_DATA_FILES = {"reference_geo.json"}
TARGET_SUBDIRS = ["css", "js", "assets", "geojson", "data", "scripts"]

VERIFY_REL_PATHS = [
    "index.html",
    "guide.html",
    ".htaccess",
    "js/app.js",
    "js/hydro_bg_open.js",
    "js/shuijingzhu_atlas_data.js",
    "js/shuijingzhu_atlas_landmarks.js",
    "js/texts/he_all.js",
    "css/shuijingzhu.css",
    "css/guide.css",
    "assets/terrain_relief_color.webp",
    "geojson/rivers.geojson",
    "data/geo_accuracy_report.json",
]

LEGACY_REMOTE_FILES = [
    f"{REMOTE_BASE}/js/shuijingzhu_atlas_texts.js",
]


def get_ftp_credentials():
    host = os.environ.get("FTP_HOST") or "ftp.aki-asahi.com"
    user = os.environ.get("FTP_USER")
    passwd = os.environ.get("FTP_PASS")
    port = int(os.environ.get("FTP_PORT", "21"))
    if not all([host, user, passwd]):
        print("Error: FTP_USER or FTP_PASS is missing from environment variables.")
        sys.exit(1)
    return host, port, user, passwd


def connect_ftp(host: str, port: int, user: str, passwd: str) -> ftplib.FTP:
    ftp = ftplib.FTP()
    ftp.encoding = "utf-8"
    ftp.connect(host, port, timeout=60)
    ftp.login(user, passwd)
    return ftp


def ensure_remote_dir(ftp: ftplib.FTP, remote_path: str):
    parts = [p for p in remote_path.strip("/").split("/") if p]
    curr = ""
    for p in parts:
        curr += "/" + p
        try:
            ftp.cwd(curr)
        except ftplib.error_perm:
            try:
                ftp.mkd(curr)
            except Exception as e:
                print(f"  [WARN] mkd {curr}: {e}")
            ftp.cwd(curr)


def upload_file_with_retry(
    ftp_ref: list,
    creds: tuple,
    local_file: Path,
    remote_dir: str,
    remote_name: str = None,
    max_retries: int = 2,
):
    remote_name = remote_name or local_file.name
    size_kb = local_file.stat().st_size / 1024.0
    last_err = None

    for attempt in range(max_retries + 1):
        ftp = ftp_ref[0]
        try:
            ensure_remote_dir(ftp, remote_dir)
            print(f"  Uploading {local_file.name} ({size_kb:.1f} KB) -> {remote_dir}/{remote_name}")
            with open(local_file, "rb") as f:
                ftp.storbinary(f"STOR {remote_name}", f)
            return
        except Exception as e:
            last_err = e
            if attempt < max_retries:
                print(f"  [RETRY {attempt + 1}/{max_retries}] {local_file.name}: {e}")
                try:
                    ftp.close()
                except Exception:
                    pass
                ftp_ref[0] = connect_ftp(*creds)
            else:
                raise last_err


def collect_upload_items():
    items = [(ROOT_DIR / "index.html", REMOTE_BASE)]
    guide = ROOT_DIR / "guide.html"
    if guide.is_file():
        items.append((guide, REMOTE_BASE))
    htaccess = ROOT_DIR / ".htaccess"
    if htaccess.is_file():
        items.append((htaccess, REMOTE_BASE))
    for subdir in TARGET_SUBDIRS:
        local_sub = ROOT_DIR / subdir
        if not local_sub.exists():
            continue
        remote_sub = f"{REMOTE_BASE}/{subdir}"
        for entry in sorted(local_sub.iterdir()):
            if entry.is_file():
                if subdir == "data" and entry.name in SKIP_DATA_FILES:
                    print(f"  [SKIP] data/{entry.name} (excluded intermediate file)")
                    continue
                if subdir == "scripts" and entry.suffix != ".py":
                    print(f"  [SKIP] scripts/{entry.name} (non-.py file)")
                    continue
                items.append((entry, remote_sub))
            elif entry.is_dir() and subdir == "js" and entry.name == "texts":
                remote_texts = f"{remote_sub}/texts"
                for tf in sorted(entry.iterdir()):
                    if tf.is_file() and tf.suffix == ".js":
                        items.append((tf, remote_texts))
    return items


def verify_remote_sizes(ftp: ftplib.FTP, include_portal: bool) -> bool:
    print("\nVerifying remote file sizes...")
    try:
        ftp.voidcmd("TYPE I")
    except Exception:
        pass

    targets = []
    for rel in VERIFY_REL_PATHS:
        local_path = ROOT_DIR / rel
        if local_path.is_file():
            targets.append((local_path, f"{REMOTE_BASE}/{rel}"))
    if include_portal and PORTAL_HTML.is_file():
        targets.append((PORTAL_HTML, REMOTE_PORTAL_PATH))

    all_ok = True
    for local_path, remote_path in targets:
        local_size = local_path.stat().st_size
        try:
            remote_size = ftp.size(remote_path)
        except Exception as e:
            print(f"  [NG] {remote_path}: size check failed ({e})")
            all_ok = False
            continue
        if remote_size == local_size:
            print(f"  [OK] {remote_path} ({local_size} bytes)")
        else:
            print(f"  [NG] {remote_path}: local={local_size} vs remote={remote_size}")
            all_ok = False
    return all_ok


def main():
    parser = argparse.ArgumentParser(description="Upload 水経注 WebGIS to FTP server.")
    parser.add_argument(
        "--with-portal",
        action="store_true",
        help="Also upload parent 史書.html to /public_html/hobby/史書/史書.html",
    )
    args = parser.parse_args()

    creds = get_ftp_credentials()
    host, port, user, passwd = creds

    print(f"Connecting to {host}:{port}...")
    ftp_ref = [connect_ftp(host, port, user, passwd)]
    print(f"Logged in. Server welcome: {ftp_ref[0].getwelcome()}")

    try:
        items = collect_upload_items()
        total_files = 0
        total_bytes = 0

        for local_file, remote_dir in items:
            upload_file_with_retry(ftp_ref, creds, local_file, remote_dir)
            total_files += 1
            total_bytes += local_file.stat().st_size

        if args.with_portal:
            if not PORTAL_HTML.is_file():
                print(f"Error: Portal HTML not found at {PORTAL_HTML}")
                sys.exit(1)
            upload_file_with_retry(ftp_ref, creds, PORTAL_HTML, REMOTE_PORTAL_DIR)
            total_files += 1
            total_bytes += PORTAL_HTML.stat().st_size

        for legacy_path in LEGACY_REMOTE_FILES:
            try:
                ftp_ref[0].delete(legacy_path)
                print(f"  [DEL] Removed legacy remote file: {legacy_path}")
            except Exception:
                pass

        ok = verify_remote_sizes(ftp_ref[0], args.with_portal)
        print(
            f"\nFTP Upload Summary: {total_files} files ({total_bytes / (1024 * 1024):.2f} MB) uploaded to {REMOTE_BASE}"
        )
        if not ok:
            print("ERROR: One or more remote size checks failed.")
            sys.exit(1)
        print("All remote size checks passed!")
    finally:
        try:
            ftp_ref[0].quit()
        except Exception:
            try:
                ftp_ref[0].close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
