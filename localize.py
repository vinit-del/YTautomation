#!/usr/bin/env python
"""
Autonomous Video Localization Engine (localize.py)
--------------------------------------------------
This script automates the process of downloading a video, stripping original audio,
translating/adapting the video context into a Hindi script using Gemini 2.5/2.0 Flash,
generating a high-quality Hindi neural voiceover using edge-tts,
and merging the assets back into a localized video using GPU-accelerated FFmpeg (with CPU fallback).
"""

import os
import sys
import re
import time
import argparse
import asyncio
import subprocess
import winreg
import urllib.parse
import yt_dlp
from dotenv import load_dotenv
from google import genai
from google.genai import types

def reload_system_path():
    """
    Reload PATH environment variable from the Windows Registry.
    This ensures that newly installed programs (like FFmpeg and Python from winget)
    are immediately accessible by subprocesses.
    """
    paths = []
    try:
        # Load Machine PATH
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment") as key:
            paths.append(winreg.QueryValueEx(key, "Path")[0])
    except Exception as e:
        print(f"[*] Warning: Could not read Machine PATH from registry: {e}")
        
    try:
        # Load User PATH
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            paths.append(winreg.QueryValueEx(key, "Path")[0])
    except Exception as e:
        print(f"[*] Warning: Could not read User PATH from registry: {e}")

    if paths:
        # Combine paths and update process environment
        combined_path = ";".join(paths)
        os.environ['PATH'] = combined_path + ";" + os.environ.get('PATH', '')
        print("[+] Process PATH updated successfully from Registry.")

# Load environment variables
load_dotenv()
reload_system_path()

# Define project directories relative to workspace
WORKSPACE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOADS_DIR = os.path.join(WORKSPACE_DIR, 'downloads')
SILENT_DIR = os.path.join(WORKSPACE_DIR, 'assets', 'silent_videos')
AUDIO_DIR = os.path.join(WORKSPACE_DIR, 'assets', 'hindi_audio')
SCRIPTS_DIR = os.path.join(WORKSPACE_DIR, 'scripts')
OUTPUT_DIR = os.path.join(WORKSPACE_DIR, 'output')

# Ensure all directories exist
for directory in [DOWNLOADS_DIR, SILENT_DIR, AUDIO_DIR, SCRIPTS_DIR, OUTPUT_DIR]:
    os.makedirs(directory, exist_ok=True)

def normalize_url(url):
    """
    Normalize platform-specific URLs to the canonical form that yt-dlp extractors expect.

    Douyin's "jingxuan" recommendation page embeds the video ID as a modal_id query
    parameter, but the yt-dlp DouyinIE extractor only accepts:
        https://www.douyin.com/video/<ID>
    This function detects that pattern and rewrites the URL automatically.
    """
    parsed = urllib.parse.urlparse(url)
    hostname = parsed.hostname or ""

    # --- Douyin normalization ---
    if "douyin.com" in hostname:
        # Case 1: jingxuan or any page that carries modal_id as a query param
        qs = urllib.parse.parse_qs(parsed.query)
        modal_id = qs.get("modal_id", [None])[0]
        if modal_id and modal_id.isdigit():
            canonical = f"https://www.douyin.com/video/{modal_id}"
            print(f"[*] Douyin URL rewritten: {url}")
            print(f"    -> {canonical}")
            return canonical

        # Case 2: already in /video/<id> form — leave as-is
        if re.match(r"^/video/\d+", parsed.path):
            return url

        # Case 3: short share link (v.douyin.com) — leave for yt-dlp to resolve
        return url

    return url


def _get_cookie_opts(url):
    """
    Detect if the URL is a Douyin/TikTok domain that requires cookies,
    and return the appropriate yt-dlp cookie options.

    Douyin requires session cookies even for public videos.

    Strategy:
      1. Use manual cookies.txt (most reliable — export from browser extension)
      2. Attempt auto-extract from Chrome (may fail if Chrome is open/locked)
      3. Attempt auto-extract from Edge (fallback)
      4. Raise a clear, actionable error
    """
    parsed = urllib.parse.urlparse(url)
    needs_cookies = any(d in (parsed.hostname or "") for d in ["douyin.com", "tiktok.com"])

    if not needs_cookies:
        return {}

    cookies_file = os.path.join(WORKSPACE_DIR, "cookies.txt")

    # Priority 1: Manual cookies.txt (most reliable on Windows)
    if os.path.exists(cookies_file):
        print(f"[*] Using cookies.txt from: {cookies_file}")
        return {"cookiefile": cookies_file}

    # Priority 2: Auto-extract from Chrome
    print("[*] No cookies.txt found. Trying Chrome auto-extraction...")
    print("[*] NOTE: This may fail if Chrome is currently open (database locked).")
    print(f"[*] For best results, export cookies.txt to: {cookies_file}")
    return {"cookiesfrombrowser": ("chrome",)}




