import os
import subprocess

class BrowserController:
    def __init__(self):
        self.process = None

    def launch_video(self, url):
        print(f"[BROWSER] Lancio URL: {url}")
        # Su Linux usiamo Chromium o Firefox in modalità kiosk se possibile
        try:
            cmd = ["chromium-browser", "--kiosk", "--app=" + url, "--new-window"]
            # Fallback se non trova chromium
            if os.system("which chromium-browser > /dev/null") != 0:
                cmd = ["xdg-open", url]
            
            subprocess.Popen(cmd, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        except Exception as e:
            print(f"[BROWSER ERROR] {e}")

    def close_video(self):
        print("[BROWSER] Chiusura browser richiesta")
        try:
            os.system("pkill -f chromium")
            os.system("pkill -f chrome")
        except: pass
