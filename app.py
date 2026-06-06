import os
import sys
import time
import asyncio
import subprocess
import threading
import streamlit as st

# Add workspace directory to path
WORKSPACE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.append(WORKSPACE_DIR)

# Import local modules
try:
    import localize
except ImportError:
    pass

st.set_page_config(
    page_title="Video Localization Dashboard",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Helper: Load configuration from .env
def load_config():
    config = {
        "GEMINI_API_KEY": "",
        "DEFAULT_VOICE": "hi-IN-MadhurNeural",
        "DEFAULT_MODEL": "gemini-2.5-flash",
        "USE_GPU": "True"
    }
    if os.path.exists(".env"):
        with open(".env", "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    config[k.strip()] = v.strip()
    return config

# Helper: Save configuration to .env and optionally to Windows registry
def save_config(config, save_globally=False):
    # Read existing lines to preserve comments if possible
    lines = []
    keys_written = set()
    if os.path.exists(".env"):
        with open(".env", "r", encoding="utf-8") as f:
            lines = f.readlines()

    new_lines = []
    for line in lines:
        stripped = line.strip()
        if "=" in stripped and not stripped.startswith("#"):
            k = stripped.split("=", 1)[0].strip()
            if k in config:
                new_lines.append(f"{k}={config[k]}\n")
                keys_written.add(k)
                continue
        new_lines.append(line)

    # Add any keys that weren't in the original file
    for k, v in config.items():
        if k not in keys_written:
            new_lines.append(f"{k}={v}\n")

    with open(".env", "w", encoding="utf-8") as f:
        f.writelines(new_lines)

    # Force reloading environment variables for the current running process
    for k, v in config.items():
        os.environ[k] = v
    print("[+] Configuration saved to .env")

    # If requested, save to Windows User Registry permanently
    if save_globally:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "GEMINI_API_KEY", 0, winreg.REG_SZ, config.get("GEMINI_API_KEY", ""))
            print("[+] Saved GEMINI_API_KEY permanently to Windows User Environment registry.")
        except Exception as e:
            print(f"[-] Failed to save environment variable globally: {e}")

# Helper: Windows Daemon process checks
PID_FILE = os.path.join(WORKSPACE_DIR, 'daemon.pid')

def check_pid_active(pid):
    try:
        # Run tasklist to see if the process exists in Windows
        result = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True)
        return str(pid) in result.stdout
    except Exception:
        return False

def get_daemon_status():
    if not os.path.exists(PID_FILE):
        return False, None
    try:
        with open(PID_FILE, 'r') as f:
            pid = int(f.read().strip())
        if check_pid_active(pid):
            return True, pid
    except Exception:
        pass
    return False, None

def start_daemon():
    running, pid = get_daemon_status()
    if running:
        return True, pid
    
    daemon_script = os.path.join(WORKSPACE_DIR, 'daemon.py')
    python_exe = sys.executable
    
    # Spawn daemon.py in a background process
    # We use subprocess.Popen with creationflags to run it cleanly in Windows background
    # CREATE_NO_WINDOW = 0x08000000
    try:
        p = subprocess.Popen(
            [python_exe, daemon_script],
            creationflags=0x08000000,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=WORKSPACE_DIR
        )
        with open(PID_FILE, 'w') as f:
            f.write(str(p.pid))
        return True, p.pid
    except Exception as e:
        st.error(f"Failed to start daemon: {e}")
        return False, None

def stop_daemon():
    running, pid = get_daemon_status()
    if not running:
        return True
    try:
        # Force terminate the process tree (T) on Windows
        subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], capture_output=True)
        if os.path.exists(PID_FILE):
            os.remove(PID_FILE)
        return True
    except Exception as e:
        st.error(f"Failed to stop daemon: {e}")
        return False

