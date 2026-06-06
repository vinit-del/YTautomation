"""
Test: Extract Douyin cookies from Chrome using rookiepy (works even while Chrome is open).
Run: .venv\Scripts\python.exe test_cookies.py
"""
import rookiepy

print("Extracting douyin.com cookies from Chrome (rookiepy)...")
try:
    cookies = rookiepy.chrome(domains=["douyin.com"])
    print(f"[OK] Got {len(cookies)} douyin cookies from Chrome")
    for c in cookies[:5]:
        name = c["name"]
        val = str(c["value"])[:20]
        print(f"  {name} = {val}...")
    if cookies:
        print("\n[PASS] rookiepy can read Chrome cookies while browser is open!")
    else:
        print("\n[WARN] No douyin cookies found. Have you visited douyin.com in Chrome?")
except Exception as e:
    print(f"[FAIL] {e}")
    print("\nTrying Edge...")
    try:
        cookies = rookiepy.edge(domains=["douyin.com"])
        print(f"[OK via Edge] Got {len(cookies)} douyin cookies")
    except Exception as e2:
        print(f"[FAIL Edge] {e2}")
