import subprocess
import os
import shutil
import platform
from karaoke_b3.core.logger import info

class BrowserController:
    def __init__(self):
        # Su Windows usiamo una cartella locale nel profilo utente
        self.profile = os.path.join(os.environ['LOCALAPPDATA'], "SoulJem_BrowserProfile")
        self.process = None

    def _get_browser_executable(self):
        """Trova Chrome o Edge su Windows."""
        # Percorsi comuni Windows
        paths = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"
        ]
        for p in paths:
            if os.path.exists(p):
                return p
        return None

    def launch_video(self, url):
        """STATO 2: Apre l'unica finestra video per OBS (Windows Safe)."""
        self.close_video()
        
        exe = self._get_browser_executable()
        if not exe:
            info("[ERRORE] Nessun browser (Chrome/Edge) trovato!")
            return

        # Flag per Windows
        flags = [
            exe,
            f"--user-data-dir={self.profile}",
            "--new-window",
            "--no-first-run",
            "--app=" + url,
            "--start-maximized",
            "--force-renderer-accessibility" # Aiuta l'automazione su Windows
        ]
        
        self.process = subprocess.Popen(flags)
        info(f"[BROWSER] Video lanciato: {url}")

    def close_video(self):
        """Chiude il browser in modo sicuro su Windows."""
        if self.process:
            try:
                self.process.terminate()
            except: pass
            self.process = None