"""
Quick test: can yt-dlp extract info from a Douyin /video/<id> URL with browser cookies?
Run: .venv\Scripts\python.exe test_douyin.py
"""
import yt_dlp

url = "https://www.douyin.com/video/7643329115475268602"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)

ydl_opts = {
    "quiet": False,
    "skip_download": True,   # info extraction only — no file saved
    "http_headers": {
        "User-Agent": UA,
        "Referer": "https://www.douyin.com/",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    },
    "retries": 3,
    # Try extracting from Chrome first, then Edge
    "cookiesfrombrowser": ("chrome",),
}

print(f"Testing extraction for: {url}")
print("(Using Chrome browser cookies)\n")
with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    try:
        info = ydl.extract_info(url, download=False)
        print(f"\n[OK] Title    : {info.get('title', 'N/A')}")
        print(f"[OK] Duration : {info.get('duration', 'N/A')}s")
        print(f"[OK] Uploader : {info.get('uploader', 'N/A')}")
        print(f"[OK] Formats  : {len(info.get('formats', []))} available")
        print("\n[PASS] Douyin extraction is working correctly!")
    except Exception as e:
        print(f"\n[FAIL] Chrome cookies failed: {e}")
        print("\nTrying Edge cookies...")
        ydl_opts2 = dict(ydl_opts, cookiesfrombrowser=("edge",))
        with yt_dlp.YoutubeDL(ydl_opts2) as ydl2:
            try:
                info = ydl2.extract_info(url, download=False)
                print(f"\n[OK via Edge] Title: {info.get('title', 'N/A')}")
                print("[PASS] Edge cookies worked!")
            except Exception as e2:
                print(f"[FAIL] Edge cookies also failed: {e2}")
                print("\n--- Manual Fix Required ---")
                print("1. Install Chrome extension: 'Get cookies.txt LOCALLY'")
                print("2. Open https://www.douyin.com in Chrome (no login needed, just browse)")
                print("3. Click the extension icon and export cookies")
                print("4. Save the file as:  F:\\YiTautomation\\cookies.txt")
                print("5. Re-run this test or try the download again in the dashboard")
