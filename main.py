import os
import sys
import subprocess
import tkinter as tk
from tkinter import messagebox

# ==========================================================
# 1. FUNZIONE MAGICA PER LE RISORSE (EXE COMPATIBILE)
# ==========================================================
def resource_path(relative_path):
    """Ottiene il percorso assoluto, funzionante sia per dev che per PyInstaller exe."""
    try:
        # PyInstaller crea una cartella temporanea _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)

# --- CONFIGURAZIONE PERCORSI SISTEMA ---
# Forza la directory corrente come root per i moduli
current_dir = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, 'frozen', False):
    # Se siamo in un EXE, la root è la cartella dell'eseguibile
    current_dir = os.path.dirname(sys.executable)

sys.path.insert(0, os.path.join(current_dir, 'karaoke_b3'))
# Aggiungi al PATH di sistema la cartella dell'app (per trovare mpv.dll, ffmpeg, ecc.)
os.environ["PATH"] = current_dir + os.pathsep + os.environ["PATH"]

os.environ['TK_SILENCE_DEPRECATION'] = '1'
if sys.platform.startswith('linux'):
    os.environ['GDK_BACKEND'] = 'x11'

# IMPORTAZIONE MODULI
try:
    from karaoke_b3.core.player import KaraokePlayer
    from karaoke_b3.core.bg_manager import BackgroundManager
    from karaoke_b3.core.media_logic import MediaLogic
    from karaoke_b3.gui.main_window import MainWindow
except ImportError as e:
    # Se fallisce l'import, mostra un popup (vitale per debug exe)
    try:
        tk.messagebox.showerror("Errore Avvio", f"Errore critico importazione:\n{e}")
    except:
        print(f"ERRORE CRITICO DI CARICAMENTO: {e}")
    sys.exit(1)

# ==========================================================
# MAIN
# ==========================================================
def main():
    root = tk.Tk()
    root.title("KARAOKE CLEAN PROFESSIONAL")
    try:
        root.iconbitmap(resource_path("assets/icona_karaoke.ico"))
    except:
        pass 
    root.configure(bg='#111')
    
    # Avvio diretto senza controlli OBS
    if sys.platform.startswith('linux'):
        root.attributes('-zoomed', True)
    else:
        root.state('zoomed')

    # Inizializzazione Core
    bg_music = BackgroundManager()
    player = KaraokePlayer()
    processor = MediaLogic(None)
    
    # Avvio GUI Principale
    app_gui = MainWindow(root, player, processor, bg_music)
    
    # Collegamenti incrociati
    processor.mw = app_gui
    player.mw = app_gui

    # Setup Logo
    if hasattr(app_gui, 'logo_path'):
         app_gui.logo_path = resource_path("assets/logo_loop.mp4")

    def on_closing():
        print("\n[SISTEMA] Chiusura di sicurezza in corso...")
        try:
            # 1. Ferma GUI e Motori
            if hasattr(app_gui, 'on_closing'):
                app_gui.on_closing() # Chiude audio process, pygame, ecc.
            
            # 2. Ferma Radio
            if bg_music: 
                bg_music.is_playing = False
                bg_music.stop()
            
            # 3. Ferma Player Video
            if player: 
                player.cleanup()
            
            # 4. Pulizia Processi Esterni (Browser, MPV residui)
            subprocess.call(["pkill", "-f", "chromium"], stderr=subprocess.DEVNULL)
            subprocess.call(["killall", "-9", "mpv"], stderr=subprocess.DEVNULL)
            
            print("[SISTEMA] Risorse rilasciate. Arrivederci!")
        except Exception as e:
            print(f"[ERRORE] Durante la chiusura: {e}")
        finally:
            try:
                root.destroy()
            except: pass
            sys.exit(0)

    root.protocol("WM_DELETE_WINDOW", on_closing)
    
    try:
        root.mainloop()
    except KeyboardInterrupt:
        on_closing()

if __name__ == "__main__":
    main()