# CSS styling for modern visuals
st.markdown("""
<style>
    .reportview-container {
        background-color: #0e1117;
    }
    .main-title {
        font-size: 2.5rem;
        font-weight: 700;
        color: #FF4B4B;
        margin-bottom: 0.2rem;
    }
    .sub-title {
        font-size: 1.1rem;
        color: #8a8d9a;
        margin-bottom: 2rem;
    }
    .status-box {
        padding: 1rem;
        border-radius: 0.5rem;
        margin-bottom: 1rem;
        border: 1px solid #30363d;
    }
    .card {
        padding: 1.5rem;
        border-radius: 0.8rem;
        background-color: #161b22;
        border: 1px solid #30363d;
        margin-bottom: 1.5rem;
    }
</style>
""", unsafe_allow_html=True)

# Main UI layout
st.markdown('<div class="main-title">🎬 Hindi Video Localizer</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-title">Fully Autonomous Event-Driven Video Localization Engine</div>', unsafe_allow_html=True)

config = load_config()

# Sidebar - Settings Panel (Permanent API key and options configuration)
with st.sidebar:
    st.image("https://img.icons8.com/color/96/000000/video-playlist.png", width=80)
    st.header("⚙️ Settings")
    st.caption("Configurations are saved permanently in the `.env` file.")
    
    api_key_input = st.text_input(
        "Gemini API Key", 
        value=config.get("GEMINI_API_KEY", ""), 
        type="password", 
        help="Required for visual context translation."
    )
    
    voice_options = {
        "hi-IN-MadhurNeural (Male)": "hi-IN-MadhurNeural",
        "hi-IN-SwararaNeural (Female)": "hi-IN-SwararaNeural",
        "hi-IN-DivyanshuNeural (Male)": "hi-IN-DivyanshuNeural",
        "hi-IN-AnanyaNeural (Female)": "hi-IN-AnanyaNeural"
    }
    default_voice_idx = list(voice_options.values()).index(config.get("DEFAULT_VOICE", "hi-IN-MadhurNeural"))
    voice_input = st.selectbox("Default TTS Voice", options=list(voice_options.keys()), index=default_voice_idx)
    
    model_options = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]
    default_model_idx = model_options.index(config.get("DEFAULT_MODEL", "gemini-2.5-flash")) if config.get("DEFAULT_MODEL") in model_options else 0
    model_input = st.selectbox("Gemini Model", options=model_options, index=default_model_idx)
    
    use_gpu_input = st.toggle("Use NVIDIA GPU Acceleration (NVENC)", value=(config.get("USE_GPU", "True") == "True"))
    save_globally_input = st.checkbox("Save globally as permanent Windows Environment Variable", value=True, help="Saves the key to Windows HKCU registry so it is permanently available across all tools and terminals.")
    
    if st.button("💾 Save Settings", use_container_width=True):
        config_to_save = {
            "GEMINI_API_KEY": api_key_input,
            "DEFAULT_VOICE": voice_options[voice_input],
            "DEFAULT_MODEL": model_input,
            "USE_GPU": "True" if use_gpu_input else "False"
        }
        save_config(config_to_save, save_globally=save_globally_input)
        if save_globally_input:
            st.success("Settings saved to .env and permanent Windows environment variables successfully!")
        else:
            st.success("Settings saved to .env successfully!")
        
    st.write("---")
    
    # Daemon Control Panel in Sidebar
    st.header("🤖 Background Daemon")
    daemon_active, daemon_pid = get_daemon_status()
    
    if daemon_active:
        st.success(f"Status: RUNNING (PID: {daemon_pid})")
        if st.button("🛑 Stop Background Daemon", type="secondary", use_container_width=True):
            if stop_daemon():
                st.info("Background daemon stopped.")
                st.rerun()
    else:
        st.error("Status: STOPPED")
        if st.button("🚀 Start Background Daemon", type="primary", use_container_width=True):
            if start_daemon():
                st.success("Background daemon started successfully!")
                st.rerun()

# Layout tabs
tab_direct, tab_queue = st.tabs(["⚡ Direct Localizer", "📋 Queue Manager"])

