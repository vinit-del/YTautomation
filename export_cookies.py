"""
export_cookies.py  —  One-time Douyin/TikTok Cookie Exporter
------------------------------------------------------------
Extracts cookies from Chrome or Edge using Admin-aware decryption
and saves them as Netscape cookies.txt for use by yt-dlp.

Run this script ONCE (as Administrator if Chrome v130+):
    Right-click -> Run as administrator:
    .venv\Scripts\python.exe export_cookies.py

The output file F:\YiTautomation\cookies.txt is picked up
automatically by the dashboard on every subsequent download.
"""

import os
import sys
import json
import sqlite3
import shutil
import tempfile
import struct
import subprocess
from pathlib import Path
from datetime import datetime, timezone

WORKSPACE = Path(__file__).parent
OUTPUT_COOKIES = WORKSPACE / "cookies.txt"

TARGETS = [
    # (browser_name, profile_path_glob)
    ("Chrome",  Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data" / "Default" / "Network" / "Cookies"),
    ("Chrome",  Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data" / "Default" / "Cookies"),
    ("Edge",    Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Edge" / "User Data" / "Default" / "Network" / "Cookies"),
    ("Edge",    Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Edge" / "User Data" / "Default" / "Cookies"),
]

DOMAINS = ["douyin.com", "tiktok.com", "snssdk.com", "bytedance.com"]


def decrypt_chrome_value(encrypted_value, local_state_path):
    """Decrypt a Chrome cookie value using DPAPI or AES-GCM (v10/v20)."""
    if not encrypted_value:
        return ""

    try:
        # v10 prefix = AES-GCM with key from Local State
        if encrypted_value[:3] == b"v10" or encrypted_value[:3] == b"v20":
            import base64
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            with open(local_state_path, encoding="utf-8") as f:
                local_state = json.load(f)

            encrypted_key_b64 = local_state["os_crypt"]["encrypted_key"]
            encrypted_key = base64.b64decode(encrypted_key_b64)[5:]  # strip DPAPI prefix

            import ctypes
            import ctypes.wintypes

            class DATA_BLOB(ctypes.Structure):
                _fields_ = [("cbData", ctypes.wintypes.DWORD),
                             ("pbData", ctypes.POINTER(ctypes.c_char))]

            p = ctypes.create_string_buffer(encrypted_key, len(encrypted_key))
            blobin = DATA_BLOB(ctypes.sizeof(p), p)
            blobout = DATA_BLOB()
            retval = ctypes.windll.crypt32.CryptUnprotectData(
                ctypes.byref(blobin), None, None, None, None, 0, ctypes.byref(blobout))
            if not retval:
                return ""
            aes_key = ctypes.string_at(blobout.pbData, blobout.cbData)
            ctypes.windll.kernel32.LocalFree(blobout.pbData)

            # Decrypt
            nonce = encrypted_value[3:15]
            ciphertext = encrypted_value[15:]
            return AESGCM(aes_key).decrypt(nonce, ciphertext, None).decode("utf-8", errors="replace")

        # Old-style DPAPI encryption (Chrome < v80)
        import ctypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", ctypes.wintypes.DWORD),
                         ("pbData", ctypes.POINTER(ctypes.c_char))]

        p = ctypes.create_string_buffer(encrypted_value, len(encrypted_value))
        blobin = DATA_BLOB(ctypes.sizeof(p), p)
        blobout = DATA_BLOB()
        ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blobin), None, None, None, None, 0, ctypes.byref(blobout))
        result = ctypes.string_at(blobout.pbData, blobout.cbData)
        ctypes.windll.kernel32.LocalFree(blobout.pbData)
        return result.decode("utf-8", errors="replace")
    except Exception as e:
        return ""


def copy_locked_db(src_path):
    """Copy a locked SQLite file using robocopy (bypasses Chrome's file lock)."""
    tmp_dir = tempfile.mkdtemp()
    tmp_file = os.path.join(tmp_dir, "Cookies")
    try:
        result = subprocess.run(
            ["robocopy", str(src_path.parent), tmp_dir, src_path.name,
             "/R:0", "/W:0", "/NJH", "/NJS", "/NFL", "/NDL"],
            capture_output=True, timeout=15
        )
        if os.path.exists(tmp_file):
            return tmp_file
    except Exception:
        pass

    # Direct copy fallback
    try:
        shutil.copy2(str(src_path), tmp_file)
        return tmp_file
    except Exception:
        pass

    return None


def chrome_epoch_to_unix(chrome_time):
    """Convert Chrome's timestamp (microseconds since 1601-01-01) to Unix timestamp."""
    if chrome_time == 0:
        return 0
    return (chrome_time / 1_000_000) - 11644473600


def export_netscape_cookies(cookies, output_path):
    """Write cookies in Netscape/Mozilla format that yt-dlp understands."""
    lines = ["# Netscape HTTP Cookie File",
             "# Exported by YiTautomation cookie exporter",
             f"# Generated: {datetime.now(timezone.utc).isoformat()}",
             ""]
    for c in cookies:
        domain = c["domain"]
        include_sub = "TRUE" if domain.startswith(".") else "FALSE"
        path = c.get("path", "/")
        secure = "TRUE" if c.get("secure", False) else "FALSE"
        expires = str(int(c.get("expires", 0)))
        name = c["name"]
        value = c["value"]
        lines.append(f"{domain}\t{include_sub}\t{path}\t{secure}\t{expires}\t{name}\t{value}")

    with open(output_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def extract_cookies_from_db(db_path, local_state_path, browser_name):
    """Read and decrypt cookies from a Chromium SQLite database."""
    print(f"  [*] Reading: {db_path}")
    cookies = []
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("""
            SELECT host_key, name, encrypted_value, path, expires_utc, is_secure
            FROM cookies
            WHERE """ + " OR ".join(f"host_key LIKE '%{d}%'" for d in DOMAINS))
        rows = cur.fetchall()
        conn.close()

        print(f"  [*] Found {len(rows)} raw cookie rows for target domains")
        for row in rows:
            value = decrypt_chrome_value(bytes(row["encrypted_value"]), local_state_path)
            if value or not bytes(row["encrypted_value"]):
                cookies.append({
                    "domain": row["host_key"],
                    "name": row["name"],
                    "value": value,
                    "path": row["path"],
                    "expires": chrome_epoch_to_unix(row["expires_utc"]),
                    "secure": bool(row["is_secure"]),
                })
    except Exception as e:
        print(f"  [!] DB read error: {e}")
    return cookies


def main():
    print("=" * 60)
    print("  YiTautomation Cookie Exporter for Douyin / TikTok")
    print("=" * 60)
    print()

    all_cookies = []
    found_any_db = False

    for browser_name, db_path in TARGETS:
        if not db_path.exists():
            continue

        found_any_db = True
        local_state = db_path.parent.parent / "Local State"
        if not local_state.exists():
            local_state = db_path.parent.parent.parent / "Local State"

        print(f"[*] Found {browser_name} cookie DB: {db_path}")

        # Copy with robocopy to bypass lock
        tmp_db = copy_locked_db(db_path)
        if not tmp_db:
            print(f"  [!] Could not copy DB — try closing {browser_name} first")
            continue

        try:
            cookies = extract_cookies_from_db(tmp_db, local_state, browser_name)
            all_cookies.extend(cookies)
            print(f"  [+] Extracted {len(cookies)} decrypted cookies from {browser_name}")
        finally:
            try:
                os.remove(tmp_db)
                os.rmdir(os.path.dirname(tmp_db))
            except Exception:
                pass

    if not found_any_db:
        print("[-] No Chrome or Edge cookie database found on this system.")
        print("    Please visit https://www.douyin.com in Chrome/Edge first.")
        sys.exit(1)

    if not all_cookies:
        print()
        print("[-] Could not decrypt any cookies.")
        print()
        print("  This is usually caused by Chrome v130+ App-Bound Encryption.")
        print("  Solutions:")
        print("  1. Run this script as Administrator:")
        print("     Right-click export_cookies.py -> Open With -> Python (Run as admin)")
        print()
        print("  2. OR: Export manually from Chrome extension:")
        print("     a) Install: https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc")
        print("     b) Visit https://www.douyin.com")
        print("     c) Click extension -> Export -> Save as:")
        print(f"        {OUTPUT_COOKIES}")
        sys.exit(1)

    # Deduplicate by (domain, name)
    seen = set()
    unique = []
    for c in all_cookies:
        key = (c["domain"], c["name"])
        if key not in seen:
            seen.add(key)
            unique.append(c)

    export_netscape_cookies(unique, OUTPUT_COOKIES)
    print()
    print(f"[SUCCESS] Exported {len(unique)} cookies to: {OUTPUT_COOKIES}")
    print("          The dashboard will now use these automatically.")
    print()

if __name__ == "__main__":
    main()
