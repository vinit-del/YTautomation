# Autonomous Video Localization Engine

A lightweight, resource-efficient autonomous pipeline that downloads foreign short-form videos, adapts their context into a creative Hindi script using Gemini's multimodal API, generates a natural-sounding Hindi voiceover using `edge-tts` (Microsoft Azure Neural TTS), and merges them together using GPU-accelerated FFmpeg.

---

## 🛠️ Folder Structure
- **downloads/**: Raw downloaded videos.
- **assets/silent_videos/**: Silent video tracks extracted from downloads.
- **assets/hindi_audio/**: Generated Hindi voiceover files.
- **scripts/**: Written Hindi scripts adapted by Gemini.
- **output/**: Production-ready dubbed videos.

---

## 🚀 Setup & Execution (Web GUI Dashboard) - Recommended

We have built a modern Web GUI that is convenient for non-technical users. 

### 1. Launch the App
1. Go to your project folder `f:\YiTautomation`.
2. Double-click **[run_gui.bat](file:///run_gui.bat)**.
3. This opens a command window, refreshes the Windows PATH automatically, activates the virtual environment, and opens the dashboard in your default browser at `http://localhost:8501`.

### 2. Set Up API Key permanently
1. On the left sidebar under **Settings**, enter your **Gemini API Key**.
2. Keep the checkbox **"Save globally as permanent Windows Environment Variable"** checked.
3. Click **Save Settings**.
   *This permanently writes the API key to your Windows environment registry. You won't have to configure it ever again!*

### 3. Localize Videos
- **⚡ Direct Localizer tab**: Paste a URL (YouTube Shorts, Douyin, TikTok, etc.), customize prompt options, click **Translate & Localize**, watch the step-by-step progress, play the preview, and download the finished MP4!
- **📋 Queue Manager tab**: Paste multiple URLs, add them to the queue, and use the sidebar toggle **Start Background Daemon** to automatically process the list in the background.

---

## 💻 CLI Mode (For Technical Users)

If you prefer using the terminal:

### 1. Configure the API Key manually
Open the [.env](file:///.env) file in this directory and paste your Gemini API key:
```env
GEMINI_API_KEY=your_gemini_api_key_here
DEFAULT_VOICE=hi-IN-MadhurNeural
```

### 2. Activate the Environment
Open a PowerShell window in this directory (`f:\YiTautomation`) and run:
```powershell
# Refresh environment path in your current shell
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")

# Activate virtual environment
.venv\Scripts\Activate.ps1
```

### 3. Run Manually
```powershell
python localize.py --url "YOUR_VIDEO_URL"
```

*Optional arguments:*
- `--voice "hi-IN-SwararaNeural"`: Use the female voice (Swarara) instead of male (Madhur).
- `--prompt "Write the script like a comedy sketch"`: Give specific creative style instructions to Gemini.
- `--keep-temp`: Keep intermediate assets.

### 4. Run Queue Watcher Daemon
```powershell
python daemon.py
```
- Completed jobs are saved to `processed.txt`.
- Failed jobs are logged to `failed.txt`.