# 1. TAB: Direct Localizer
with tab_direct:
    st.markdown('<div class="card"><h3>🎬 Run Localization Directly</h3></div>', unsafe_allow_html=True)
    
    if not api_key_input:
        st.warning("Please configure and save your Gemini API Key in the Sidebar first!")

    # --- Douyin/TikTok Cookie Status ---
    cookies_file = os.path.join(WORKSPACE_DIR, "cookies.txt")
    with st.expander("🍪 Douyin / TikTok Cookie Status (required for Chinese videos)", expanded=False):
        if os.path.exists(cookies_file):
            st.success("cookies.txt found — Douyin downloads will use this file.")
            fsize = os.path.getsize(cookies_file)
            st.caption(f"File: {cookies_file} ({fsize:,} bytes)")
        else:
            st.warning("No cookies.txt found. Douyin will attempt to use your Chrome browser cookies automatically.")
            st.markdown("""
**If downloads from Douyin / TikTok fail with a cookies error, follow these steps:**

1. Install the **[Get cookies.txt LOCALLY](https://chrome.google.com/webstore/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc)** Chrome extension  
2. Open **[https://www.douyin.com](https://www.douyin.com)** in Chrome (no account login needed — just load any video page)  
3. Click the extension icon → **Export** → Save the file  
4. Rename/move it to: `F:\\YiTautomation\\cookies.txt`  
5. Re-run the localization — it will be picked up automatically  

> **Tip:** You don't need to log in. Just visiting Douyin creates the session cookies that yt-dlp needs.
            """)
            if st.button("Check for cookies.txt now", key="recheck_cookies"):
                if os.path.exists(cookies_file):
                    st.success("cookies.txt found!")
                else:
                    st.error("Still not found at: F:\\YiTautomation\\cookies.txt")

        
    video_url = st.text_input("Enter video URL (e.g. YouTube Shorts, TikTok, Douyin link):", placeholder="https://youtube.com/shorts/...")
    
    col1, col2 = st.columns(2)
    with col1:
        custom_voice = st.selectbox("Override TTS Voice", options=list(voice_options.keys()), key="direct_voice")
        keep_temp_files = st.checkbox("Keep intermediate files (downloads & silent video assets)", value=False)
    with col2:
        custom_prompt = st.text_area("Custom instructions for script adaptation (Optional)", placeholder="e.g. Make it sound like a funny commentary, add jokes about food, etc.")
        
    if st.button("🚀 Translate & Localize", type="primary", disabled=not api_key_input):
        if not video_url:
            st.error("Please enter a video URL!")
        else:
            # Main localization thread
            status_container = st.status("Initializing localization pipeline...", expanded=True)
            
            # Helper to run the localization inside Streamlit showing progress
            def run_localization_ui():
                try:
                    # 1. Download
                    status_container.update(label="[1/5] Ingesting video (yt-dlp)...", state="running")
                    video_path, title = localize.download_video(video_url)
                    base_name = "".join([c if c.isalnum() or c in ('-', '_') else '_' for c in title]).strip('_')
                    base_name = f"{base_name}_{int(time.time())}"
                    
                    # 2. Get duration and demux
                    status_container.update(label="[2/5] Demuxing audio and video streams...", state="running")
                    duration = localize.get_video_duration(video_path)
                    silent_video, original_audio = localize.strip_audio_and_video(video_path, base_name)
                    
                    # 3. Gemini Visual Script Adaptation
                    status_container.update(label="[3/5] Querying Gemini for script adaptation...", state="running")
                    hindi_script = localize.generate_hindi_script(
                        video_path=video_path,
                        duration=duration,
                        base_name=base_name,
                        api_key=api_key_input,
                        model_name=model_input,
                        custom_prompt=custom_prompt
                    )
                    
                    # 4. Speech Synthesis
                    status_container.update(label="[4/5] Synthesizing Hindi neural voiceover...", state="running")
                    hindi_audio = asyncio.run(localize.synthesize_voiceover(
                        text=hindi_script, 
                        voice=voice_options[custom_voice], 
                        base_name=base_name
                    ))
                    
                    # 5. Merge
                    status_container.update(label="[5/5] Rendering final localized video...", state="running")
                    output_video = localize.merge_video_audio(silent_video, hindi_audio, base_name)
                    
                    # Clean intermediate
                    localize.clean_temp_files(video_path, silent_video, base_name, keep=keep_temp_files)
                    
                    status_container.update(label="✨ Video Localized Successfully!", state="complete")
                    
                    # Display results
                    st.success(f"Successfully created: {title}")
                    
                    # Load script
                    script_txt_path = os.path.join(localize.SCRIPTS_DIR, f"{base_name}_hindi.txt")
                    if os.path.exists(script_txt_path):
                        with open(script_txt_path, 'r', encoding='utf-8') as f:
                            saved_script = f.read()
                        st.subheader("📝 Generated Hindi Script")
                        st.text_area("Adapted script", value=saved_script, height=120, disabled=True)
                    
                    # Video player
                    if os.path.exists(output_video):
                        st.subheader("📺 Localized Video Preview")
                        st.video(output_video)
                        
                        # Download button
                        with open(output_video, "rb") as f:
                            st.download_button(
                                label="📥 Download Localized MP4",
                                data=f,
                                file_name=f"{base_name}_localized.mp4",
                                mime="video/mp4",
                                use_container_width=True
                            )
                except Exception as e:
                    status_container.update(label="❌ Localization Failed!", state="error")
                    st.error(f"Error details: {e}")
            
            run_localization_ui()

