import os
import sys
import time
import subprocess
import tkinter as tk
import socket  
from tkinter import messagebox, scrolledtext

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
# GESTIONE OBS (Launcher & Check)
# ==========================================================
def is_obs_running():
    """Controlla se il processo OBS è attivo."""
    try:
        output = subprocess.check_output('tasklist', shell=True).decode('utf-8', errors='ignore')
        return "obs64.exe" in output.lower() or "obs32.exe" in output.lower()
    except:
        return False

def wait_for_obs_connection(timeout=15):
    """
    APPROCCIO INTELLIGENTE:
    Invece di dormire X secondi, prova a connettersi alla porta WebSocket (4455).
    Appena risponde, dà il via libera.
    """
    print("[OBS LAUNCHER] In attesa che il Server WebSocket (porta 4455) sia pronto...")
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        try:
            # Tenta una connessione socket pura (molto veloce)
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1)
            result = sock.connect_ex(('127.0.0.1', 4455))
            sock.close()
            
            if result == 0:
                print(f"[OBS LAUNCHER] ✅ OBS Pronto in {round(time.time() - start_time, 2)} secondi!")
                return True # Connessione riuscita!
            else:
                time.sleep(1) # Riprova tra 1 secondo
        except:
            time.sleep(1)
            
    print("[OBS LAUNCHER] ⚠️ Timeout attesa OBS. Provo ad avviare comunque.")
    return False

def attempt_start_obs():
    print("[OBS LAUNCHER] Tentativo di avvio automatico...")
    possible_paths = [
        r"C:\Program Files\obs-studio\bin\64bit\obs64.exe",
        r"C:\Program Files (x86)\obs-studio\bin\64bit\obs64.exe",
        r"D:\Program Files\obs-studio\bin\64bit\obs64.exe"
    ]
    for path in possible_paths:
        if os.path.exists(path):
            try:
                working_dir = os.path.dirname(path)
                # Avvia OBS ridotto a icona
                subprocess.Popen([path, "--minimize-to-tray"], cwd=working_dir)
                print(f"[OBS LAUNCHER] Avviato da: {path}")
                return True
            except Exception as e:
                print(f"[OBS LAUNCHER] Errore avvio: {e}")
    return False

def show_obs_guide(parent):
    guide_win = tk.Toplevel(parent)
    guide_win.title("Guida Configurazione OBS & Soul Jem")
    guide_win.geometry("600x700")
    guide_win.config(bg="#1e1e1e")

    lbl_title = tk.Label(guide_win, text="GUIDA CONFIGURAZIONE OBS", 
                         font=("Arial", 16, "bold"), fg="#ffcc00", bg="#1e1e1e")
    lbl_title.pack(pady=10)

    text_area = scrolledtext.ScrolledText(guide_win, wrap=tk.WORD, font=("Consolas", 10), bg="#2d2d2d", fg="white")
    text_area.pack(expand=True, fill="both", padx=10, pady=5)

    guide_text = """
1. SCARICARE OBS STUDIO
-----------------------
Sito ufficiale: https://obsproject.com/download

2. ABILITARE WEBSOCKET (Fondamentale!)
--------------------------------------
- Apri OBS.
- Vai su "Strumenti" -> "Impostazioni WebSocket".
- Spunta "Abilita Server WebSocket".
- Porta Server: 4455.
- Password: (Lascia vuoto).
- Clicca "Applica".

3. CREARE LE SCENE (Nomi esatti)
--------------------------------
- SCENA_KARAOKE : Contiene la "Cattura Finestra" (Finestra Video MPV).
- SCENA_IDLE    : Contiene il tuo logo o sfondo radio.
- SCENA_CAMERA  : Contiene la tua webcam.

4. ASSOCIARE TASTI RAPIDI (HOTKEYS)
-----------------------------------
Vai su "File" -> "Impostazioni" -> "Scorciatoie" (Hotkeys).
- Passa alla scena "SCENA_KARAOKE" -> Premi F1
- Passa alla scena "SCENA_CAMERA"  -> Premi F2
- Passa alla scena "SCENA_BROWSER" -> Premi F3
- Passa alla scena "SCENA_IDLE"    -> Premi F4
    """
    
    text_area.insert(tk.END, guide_text)
    text_area.config(state="disabled")

    tk.Button(guide_win, text="Ho Capito - Chiudi", bg="#007acc", fg="white", 
              font=("Arial", 11, "bold"), command=guide_win.destroy).pack(pady=10, fill="x", padx=20)


