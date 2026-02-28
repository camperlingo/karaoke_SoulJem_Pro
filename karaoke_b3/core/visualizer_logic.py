import os
import sys

class Visualizer:
    def __init__(self):
        self.enabled = True # Abilitato di default per gestire le opzioni
        self.show_viz_video = False
        self.bg_image = None
        
        # Preset leggeri (25 FPS) per non affaticare la CPU
        self.presets = {
            "default": "avectorscope=s=1280x720:mode=polar:draw=line:rc=255:gc=100:bc=0:rate=25",
            "waves": "showwaves=s=1280x720:mode=line:colors=white:r=25",
            "spectrum": "showspectrum=s=1280x720:mode=combined:color=fire:fps=25",
        }

        # --- GESTIONE PERCORSI (Preservata dal tuo file) ---
        if getattr(sys, 'frozen', False):
            base_path = sys._MEIPASS
            self.assets_dir = os.path.join(base_path, "assets")
        else:
            current_script_dir = os.path.dirname(os.path.abspath(__file__))
            project_root = os.path.abspath(os.path.join(current_script_dir, "..", ".."))
            self.assets_dir = os.path.join(project_root, "assets")

        self.logo_video = os.path.join(self.assets_dir, "logo_loop.mp4")
        self.viz_video = os.path.join(self.assets_dir, "visualizer_loop.mp4")

    def _is_audio_only(self, path: str) -> bool:
        if not path: return False
        return path.lower().endswith((".mp3", ".wav", ".flac", ".m4a", ".wma", ".aac"))

    # --- QUESTA È LA FUNZIONE CHE MANCAVA E CAUSAVA IL CRASH ---
    def get_options(self, path: str, is_radio: bool = False, preset: str = "default"):
        """
        Genera le opzioni per MPV.
        """
        # Se è Radio o Audio Puro -> Attiva Visualizer o Logo
        if is_radio or self._is_audio_only(path):
            
            # A. Visualizer (Onde sonore)
            if self.show_viz_video:
                filt = self.presets.get(preset, self.presets["default"])
                lavfi = f"[aid1]asplit[ao][v];[v]{filt}[vo]"
                return f'lavfi-complex="{lavfi}",force-window=yes'
            
            # B. Immagine Statica o Logo Video
            else:
                # Usa il logo loop se esiste, altrimenti niente
                video_to_use = self.bg_image if self.bg_image else self.logo_video
                if video_to_use and os.path.exists(video_to_use):
                    # Trucco: carichiamo il video come traccia esterna
                    path_esc = video_to_use.replace("'", "\\'")
                    return f'external-file="{path_esc}",force-window=yes'
            
            return 'force-window=yes'
        
        # Se è un video normale, non facciamo nulla
        return ''

    def toggle(self):
        self.show_viz_video = not self.show_viz_video
        return self.show_viz_video