# 2. TAB: Queue Manager
with tab_queue:
    st.markdown('<div class="card"><h3>📋 Queue Management</h3></div>', unsafe_allow_html=True)
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        # Add to queue form
        st.subheader("➕ Add Videos to Queue")
        url_queue_input = st.text_area("Paste video URLs (one per line):", height=150, placeholder="https://...\nhttps://...")
        if st.button("Add URLs to Queue", type="primary"):
            urls = [line.strip() for line in url_queue_input.split('\n') if line.strip()]
            if not urls:
                st.error("No valid URLs entered.")
            else:
                queue_path = os.path.join(WORKSPACE_DIR, 'queue.txt')
                # Append to queue
                with open(queue_path, 'a', encoding='utf-8') as f:
                    for url in urls:
                        f.write(f"{url}\n")
                st.success(f"Added {len(urls)} URLs to queue!")
                st.rerun()

        # Display Pending Queue
        st.subheader("⏳ Current Pending Queue")
        queue_path = os.path.join(WORKSPACE_DIR, 'queue.txt')
        if os.path.exists(queue_path):
            with open(queue_path, 'r', encoding='utf-8') as f:
                pending_urls = [line.strip() for line in f if line.strip() and not line.strip().startswith('#')]
            
            if pending_urls:
                st.write(f"Total Pending: **{len(pending_urls)}**")
                st.code("\n".join(pending_urls), language="text")
                if st.button("🗑️ Clear Queue", type="secondary"):
                    with open(queue_path, 'w', encoding='utf-8') as f:
                        f.write("# Add video URLs here (one per line) to process them automatically.\n")
                    st.success("Queue cleared!")
                    st.rerun()
            else:
                st.info("Queue is empty. Add URLs above or start the background daemon to process them!")
        else:
            st.info("No queue file found. Add URLs above to create one.")

    with col2:
        # Processing Logs
        st.subheader("📈 Status & Logs")
        
        # Daemon Indicator
        if daemon_active:
            st.markdown("🟢 **Daemon Status:** Running")
        else:
            st.markdown("🔴 **Daemon Status:** Stopped (Enable in sidebar to auto-process queue)")
            
        # Success Logs
        st.write("---")
        st.write("✔️ **Completed Conversions:**")
        processed_path = os.path.join(WORKSPACE_DIR, 'processed.txt')
        if os.path.exists(processed_path):
            with open(processed_path, 'r', encoding='utf-8') as f:
                successes = f.readlines()
            if successes:
                for s in successes[-8:]:  # Show last 8 successes
                    st.caption(s.strip())
            else:
                st.caption("No completed localizations yet.")
        else:
            st.caption("No completed localizations yet.")
            
        # Failed Logs
        st.write("---")
        st.write("❌ **Failed Conversions:**")
        failed_path = os.path.join(WORKSPACE_DIR, 'failed.txt')
        if os.path.exists(failed_path):
            with open(failed_path, 'r', encoding='utf-8') as f:
                failures = f.readlines()
            if failures:
                for fail in failures[-5:]:  # Show last 5 failures
                    st.caption(fail.strip())
            else:
                st.caption("No failures.")
        else:
            st.caption("No failures.")