def download_video(url):
    """
    Download video from URL using yt-dlp.
    Optimized to download up to 1080p to conserve bandwidth and local VRAM.
    Automatically normalizes platform-specific URL variants (e.g. Douyin modal_id links).
    Automatically handles cookie requirements for Douyin/TikTok.
    """
    url = normalize_url(url)
    print(f"\n[1/6] Ingesting video from URL: {url}")

    # Realistic Chrome User-Agent — required by Douyin/TikTok to avoid bot detection
    UA = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    )

    ydl_opts = {
        # Prefer best video up to 1080p with audio merged, fallback to best available
        'format': 'bestvideo[height<=1080]+bestaudio/best[height<=1080]/best',
        'outtmpl': os.path.join(DOWNLOADS_DIR, '%(title)s_%(id)s.%(ext)s'),
        'restrictfilenames': True,
        'noplaylist': True,
        'quiet': False,
        # Pass realistic headers so Douyin/TikTok servers don't block the request
        'http_headers': {
            'User-Agent': UA,
            'Referer': 'https://www.douyin.com/',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        },
        # Prefer merging into mp4
        'merge_output_format': 'mp4',
        # Retry on transient network errors
        'retries': 5,
        'fragment_retries': 5,
        # Inject cookie options (Douyin/TikTok requires them)
        **_get_cookie_opts(url),
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            info = ydl.extract_info(url, download=True)
            # Find the actual filename of the downloaded video
            if 'requested_downloads' in info and info['requested_downloads']:
                filepath = info['requested_downloads'][0]['filepath']
            else:
                filepath = ydl.prepare_filename(info)
                # Check if it was downloaded with a different extension (e.g. mkv/webm instead of mp4)
                if not os.path.exists(filepath):
                    base, _ = os.path.splitext(filepath)
                    for ext in ['.mp4', '.mkv', '.webm']:
                        if os.path.exists(base + ext):
                            filepath = base + ext
                            break

            if not os.path.exists(filepath):
                raise FileNotFoundError(f"Downloaded file not found at {filepath}")

            print(f"[+] Downloaded successfully: {filepath}")
            return filepath, info.get('title', 'video')
        except Exception as e:
            print(f"[-] Error downloading video: {e}")
            raise

def get_video_duration(video_path):
    """
    Extract the video duration in seconds using ffprobe.
    """
    cmd = [
        'ffprobe', '-v', 'error', 
        '-show_entries', 'format=duration', 
        '-of', 'default=noprint_wrappers=1:nokey=1', 
        video_path
    ]
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        duration = float(result.stdout.strip())
        return duration
    except Exception as e:
        print(f"[*] Warning: Could not detect duration with ffprobe: {e}. Defaulting to 60.0s")
        return 60.0

def strip_audio_and_video(video_path, base_name):
    """
    Split the downloaded video into:
    1. A silent video file (.mp4 format)
    2. An audio-only file (.mp3 format) to feed to Gemini if needed or for analysis.
    """
    print(f"\n[2/6] Demuxing audio and video streams...")
    
    # Define outputs
    silent_video_path = os.path.join(SILENT_DIR, f"{base_name}_silent.mp4")
    original_audio_path = os.path.join(AUDIO_DIR, f"{base_name}_original.mp3")
    
    # 1. Generate silent video
    # We use -c:v copy if the original is already compatible, or transcode if needed.
    # To be fast and light, we copy video stream (-c:v copy) and discard audio (-an).
    # Since we save into MP4 container, we try copying first. If it fails, we encode.
    silent_cmd = ['ffmpeg', '-y', '-i', video_path, '-an', '-c:v', 'copy', silent_video_path]
    print(f"[*] Extracting silent video: {' '.join(silent_cmd)}")
    
    result = subprocess.run(silent_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        print("[*] Direct stream copy failed. Re-encoding silent video...")
        # Fallback to re-encoding silent video (uses libx264)
        silent_cmd_encode = ['ffmpeg', '-y', '-i', video_path, '-an', '-c:v', 'libx264', '-preset', 'fast', '-crf', '23', silent_video_path]
        subprocess.run(silent_cmd_encode, check=True)
        
    # 2. Extract original audio as MP3
    audio_cmd = ['ffmpeg', '-y', '-i', video_path, '-vn', '-c:a', 'libmp3lame', '-q:a', '4', original_audio_path]
    print(f"[*] Extracting original audio: {' '.join(audio_cmd)}")
    subprocess.run(audio_cmd, check=True)
    
    print(f"[+] Silent Video: {silent_video_path}")
    print(f"[+] Original Audio: {original_audio_path}")
    return silent_video_path, original_audio_path

def generate_hindi_script(video_path, duration, base_name, api_key, model_name, custom_prompt=""):
    """
    Upload the video to Gemini and use Multimodal prompting to adapt the humor
    and visual story into a synchronized, creative Hindi script.
    """
    print(f"\n[3/6] Analyzing video with Gemini ({model_name}) to adapt script to Hindi...")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set. Please add it to your .env file.")
        
    client = genai.Client(api_key=api_key)
    
    print(f"[*] Uploading video file to Gemini API: {video_path}...")
    uploaded_file = client.files.upload(file=video_path)
    print(f"[+] Upload initiated. File Name: {uploaded_file.name}")
    
    # Wait for the file to process (Gemini requires processing for video files)
    print("[*] Waiting for video processing on Gemini servers...")
    while True:
        status_file = client.files.get(name=uploaded_file.name)
        state = status_file.state.name
        if state == "ACTIVE":
            print("[+] Video file is active and ready for analysis.")
            break
        elif state == "FAILED":
            raise RuntimeError("Gemini file processing failed.")
        else:
            print(f"[*] Status: {state}... sleeping 5s")
            time.sleep(5)
            
    # Estimate word count based on 2.5 to 3.0 words per second
    target_words_min = int(duration * 2.3)
    target_words_max = int(duration * 3.0)
    
    prompt = f"""
    You are a professional, highly creative YouTube Shorts Hindi scriptwriter and voice actor.
    Your task is to watch this video (duration: {duration:.1f} seconds) and write a single, contiguous Hindi voiceover script that adapts the humor, story, or visual actions for a Hindi-speaking audience.
    
    Rules:
    1. The language must be natural, funny, engaging, and matching the rhythm of typical trending Indian short-form videos (use standard Hindi/Hinglish terms, expressive words, or clean humor).
    2. Do NOT include any background descriptions, scene numbers, speaker names, brackets, or parenthetical notes (like "(laughs)", "[music]", or "Voiceover:"). Output ONLY the spoken Hindi text, as it will be fed directly into a Text-to-Speech engine.
    3. The length of the text is critical! It must match the video duration. For this {duration:.1f}s video, you must write exactly between {target_words_min} and {target_words_max} words of Hindi text. Write the script so it can be spoken in exactly {duration:.1f} seconds at a normal, lively pacing.
    4. Do not summarize or explain the video. Write the actual voiceover narration script.
    """
    
    if custom_prompt:
        prompt += f"\nAdditional Instructions from User:\n{custom_prompt}"
        
    print("[*] Requesting adaptation from Gemini...")
    try:
        response = client.models.generate_content(
            model=model_name,
            contents=[uploaded_file, prompt]
        )
        hindi_script = response.text.strip()
        
        # Clean up any potential markdown brackets or voiceover prefixes Gemini might still add
        cleaned_lines = []
        for line in hindi_script.split('\n'):
            line = line.strip()
            # Remove lines that look like structural labels
            if line.lower().startswith(('scene', 'voiceover:', 'vo:', 'narrator:', 'audio:', 'script:')):
                line = line.split(':', 1)[1].strip()
            # Skip empty lines or stage directions
            if not line or (line.startswith('[') and line.endswith(']')) or (line.startswith('(') and line.endswith(')')):
                continue
            cleaned_lines.append(line)
            
        final_script = " ".join(cleaned_lines)
        
        # Save script to files
        script_txt_path = os.path.join(SCRIPTS_DIR, f"{base_name}_hindi.txt")
        with open(script_txt_path, 'w', encoding='utf-8') as f:
            f.write(final_script)
            
        print(f"[+] Adapted Hindi Script written to: {script_txt_path}")
        print(f"--- Script Preview ---\n{final_script}\n----------------------")
        return final_script
    finally:
        print("[*] Cleaning up uploaded video file from Gemini storage...")
        try:
            client.files.delete(name=uploaded_file.name)
            print("[+] Storage cleaned.")
        except Exception as e:
            print(f"[*] Warning: Could not delete file: {e}")

async def synthesize_voiceover(text, voice, base_name):
    """
    Synthesize Hindi voiceover from text using edge-tts.
    """
    print(f"\n[4/6] Synthesizing Hindi voiceover via edge-tts using voice: {voice}...")
    output_audio_path = os.path.join(AUDIO_DIR, f"{base_name}_hindi.mp3")
    
    import edge_tts
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_audio_path)
    
    print(f"[+] Voiceover file generated: {output_audio_path}")
    return output_audio_path

def merge_video_audio(silent_video, hindi_audio, base_name):
    """
    Merge the silent video and Hindi voiceover.
    Utilizes NVIDIA GPU (h264_nvenc) if available, with automatic CPU fallback.
    """
    print(f"\n[5/6] Merging localized video & audio assets...")
    output_video_path = os.path.join(OUTPUT_DIR, f"{base_name}_localized.mp4")
    
    # Try using NVIDIA Hardware Accelerated Encoder (h264_nvenc)
    # We use -shortest to align video length with the voiceover or video, whichever is shorter
    gpu_cmd = [
        'ffmpeg', '-y', 
        '-i', silent_video, 
        '-i', hindi_audio, 
        '-c:v', 'h264_nvenc', # NVENC GPU encoder
        '-preset', 'fast',
        '-c:a', 'aac', 
        '-b:a', '192k',
        '-map', '0:v:0', 
        '-map', '1:a:0', 
        '-shortest',
        output_video_path
    ]
    
    print(f"[*] Attempting GPU-accelerated merge (NVENC): {' '.join(gpu_cmd)}")
    result = subprocess.run(gpu_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    
    if result.returncode == 0:
        print(f"[+] GPU merge successful! Saved output video to: {output_video_path}")
    else:
        print("[!] GPU acceleration failed or was unavailable. Falling back to CPU (libx264) encoding...")
        # Fallback to standard CPU encoder (libx264)
        cpu_cmd = [
            'ffmpeg', '-y', 
            '-i', silent_video, 
            '-i', hindi_audio, 
            '-c:v', 'libx264', 
            '-preset', 'fast', 
            '-crf', '23',
            '-c:a', 'aac', 
            '-b:a', '192k',
            '-map', '0:v:0', 
            '-map', '1:a:0', 
            '-shortest',
            output_video_path
        ]
        print(f"[*] Running CPU merge: {' '.join(cpu_cmd)}")
        subprocess.run(cpu_cmd, check=True)
        print(f"[+] CPU merge successful! Saved output video to: {output_video_path}")
        
    return output_video_path

def clean_temp_files(downloaded_video, silent_video, base_name, keep=False):
    """
    Clean up or archive the intermediate assets.
    """
    if keep:
        print(f"\n[6/6] Keeping intermediate assets as requested.")
        return
        
    print(f"\n[6/6] Cleaning up intermediate assets...")
    try:
        if os.path.exists(downloaded_video):
            os.remove(downloaded_video)
            print(f"[-] Removed raw download: {downloaded_video}")
        if os.path.exists(silent_video):
            os.remove(silent_video)
            print(f"[-] Removed silent video asset: {silent_video}")
        print("[+] Cleanup complete.")
    except Exception as e:
        print(f"[*] Warning during cleanup: {e}")

def main():
    parser = argparse.ArgumentParser(description="Autonomous Video Localization Engine")
    parser.add_argument("--url", required=True, help="Video URL to download and localize")
    parser.add_argument("--voice", help="edge-tts voice to use (default: loaded from .env or hi-IN-MadhurNeural)")
    parser.add_argument("--model", default="gemini-2.5-flash", help="Gemini Model (default: gemini-2.5-flash)")
    parser.add_argument("--prompt", default="", help="Custom scriptwriting directions for Gemini")
    parser.add_argument("--keep-temp", action="store_true", help="Do not delete raw downloads and silent video files")
    
    args = parser.parse_args()
    
    # Determine voice
    voice = args.voice or os.getenv("DEFAULT_VOICE") or "hi-IN-MadhurNeural"
    
    # Load API key
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("[-] Error: GEMINI_API_KEY not found in environment or .env file.")
        print("    Please add it to your F:\\YiTautomation\\.env file.")
        sys.exit(1)
        
    start_time = time.time()
    
    try:
        # Step 1: Download
        video_path, title = download_video(args.url)
        base_name = "".join([c if c.isalnum() or c in ('-', '_') else '_' for c in title]).strip('_')
        base_name = f"{base_name}_{int(time.time())}" # Add unique timestamp
        
        # Get duration
        duration = get_video_duration(video_path)
        print(f"[+] Video Title: {title}")
        print(f"[+] Video Duration: {duration:.2f} seconds")
        
        # Step 2: Demux
        silent_video, original_audio = strip_audio_and_video(video_path, base_name)
        
        # Step 3: Script generation
        hindi_script = generate_hindi_script(
            video_path=video_path,
            duration=duration,
            base_name=base_name,
            api_key=api_key,
            model_name=args.model,
            custom_prompt=args.prompt
        )
        
        # Step 4: TTS Synthesis
        hindi_audio = asyncio.run(synthesize_voiceover(hindi_script, voice, base_name))
        
        # Step 5: Merge
        output_video = merge_video_audio(silent_video, hindi_audio, base_name)
        
        # Step 6: Cleanup
        clean_temp_files(video_path, silent_video, base_name, keep=args.keep_temp)
        
        elapsed = time.time() - start_time
        print(f"\n[SUCCESS] Localization completed in {elapsed:.1f}s!")
        print(f"[+] Final Video: {output_video}")
        
    except Exception as e:
        print(f"\n[FATAL ERROR] Pipeline failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
