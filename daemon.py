#!/usr/bin/env python
"""
Autonomous Video Localization Daemon (daemon.py)
-----------------------------------------------
Monitors a 'queue.txt' file in the workspace. Whenever a URL is added,
the daemon pops it, runs the localization pipeline, and logs the result.
"""

import os
import sys
import time
import subprocess
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

WORKSPACE_DIR = os.path.dirname(os.path.abspath(__file__))
QUEUE_FILE = os.path.join(WORKSPACE_DIR, 'queue.txt')
PROCESSED_FILE = os.path.join(WORKSPACE_DIR, 'processed.txt')
FAILED_FILE = os.path.join(WORKSPACE_DIR, 'failed.txt')
LOCALIZE_SCRIPT = os.path.join(WORKSPACE_DIR, 'localize.py')
PYTHON_EXE = sys.executable

def setup_files():
    """Ensure queue and status logs exist."""
    if not os.path.exists(QUEUE_FILE):
        with open(QUEUE_FILE, 'w', encoding='utf-8') as f:
            f.write("# Add video URLs here (one per line) to process them automatically.\n")
        print(f"[+] Created empty queue file: {QUEUE_FILE}")
        
    for path in [PROCESSED_FILE, FAILED_FILE]:
        if not os.path.exists(path):
            open(path, 'a').close()

def get_next_job():
    """
    Reads the first valid URL from queue.txt, removes it from the queue,
    and returns it.
    """
    if not os.path.exists(QUEUE_FILE):
        return None
        
    with open(QUEUE_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()
        
    if not lines:
        return None
        
    url = None
    remaining_lines = []
    found_job = False
    
    for line in lines:
        stripped = line.strip()
        if not found_job and stripped and not stripped.startswith('#'):
            # Found the first valid URL
            url = stripped
            found_job = True
        else:
            remaining_lines.append(line)
            
    # Rewrite queue without the popped URL
    if found_job:
        with open(QUEUE_FILE, 'w', encoding='utf-8') as f:
            f.writelines(remaining_lines)
            
    return url

def log_result(file_path, url, status, detail=""):
    """Log job outcome with a timestamp."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(file_path, 'a', encoding='utf-8') as f:
        f.write(f"[{timestamp}] {status} | URL: {url} | {detail}\n")

def run_job(url):
    """Run localize.py in a subprocess with the given URL."""
    print(f"\n[DAEMON] Starting job: {url}")
    timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # Run the core localize.py script
    cmd = [PYTHON_EXE, LOCALIZE_SCRIPT, "--url", url]
    try:
        # We inherit environment and path from the current python process
        result = subprocess.run(cmd, stdout=sys.stdout, stderr=sys.stderr)
        
        if result.returncode == 0:
            print(f"[DAEMON] Job Succeeded: {url}")
            log_result(PROCESSED_FILE, url, "SUCCESS")
        else:
            print(f"[DAEMON] Job Failed: {url} (Exit Code: {result.returncode})")
            log_result(FAILED_FILE, url, "FAILED", f"Exit code {result.returncode}")
    except Exception as e:
        print(f"[DAEMON] Error executing job: {e}")
        log_result(FAILED_FILE, url, "ERROR", str(e))

def main():
    print("=" * 60)
    print("      AUTONOMOUS VIDEO LOCALIZATION DAEMON RUNNING")
    print(f"      Workspace: {WORKSPACE_DIR}")
    print(f"      Monitoring Queue: {QUEUE_FILE}")
    print("=" * 60)
    
    setup_files()
    
    idle_counter = 0
    poll_interval = 5 # seconds
    
    while True:
        try:
            url = get_next_job()
            if url:
                idle_counter = 0
                run_job(url)
            else:
                idle_counter += 1
                # Print a heartbeat message every 2 minutes (24 iterations at 5s)
                if idle_counter % 24 == 0:
                    print(f"[DAEMON] Heartbeat: Idle... monitoring queue.txt (Total idle time: {idle_counter * poll_interval}s)")
                
                time.sleep(poll_interval)
        except KeyboardInterrupt:
            print("\n[DAEMON] Shutting down. Bye!")
            break
        except Exception as e:
            print(f"[DAEMON] Unexpected error in main loop: {e}")
            time.sleep(poll_interval)

if __name__ == "__main__":
    main()
