import os
import sys

class Visualizer:
    def __init__(self):
        # Stato: False = Logo/Immagine, True = Visualizer (Video Loop)
        self.show_viz_video = False
        self.bg_image = None
        
        # Compatibilità con la gui (alias di show_viz_video)
        self.enabled = False 

        # --- FIX DEFINITIVO PERCORSI (EXE-COMPATIBILE) ---
        if getattr(sys, 'frozen', False):
            # Se siamo dentro un EXE (cartella temporanea _MEIPASS)
            base_path = sys._MEIPASS
            # In EXE onedir/onefile, 'assets' è alla radice di _MEIPASS
            self.assets_dir = os.path.join(base_path, "assets")
        else:
            # Se siamo in sviluppo (Python normale)
            current_script_dir = os.path.dirname(os.path.abspath(__file__))
            # Risaliamo alla root del progetto
            project_root = os.path.abspath(os.path.join(current_script_dir, "..", ".."))
            self.assets_dir = os.path.join(project_root, "assets")

        # 4. Definisce i file finali
        self.logo_video = os.path.join(self.assets_dir, "logo_loop.mp4")
        self.viz_video = os.path.join(self.assets_dir, "visualizer_loop.mp4")

        # DEBUG CRUCIALE: Stampa dove sta cercando i file
        print(f"[VIZ INIT] Assets Dir: {self.assets_dir}")
        print(f"[VIZ INIT] Logo Path: {self.logo_video}")
        
        # Verifica esistenza fisica
        if not os.path.exists(self.logo_video):
            print(f"[VIZ ALARM] IL FILE LOGO NON ESISTE! Cercato in: {self.logo_video}")

    def toggle(self):
        """Alterna tra Logo e Video Visualizer."""
        self.show_viz_video = not self.show_viz_video
        self.enabled = self.show_viz_video # Tienili sincronizzati
        return self.show_viz_video

    def get_current_video(self):
        """Restituisce il percorso del video o dell'immagine da usare."""
        
        # 1. Se è attivo il Visualizer (Modalità "Discoteca")
        if self.show_viz_video and os.path.exists(self.viz_video):
            return self.viz_video
        
        # 2. Se c'è un'immagine di sfondo personalizzata (Logo Statico scelto da te)
        if self.bg_image and os.path.exists(self.bg_image):
            return self.bg_image
        
        # 3. Fallback standard sul video logo di default
        # NOTA: Qui restituiamo il path anche se non esiste, 
        # perché le funzioni chiamanti (player.py) ora sanno gestire i path EXE
        return self.logo_video