def show_obs_missing_popup(root):
    popup = tk.Toplevel(root)
    popup.title("ATTENZIONE - SISTEMA VIDEO")
    popup.geometry("520x280")
    popup.config(bg="#2b2b2b")
    try:
        x = root.winfo_screenwidth() // 2 - 260
        y = root.winfo_screenheight() // 2 - 140
        popup.geometry(f"+{x}+{y}")
    except: pass
    popup.grab_set()
    tk.Label(popup, text="⚠️", font=("Arial", 40), bg="#2b2b2b", fg="#ffcc00").pack(pady=(15, 0))
    tk.Label(popup, text="OBS Studio non rilevato!", font=("Arial", 16, "bold"), bg="#2b2b2b", fg="white").pack()
    tk.Label(popup, text="Per la massima esperienza (Testi, Logo, Regia),\nOBS Studio deve essere installato e avviato.", font=("Arial", 10), bg="#2b2b2b", fg="#cccccc", justify="center").pack(pady=10)
    btn_frame = tk.Frame(popup, bg="#2b2b2b")
    btn_frame.pack(pady=20)
    tk.Button(btn_frame, text="ℹ️ INFO & GUIDA", bg="#17a2b8", fg="white", width=16, font=("Arial", 10, "bold"), command=lambda: show_obs_guide(popup)).pack(side="left", padx=10)
    tk.Button(btn_frame, text="AVVIA APP ➤", bg="#28a745", fg="white", width=16, font=("Arial", 10, "bold"), command=popup.destroy).pack(side="left", padx=10)
    root.wait_window(popup)

# ==========================================================
# MAIN
# ==========================================================
def main():
    root = tk.Tk()
    root.title("KARAOKE CLEAN PROFESSIONAL")
    try:
        # Usa resource_path per trovarla anche dopo l'installazione
        root.iconbitmap(resource_path("assets/icona_karaoke.ico"))
    except:
        pass # Se non la trova, usa quella di default senza crashare
    root.configure(bg='#111')
    root.withdraw() 

    # --- CONTROLLO E AVVIO INTELLIGENTE ---
    obs_was_running = is_obs_running() # Ricordiamo se era già aperto
    
    if not obs_was_running:
        launched = attempt_start_obs()
        if launched:
            # FIX 1: Attesa Intelligente (Ping alla porta 4455)
            wait_for_obs_connection(timeout=15)
        
        # Doppio controllo
        if not is_obs_running():
            root.deiconify()
            show_obs_missing_popup(root)
            root.withdraw() 
        else:
            print("[SISTEMA] OBS rilevato e attivo.")
    else:
        print("[SISTEMA] OBS era già attivo. Saltata procedura avvio.")

    root.deiconify()
    if sys.platform.startswith('linux'):
        root.attributes('-zoomed', True)
    else:
        root.state('zoomed')

    bg_music = BackgroundManager()
    player = KaraokePlayer()
    processor = MediaLogic(None)
    app_gui = MainWindow(root, player, processor, bg_music)
    
    processor.mw = app_gui
    player.mw = app_gui

    # FIX PERCORSO LOGO: Diciamo alla GUI dove trovare il logo
    # Questo è il pezzo fondamentale per l'EXE
    if hasattr(app_gui, 'logo_path'):
         app_gui.logo_path = resource_path("assets/logo_loop.mp4")

    root.lift()

    def on_closing():
        print("\n[SISTEMA] Chiusura di sicurezza in corso...")
        try:
            if hasattr(app_gui, 'stop_karaoke_video'):
                app_gui.stop_karaoke_video(shutdown=True)
            if bg_music: 
                bg_music.is_playing = False
                bg_music.stop()
            if player: 
                player.cleanup()
            
            # --- FIX 2: CHIUSURA GENTILE (NO /F) ---
            print("[SISTEMA] Chiusura OBS Studio...")
            
            subprocess.call(["taskkill", "/IM", "obs64.exe"], stderr=subprocess.DEVNULL)
            subprocess.call(["taskkill", "/IM", "obs32.exe"], stderr=subprocess.DEVNULL)
            
            print("[SISTEMA] Risorse rilasciate. Arrivederci!")
        except Exception as e:
            print(f"[ERRORE] Durante la chiusura: {e}")
        finally:
            try:
                root.quit()
                root.destroy()
            except: pass
            os._exit(0)

    root.protocol("WM_DELETE_WINDOW", on_closing)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        on_closing()

if __name__ == "__main__":
    main()