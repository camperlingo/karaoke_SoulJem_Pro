import os
import tkinter as tk
import random
from tkinter import filedialog, messagebox, scrolledtext
import requests
from io import BytesIO
from PIL import Image, ImageTk
import threading
from tkinter import filedialog
import json
import time
import sys
import subprocess

# Import dei componenti dell'architettura interna
from .obs_manager import OBSAutomation
from .midi_lyrics import MidiLyricsPopup
from karaoke_b3.core.midi_engine import MidiEngine
from .midi_mixer import MidiMixerPopup
from .midi_player import MidiPlayer
from .midi_visualizer import MidiVisualizerPopup
from .singer_popup import SingerPopup
from karaoke_b3.core.youtube_handler import search_youtube
from .ui_layout import UILayout
from .playlist_view import PlaylistView
from .actions import WindowActions
from .playlist_logic import PlaylistLogic
from karaoke_b3.core.media_logic import MediaLogic
from .scanner import LocalScanner
from .playlist_manager import PlaylistManager
from karaoke_b3.core.browser_controller import BrowserController
from karaoke_b3.core.obs_controller import OBSController
from karaoke_b3.core.mirror_controller import MirrorController
try:
    from karaoke_b3.core.midi_player_logic import MidiPlayerLogic
except ImportError:
    # Fallback per sviluppo
    import sys
    sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'core'))
    from midi_player_logic import MidiPlayerLogic
# -----------------------------

# --- CLASSE TOOLTIP (Per i suggerimenti al passaggio del mouse) ---
class ToolTip(object):
    def __init__(self, widget, text='widget info'):
        self.waittime = 500     # millisecondi di attesa
        self.wraplength = 180   # larghezza testo
        self.widget = widget
        self.text = text
        self.widget.bind("<Enter>", self.enter)
        self.widget.bind("<Leave>", self.leave)
        self.widget.bind("<ButtonPress>", self.leave)
        self.id = None
        self.tw = None

    def enter(self, event=None):
        self.schedule()

    def leave(self, event=None):
        self.unschedule()
        self.hidetip()

    def schedule(self):
        self.unschedule()
        self.id = self.widget.after(self.waittime, self.showtip)

    def unschedule(self):
        id = self.id
        self.id = None
        if id:
            self.widget.after_cancel(id)

    def showtip(self, event=None):
        x = y = 0
        x, y, cx, cy = self.widget.bbox("insert")
        x += self.widget.winfo_rootx() + 25
        y += self.widget.winfo_rooty() + 20
        self.tw = tk.Toplevel(self.widget)
        self.tw.wm_overrideredirect(True)
        self.tw.wm_geometry("+%d+%d" % (x, y))
        label = tk.Label(self.tw, text=self.text, justify='left',
                       background="#ffffe0", relief='solid', borderwidth=1,
                       wraplength = self.wraplength)
        label.pack(ipadx=1)

    def hidetip(self):
        tw = self.tw
        self.tw= None
        if tw:
            tw.destroy()

# --- FUNZIONE HELPER PER LA GUIDA (Fuori dalle classi!) ---
def _show_obs_guide_internal(parent):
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


class MainWindow:
    def __init__(self, root, player, processor, bg_manager):
        self.root = root
        self.player = player
        
        # --- PATCH CORE: Integrazione MediaLogic per Hardware AMD Radeon R2 ---
        self.media_logic = MediaLogic(self)
        self.processor = self.media_logic 
        self.bg_manager = bg_manager
        
        # --- COLLEGAMENTO BIDIREZIONALE ---
        self.player.mw = self
        self.bg_manager.mw = self 

        # --- STATI E VARIABILI DI CONTROLLO ---
        self.playlist_data = []
        self.play_history = []  
        self.is_dragging = False
        self.sala_active = False 
        self._is_switching = False 
        
        # --- NUOVO: Bandiera per evitare riavvii durante la chiusura ---
        self._is_closing = False

        # Stato per gestire l'interruttore del Mirror
        self.mirror_active = False 

        # --- NUOVA VARIABILE DI MEMORIA ---
        self._was_playing = False 
        # ----------------------------------
        
        # Variabile per tracciare la finestra di ricerca YouTube (Singleton)
        self.yt_browser_window = None

        # --- VARIABILE TRAPPOLA ---
        self._last_known_pos = 0.0
        # --------------------------

        self.root.title("KARAOKE CLEAN PROFESSIONAL SYSTEM")
        self.root.configure(bg="#121212")

        # --- GESTIONE CHIUSURA ATOMICA ---
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Inizializzazione Logiche e Controller Esterni
        self.pl_logic = PlaylistLogic(self)
        self.actions = WindowActions(self)

        # --- OBS AUTOMATION ---
        self.obs = OBSAutomation() # Tenta la connessione all'avvio

        # ============================================================
        # ARCHITETTURA OBS - INIZIALIZZAZIONE CONTROLLER
        # ============================================================
        self.mirror = MirrorController()   # Gestore WebSocket (opzionale)
        self.browser = BrowserController() # Gestore Finestra Video Unica
        self.obs = OBSController()         # Gestore Stati OBS (F10/F11)
        # ============================================================ 

        # 3. NOTA: Chromium NON viene più avviato qui. 
        # Verrà avviato solo quando premerai il tasto MIRROR.
        # ============================================================

        # Costruzione dell'Interfaccia Grafica
        self.ui = UILayout(self.root)
        self.ui.build()

        self.playlist_view = PlaylistView(self.ui.col_right, self)
        
        self.tree = self.playlist_view.tree
        self.lsb_files = self.ui.lsb_files
        self.lbl_status = self.ui.lbl_status

        # Binding degli eventi UI
        self._bind_events()

        # Scanner locale e Manager della Playlist
        self.scanner = LocalScanner(self.lsb_files, self.lbl_status)
        self.pl_manager = PlaylistManager(self.tree, self.playlist_data, self.refresh_tree)

        # --- MOTORE MIDI ---
        self.midi_engine = MidiEngine()  
        self.midi_player = MidiPlayer()
        self.midi_player.open_port()
        # ---------------------------------------

        # --- [NUOVO MOTORE FLUIDSYNTH] ---
        print("[MAIN] Inizializzazione Motore Audio FluidSynth...")
        # Passiamo la funzione che riavvia la radio (stop_karaoke_video)
        # stop_karaoke_video fa già: ferma tutto e riavvia la radio. Perfetta.
        self.midi_brain = MidiPlayerLogic(on_stop_callback=self.stop_karaoke_video)
        # ---------------------------------

        # Ripristino sessione e inizializzazione ritardata MPV
        self._load_session()
        
        # --- NUOVO: CARICAMENTO PERCORSI SALVATI (Archivio & Radio) ---
        self._load_persistent_paths() 
        
        # Inizializzazione ritardata MPV
        self.root.after(800, self._safe_init_mpv)

        # --- PATCH: Stato iniziale bottone ---
        self._update_viz_button()

    def on_mirror_click(self):
        """Gestisce l'interruttore per la finestra di ricerca (Cattura OBS)"""
        if not self.mirror_active:
            print("[SISTEMA] Apertura finestra ricerca YouTube...")
            # Usa launch_video per aprire l'unica finestra di ricerca consentita
            self.browser.launch_video("https://www.youtube.com") 
            self.mirror_active = True
            self.lbl_status.config(text="RICERCA: APERTA (Cattura OBS)", fg="#00ff00")
        else:
            print("[SISTEMA] Chiusura finestra ricerca...")
            # Usa close_video per chiudere l'istanza
            self.browser.close_video() 
            self.mirror_active = False
            self.lbl_status.config(text="RICERCA: CHIUSA", fg="#888888")

    # ==========================================================
    # GESTIONE STATI LOGICI (ARCHITETTURA OBS)
    # ==========================================================

    def play_karaoke_video(self, url):
        """STATO 2 — VIDEO KARAOKE ON."""
        # --- FIX AUTO-DJ: DISATTIVA LO STATO LOGICO DELLA RADIO ---
        if hasattr(self, 'bg_manager'):
            self.bg_manager.is_playing = False
        # ---------------------------------------------------------

        print(f"[SISTEMA] Avvio video karaoke: {url}")
        self.browser.launch_video(url)
        self.root.after(1000, self.obs.set_stato_karaoke)
        self.lbl_status.config(text="VIDEO ATTIVO (SALA ON)", fg="#00ff00")

    # ==========================================================
    # LOGICA RADIO INTELLIGENTE (ARCHITETTURA FIXATA)
    # ==========================================================
    def stop_karaoke_video(self, shutdown=False):
        """Transizione Karaoke -> Radio (Versione Corretta)."""
        if getattr(self, '_is_switching', False): return
        self._is_switching = True
        
        print("[SISTEMA] Fine brano -> Passaggio a Radio...")
        
        if hasattr(self, 'midi_player'): self.midi_player.stop()
        if hasattr(self, 'browser'): self.browser.close_video()
        
        # --- AGGIUNGI QUESTO BLOCCO QUI ---
        # Se stiamo spegnendo, ci fermiamo qui e non riavviamo la radio!
        if shutdown:
            return
        # ----------------------------------

        # Carichiamo il nero per continuità senza spegnere il core
        if hasattr(self, 'player'): self.player.load_black()

        # Ripristino Radio
        if hasattr(self, 'bg_manager'):
            self.bg_manager.set_ducking(False, force=True)
            self._shuffle_radio()
            # 1200ms è il tempo ideale per Windows per resettare il clock
            self.bg_manager.play_delayed(1200)

        self.root.after(1500, lambda: setattr(self, '_is_switching', False))

    def _shuffle_radio(self):
        """Pesca una nuova canzone casuale evitando quella attuale."""
        try:
            if hasattr(self, 'bg_manager') and self.bg_manager.playlist:
                import random
                candidates = self.bg_manager.playlist
                
                # --- FIX CRITICO: USIAMO 'current_track' E NON 'audio_file' ---
                current = getattr(self.bg_manager, 'current_track', None)
                # -------------------------------------------------------------

                # Filtriamo i candidati escludendo quello che sta suonando
                better_candidates = [s for s in candidates if s != current]
                
                if better_candidates:
                    next_song = random.choice(better_candidates)
                else:
                    # Se c'è solo una canzone, suoniamo quella
                    next_song = random.choice(candidates)
                
                # Aggiorniamo la playlist interna del manager: mettiamo il prossimo in cima
                if next_song in self.bg_manager.playlist:
                    self.bg_manager.playlist.remove(next_song)
                    self.bg_manager.playlist.insert(0, next_song)

                # Aggiorna grafica (Titolo)
                if hasattr(self.ui, 'ent_bg_url'):
                    self.ui.ent_bg_url.delete(0, tk.END)
                    self.ui.ent_bg_url.insert(0, os.path.basename(next_song))
                
                print(f"[RADIO SHUFFLE] Prossimo brano pronto: {os.path.basename(next_song)}")
        except Exception as e:
            print(f"[RADIO ERROR] Shuffle fallito: {e}")

    def _safe_radio_start(self):
        """Avvia la radio dopo il ritardo di sicurezza."""
        try:
            if self._is_closing: return
            
            self.bg_manager.play_current()    
            
            # FIX LOOP
            if hasattr(self.player, 'player'):
                self.player.player.loop_file = "no"
        except Exception as e:
            print(f"[RADIO START ERROR] {e}")

    def _load_persistent_paths(self):
        """Carica le cartelle salvate. Radio in modalità 'Pronta ma in Pausa'."""
        try:
            settings_path = os.path.expanduser("~/karaoke_clean/settings.json")
            if os.path.exists(settings_path):
                with open(settings_path, 'r') as f:
                    data = json.load(f)
                    paths = data.get("paths", {})
                    
                    # 1. Ripristina Archivio Karaoke
                    k_root = paths.get("karaoke_root")
                    if k_root and os.path.exists(k_root):
                        print(f"[MEMORIA] Scansione automatica archivio: {k_root}")
                        self.scanner.scan(k_root)
                    
                    # 2. Ripristina Radio
                    r_root = paths.get("radio_root")
                    if r_root and os.path.exists(r_root):
                        print(f"[MEMORIA] Pre-caricamento radio: {r_root}")
                        
                        # Carica la lista dei brani
                        self.bg_manager.load_path(r_root)
                        
                        # Aggiorna il testo nella GUI
                        if hasattr(self.ui, 'ent_bg_url'):
                            self.ui.ent_bg_url.delete(0, tk.END)
                            self.ui.ent_bg_url.insert(0, os.path.basename(r_root))

                        # --- SAFE MODE: FORZA IL SILENZIO ---
                        # Se il caricamento ha fatto partire l'audio, lo fermiamo subito.
                        # Vogliamo che sia l'operatore a premere PLAY.
                        if self.bg_manager.is_playing:
                             self.bg_manager.stop() # o pause()
                        
                        # Assicuriamoci che lo stato logico sia "Fermo"
                        self.bg_manager.is_playing = False
                        
                        print("[MEMORIA] Radio pronta e armata (In attesa di Play manuale)")

        except Exception as e:
            print(f"[MEMORIA ERROR] {e}")

    # =================================================================
    # [NUOVO] GESTORE RIPRODUZIONE IBRIDO (IL TRAPIANTO)
    # =================================================================
    def play_file(self, file_path=None, singer_name=None, pitch=0):
        """Avvia la riproduzione decidendo il motore giusto (MIDI vs MPV)."""
        import os
        
        # 1. Se non c'è un percorso, prova a prenderlo dalla selezione dell'albero
        if not file_path:
            sel = self.tree.selection()
            if not sel: return
            item = self.tree.item(sel[0])
            if len(item['values']) > 1:
                file_path = item['values'][1]
            else:
                return

        if not os.path.exists(file_path):
            print(f"[ERRORE] File non trovato: {file_path}")
            return

        # 2. Rileva il tipo di file
        is_midi = file_path.lower().endswith(('.mid', '.kar'))

        if is_midi:
            print(f"[PLAY] 🎹 Rilevato MIDI: {os.path.basename(file_path)} -> Uso FluidSynth")
            
            # --- ZONA DI SICUREZZA RADIO ---
            # Alziamo la bandiera: "Sto cambiando brano, NON fate partire la radio!"
            self._is_switching = True 
            
            # 1. Ferma MPV (Video)
            if hasattr(self, 'player') and self.player:
                self.player.stop() 
            
            # 2. Ferma la Radio (AutoDJ)
            if hasattr(self, 'bg_manager'):
                self.bg_manager.stop() 
            
            # 3. Ferma il MIDI precedente (SENZA riavviare la radio)
            if hasattr(self, 'midi_brain'):
                self.midi_brain.stop(restart_radio=False) # <--- QUESTA E' LA CHIAVE!
            
            self._is_switching = False # Abbassiamo la bandiera
            # -------------------------------

            # 4. Avvia il nuovo MIDI
            # Passiamo anche nome e pitch così il Mixer si aggiorna subito
            s_name = singer_name if singer_name else "Sconosciuto"
            self.midi_brain.play_file(file_path, singer_name=s_name, pitch=pitch)
            
            # Aggiorna Stato UI
            self.lbl_status.config(text=f"IN RIPRODUZIONE (MIDI): {os.path.basename(file_path)}", fg="#00ff00")
            
        else:
            print(f"[PLAY] 🎬 Rilevato Media Standard -> Uso MPV")
            
            # Ferma il MIDI se stava suonando (Senza riavviare radio, ci pensa MPV)
            if hasattr(self, 'midi_brain'):
                self.midi_brain.stop(restart_radio=False)
            
            # Avvia il player standard
            self.player.play_media(file_path)

        # Aggiunge ai recenti
        if hasattr(self, 'pl_logic'):
            self.pl_logic.add_recent(file_path)
    # =================================================================

    def on_closing(self):
        """Spegne tutto e SALVA LA CARTELLA KARAOKE CORRENTE."""
        print("\n[SISTEMA] Chiusura di sicurezza in corso...")

        # --- [NUOVO] SPEGNI MOTORE MIDI ---
        if hasattr(self, 'midi_brain'):
            self.midi_brain.stop()
        # ----------------------------------
        
        # 1. ALZIAMO LA BANDIERA: Stiamo chiudendo!
        self._is_closing = True 
        
        try:
            # --- SALVATAGGIO CARTELLA ARCHIVIO ---
            if hasattr(self, 'scanner') and self.scanner.current_folder:
                # print(f"[MEMORIA] Salvo cartella archivio...") # Opzionale
                self._update_setting("paths", "karaoke_root", self.scanner.current_folder)
            
            self._save_session()
            
            # Forza lo stop (ora stop_karaoke_video vedrà la bandiera e non riavvierà la radio)
            if hasattr(self, 'stop_karaoke_video'):
                self.stop_karaoke_video()
            
            if hasattr(self, "mirror"):
                self.mirror.shutdown()

            import os
            os.system("pkill -9 chromium") 
            os.system("fuser -k 8765/tcp") 
            
            import subprocess
            subprocess.call(["killall", "-9", "mpv"], stderr=subprocess.DEVNULL)
            
            # CHIUSURA OBS GENTILE
            subprocess.call(["taskkill", "/IM", "obs64.exe"], stderr=subprocess.DEVNULL)
            subprocess.call(["taskkill", "/IM", "obs32.exe"], stderr=subprocess.DEVNULL)

            self.root.withdraw()
        except:
            pass
        
        print("[SISTEMA] Risorse liberate. Arrivederci!")
        os._exit(0)

    # ==========================================================
    # GESTIONE STOP INTELLIGENTE (PATCHATA)
    # ==========================================================

    def on_stop_click(self):
        if self._is_switching: return
        self.stop_karaoke_video()
        self.root.after(300, self._finalize_stop)

    def _finalize_stop(self):
        """Ripristina i widget e il ducking audio dopo lo stop"""
        if self._is_switching: return
        
        if hasattr(self, 'bg_manager'):
            self.bg_manager.set_ducking(False, force=True)
            
        self.ui.slider_var.set(0)
        self.lbl_status.config(text="SISTEMA PRONTO", fg="cyan")
        self.refresh_tree()

    # ==========================================================
    # LOGICA "AUTO-DJ" (Cambio Casuale a fine brano)
    # ==========================================================
    def _on_eos(self):
        """Rilevamento fine brano."""
        if self._is_switching or self._is_closing: return

        print("[SISTEMA] SENTINELLA: Fine brano rilevata.")

        if not self.bg_manager.is_playing:
            print("[AUTO-DJ] Attivazione Radio (Stop -> Wait -> Play).")
            self.stop_karaoke_video()
        else:
            print("[AUTO-DJ] Radio Next.")
            self.bg_manager.next()

    def _update_progress_loop(self):
        """
        LOOP DI CONTROLLO "A MEMORIA" (INFALLIBILE).
        Confronta lo stato precedente con quello attuale per rilevare la fine.
        """
        try:
            if self._is_switching: return

            if not self.is_dragging and self.player and self.player.player:
                try:
                    # 1. Recupera lo stato ATTUALE
                    # idle_active è True se il player è fermo (non ha file caricati o è arrivato alla fine)
                    is_idle = self.player.player.idle_active
                    pos = self.player.player.percent_pos
                    
                    # 2. Aggiorna la barra visiva
                    if pos is not None:
                        self.ui.slider_var.set(pos)
                    
                    # Fix Loop Radio
                    if self.bg_manager.is_playing:
                        self.player.player.loop_file = "no"

                    # 3. LOGICA DI CONFRONTO (MEMORIA)
                    # "is_active" significa che sta succedendo qualcosa (non è idle)
                    currently_playing = not is_idle
                    
                    # SE prima suonavo (True) ... E ORA sono fermo (False) ...
                    # ... E non è la radio che suona ...
                    if getattr(self, '_was_playing', False) and not currently_playing:
                        if not self.bg_manager.is_playing:
                            print(f"[LOOP DEBUG] Transizione rilevata: PLAY -> IDLE (Fine Brano)")
                            self._on_eos()
                            # Reset immediato per non scattare due volte
                            self._was_playing = False
                            return

                    # 4. Aggiorna la memoria per il prossimo giro
                    # Se pos > 0 o non è idle, consideriamo che stiamo suonando
                    if pos is not None and pos > 0:
                        self._was_playing = True
                    else:
                        self._was_playing = currently_playing

                except Exception as e:
                    pass

            self.update_progress_bars()

        except Exception as e:
            print(f"[LOOP ERROR] {e}")
        finally:
            # Richiama se stesso dopo 200ms
            self.root.after(200, self._update_progress_loop)

    def update_progress_bars(self):
        """Aggiorna le barre di caricamento globali (Download/Encoding)"""
        main_val = 0
        needs_processing = False
        
        # FIX: Iteriamo su una COPIA della lista per evitare crash se cambia dimensione
        # durante il download/encoding (RuntimeError: dictionary changed size)
        for d in list(self.playlist_data): 
            phase = d.get("phase")
            if phase in ("DOWNLOAD", "ENCODING"):
                main_val = max(main_val, int(d.get("progress", 0)))
            if phase == "WAITING": 
                needs_processing = True
        
        try:
            self.ui.prog_main["value"] = main_val
        except:
            pass

        if main_val == 0 and needs_processing: 
            self._trigger_next_in_queue()

    def _trigger_next_in_queue(self):
        for i, item in enumerate(self.playlist_data):
            if item.get("phase") == "WAITING":
                print(f"[CODA] Avvio processamento per: {item['song']}")
                self.media_logic.start_direct_process(item["source"], item["pitch"], index=i)
                break

    def on_process_finished(self, item):
        self._save_session()
        self.refresh_tree()

    def refresh_tree(self):
        children = self.tree.get_children()
        
        for i, d in enumerate(self.playlist_data):
            ph = d.get("phase", "IDLE")
            st, col = "⏳ ATTESA", "#b0bec5"
            if ph == "PAUSED": st, col = "⏸ PAUSA", "#fdd835"
            elif ph in ("DOWNLOAD", "ENCODING"): st, col = f"▶ RUN {d.get('progress', 0)}%", "#4fc3f7"
            elif ph == "PLAYING": st, col = "▶ IN ONDA", "#81c784"
            elif ph == "DONE": st, col = "✅ PRONTA", "#a5d6a7"
            elif ph == "ERROR": st, col = "❌ ERRORE", "#e57373"
            
            vals = (d["name"], d["song"], f"{d['pitch']:+}", st)

            if i < len(children):
                iid = children[i]
                self.tree.item(iid, values=vals)
            else:
                iid = self.tree.insert("", tk.END, values=vals)
            
            self.tree.tag_configure(f"col_{ph}", background=col, foreground="black")
            self.tree.item(iid, tags=(f"col_{ph}",))

        if len(children) > len(self.playlist_data):
            for j in range(len(self.playlist_data), len(children)):
                self.tree.delete(children[j])
                
        self._save_session()

    def _bind_events(self):
        """Collega i widget grafici alle azioni logiche."""
        
        # --- ARCHIVIO ---
        self.ui.lsb_files.bind("<Double-Button-1>", self.actions.handle_archive_double_click)
        self.ui.btn_change_folder.config(command=self.actions.change_folder)
        self.ui.ent_search.bind("<KeyRelease>", lambda e: self.scanner.update_list(self.ui.ent_search.get()))
        
        if hasattr(self.ui, 'btn_refresh'):
            self.ui.btn_refresh.config(command=self.force_refresh_archive)

        # --- GESTIONE FINESTRE ---
        self.ui.btn_toggle_archive.config(command=self.toggle_archive)
        self.ui.btn_toggle_playlist.config(command=self.toggle_playlist)
        
        # --- RADIO & BACKGROUND (CORRETTO) ---
        
        # 1. Tasto CARICA SOTTOFONDO -> Carica SOLO la lista, NON parte da sola
        self.ui.btn_radio_play.config(command=self._quick_load_bg) 
        ToolTip(self.ui.btn_radio_play, "Carica l'URL o il percorso scritto qui a fianco (Non avvia)")

        # 2. Tasto PLAY/PAUSA RADIO -> Avvia o mette in pausa
        self.ui.btn_radio_toggle.config(command=self.bg_manager.toggle_playback)
        ToolTip(self.ui.btn_radio_toggle, "Avvia/Pausa Radio")
        
        # 3. Browse (Cartella)
        self.ui.btn_browse_bg.config(command=self._browse_single_file)
        self.ui.btn_browse_bg.bind("<Button-3>", self._browse_bg_folder)

        # 4. Volume
        self.ui.vol_bg.config(command=self.bg_manager.set_volume)

        # --- VISUALIZER E IMMAGINE ---
        self.ui.btn_viz_toggle.config(command=self.toggle_visualizer)
        self.ui.btn_radio_img.config(command=self.load_radio_image)
        
        # --- PLAYER PRINCIPALE ---
        self.ui.btn_play_pause.config(command=self.player.toggle_pause)
        self.ui.btn_stop.config(command=self.on_stop_click)
        self.ui.btn_sala.config(command=self.toggle_sala)
        self.ui.btn_mirror.config(command=self.toggle_mirror)

        # --- ALTRI BINDINGS ---
        if hasattr(self.ui, 'btn_quick_load'):
            self.ui.btn_quick_load.config(command=self._smart_load_browse)

        if hasattr(self.ui, 'ent_quick_url'):
            self.ui.ent_quick_url.bind("<Return>", lambda e: self._smart_load_browse())
            
        def _set_main_vol(v):
            try: self.player.player.volume = int(float(v))
            except: pass
        self.ui.vol_main.config(command=_set_main_vol)
        
        self.ui.slider.bind("<ButtonPress-1>", lambda e: setattr(self, "is_dragging", True))
        self.ui.slider.bind("<ButtonRelease-1>", self._stop_drag)

        # Playlist View
        pv = self.playlist_view
        pv.tree.bind("<Double-Button-1>", self.actions.handle_playlist_double_click)
        pv.btn_add.config(command=self.actions.handle_load_button)
        pv.btn_play.config(command=self.actions.safe_play)
        pv.btn_save.config(command=self.actions.save_to_archive)
        pv.btn_delete.config(command=self.actions.remove_singer)
        pv.btn_history.config(command=self.actions.open_history)
        if hasattr(pv, "btn_toggle"):
            pv.btn_toggle.config(command=self.actions.toggle_processing)

    def force_refresh_archive(self):
        print("[ARCHIVIO] Refresh manuale richiesto.")
        if hasattr(self, 'scanner') and self.scanner.current_folder:
            self.ui.ent_search.delete(0, tk.END)
            self.scanner.scan(self.scanner.current_folder)

    def toggle_sala(self):
        try:
            self.player.toggle_sala()
            is_min = self.player.sala_player.get_property("window-minimized")
            if is_min == "no":
                self.sala_active = True
                self.ui.btn_sala.config(bg="#28a745", text="SALA ON")
            else:
                self.sala_active = False
                self.ui.btn_sala.config(bg="#444", text="SALA OFF")
        except: 
            pass

    def toggle_archive(self):
        try:
            left_col = self.ui.col_left
            radio_panel = self.ui.radio_box
            if left_col.winfo_viewable():
                left_col.pack_forget()
                if radio_panel: radio_panel.pack_forget()
                self.ui.btn_toggle_archive.config(text="REPR. ARCHIVIO", bg="#5e35b1", width=16)
            else:
                left_col.pack(side="left", fill="y", before=self.ui.col_center)
                if radio_panel: radio_panel.pack(side="top", fill="x", before=self.ui.v_frame, padx=5, pady=5)
                self.ui.btn_toggle_archive.config(text="◀|▶", bg="#333", width=4)
        except Exception as e:
            print(f"[UI] Errore toggle archivio: {e}")

    def toggle_playlist(self):
        if self.ui.col_right.winfo_viewable():
            self.ui.col_right.pack_forget()
            self.ui.btn_toggle_playlist.config(text="◀")
        else:
            self.ui.col_right.pack(side="right", fill="y")
            self.ui.btn_toggle_playlist.config(text="▶|◀")

    def _save_session(self):
        """Salva playlist, cronologia e sfondo, filtrando gli errori."""
        f = os.path.expanduser("~/karaoke_clean/tmp/session.json")
        try:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            
            current_bg = self.player.viz_manager.bg_image
            
            # --- FILTRO MAGICO ---
            def skip_errors(obj):
                return "<Processo non salvabile>" 
            # ---------------------

            with open(f, "w") as j: 
                json.dump({
                    "timestamp": time.time(), 
                    "playlist": self.playlist_data,
                    "history": self.play_history,
                    "radio_bg_image": current_bg 
                }, j, default=skip_errors) # <--- Usa il filtro
                
        except Exception as e: 
            print(f"[INFO SALVATAGGIO] {e}")

    def _load_session(self):
        """Ripristina la sessione precedente e l'immagine di sfondo."""
        f = os.path.expanduser("~/karaoke_clean/tmp/session.json")
        if os.path.exists(f):
            try:
                with open(f, "r") as j:
                    data = json.load(j)
                    
                    # 1. Ripristino Immagine Sfondo (Sempre caricata per continuità)
                    saved_bg = data.get("radio_bg_image")
                    if saved_bg and os.path.exists(saved_bg):
                        self.player.viz_manager.bg_image = saved_bg
                        print(f"[SISTEMA] Immagine sfondo radio ripristinata: {saved_bg}")
                    
                    # 2. Ripristino Playlist/History (Solo se recenti < 6 ore)
                    if time.time() - data.get("timestamp", 0) < 21600:
                        self.playlist_data.extend(data.get("playlist", []))
                        
                        # ORA CARICHIAMO ANCHE LA STORIA
                        self.play_history.extend(data.get("history", [])) 
                        
                        self.refresh_tree()
            except Exception as e: 
                print(f"[ERRORE CARICAMENTO SESSIONE] {e}")

    def _safe_init_mpv(self):
        """Inizializza MPV e lo incastra nel riquadro 'v_frame'."""
        
        # 1. Aggiorna GUI
        self.root.update() 

        # 2. SELEZIONE WIDGET
        target = getattr(self.ui, 'v_frame', None)
        if not target:
            target = getattr(self.ui, 'video_frame', None)

        if target:
            target.update() 

        # 3. Inizializza Player
        if not self.player:
            from karaoke_b3.core.player import KaraokePlayer
            self.player = KaraokePlayer(self)
            self.bg_manager.player = self.player

        # 4. DOCKING
        if target and self.player:
            try:
                wid = target.winfo_id()
                print(f"[GUI] Incastro MPV dentro v_frame (ID: {wid})")
                self.player.set_window(wid)
            except Exception as e:
                print(f"[ERRORE DOCKING] {e}")

        # ============================================================
        # 5. AUTO-DJ (FIX DEFINITIVO LOGICA .OLD)
        # ============================================================
        if hasattr(self.player, 'player'):
            @self.player.player.event_callback('end-file')
            def _on_end_file(event):
                try:
                    event_data = getattr(event, 'data', {})
                    reason = ''
                    if isinstance(event_data, dict):
                        reason = event_data.get('reason', '')
                    
                    # --- FIX LOOP INFINITO ---
                    # Reagiamo SOLO se il motivo è 'eof' (il brano è finito da solo).
                    # IGNORIAMO SE IL MOTIVO È VUOTO O 'stop' (caricamento manuale).
                    if reason == 'eof':
                        print(f"[PLAYER] Fine file naturale (EOF). Avvio transizione Radio...")
                        
                        # Fix per far partire la radio anche se il sistema pensa che sia spenta
                        self.root.after(100, self.stop_karaoke_video)
                        
                except Exception as e:
                    print(f"[RADIO WARN] Errore callback evento: {e}")

        # 6. Carica il Logo Loop
        self.root.after(500, self._load_startup_logo)

        self._setup_menu()
        self._start_monitoring()

    # ==========================================================
    # BARRA DEI MENU & SETTAGGI (Codice Recuperato)
    # ==========================================================
    def _update_setting(self, category, key, value):
        """Salva una preferenza nel file settings.json"""
        print(f"[SETTINGS] Cambio {category}.{key} -> {value}")
        
        settings_path = os.path.expanduser("~/karaoke_clean/settings.json")
        current_settings = {}
        
        # Carica esistenti
        if os.path.exists(settings_path):
            try:
                with open(settings_path, 'r') as f:
                    current_settings = json.load(f)
            except: pass
        
        # Aggiorna
        if category not in current_settings:
            current_settings[category] = {}
        current_settings[category][key] = value
        
        # Salva
        try:
            with open(settings_path, 'w') as f:
                json.dump(current_settings, f, indent=4)
        except Exception as e:
            print(f"[SETTINGS ERROR] {e}")

    def _setup_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        # 1. FILE
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="FILE", menu=file_menu)
        file_menu.add_command(label="📂 Cambia Cartella Basi...", command=self.actions.change_folder)
        file_menu.add_command(label="📂 Apri Cartella Download", command=lambda: os.startfile(os.path.join(os.getcwd(), "downloads")) if os.name == 'nt' else None)
        file_menu.add_separator()
        file_menu.add_command(label="💾 Salva Sessione", command=self._save_session)
        file_menu.add_separator()
        file_menu.add_command(label="❌ Esci", command=self.on_closing)

        # 2. AUDIO
        audio_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="AUDIO", menu=audio_menu)
        
        # Submenu Bitrate
        bitrate_menu = tk.Menu(audio_menu, tearoff=0)
        audio_menu.add_cascade(label="🎵 Qualità Bitrate", menu=bitrate_menu)
        bitrate_menu.add_radiobutton(label="Standard (128 kbps)", command=lambda: self._update_setting("audio", "bitrate", "128"))
        bitrate_menu.add_radiobutton(label="Alta (192 kbps)", command=lambda: self._update_setting("audio", "bitrate", "192"))
        bitrate_menu.add_radiobutton(label="Ottima (256 kbps)", command=lambda: self._update_setting("audio", "bitrate", "256"))
        bitrate_menu.add_radiobutton(label="Studio (320 kbps)", command=lambda: self._update_setting("audio", "bitrate", "320"))

        # Submenu Frequenza
        hz_menu = tk.Menu(audio_menu, tearoff=0)
        audio_menu.add_cascade(label="🎚 Frequenza Campionamento", menu=hz_menu)
        hz_menu.add_radiobutton(label="CD (44.1 kHz)", command=lambda: self._update_setting("audio", "rate", "44100"))
        hz_menu.add_radiobutton(label="Video/DVD (48 kHz)", command=lambda: self._update_setting("audio", "rate", "48000"))

        audio_menu.add_separator()
        audio_menu.add_command(label="🎛 Pannello Controllo Audio Windows", command=lambda: os.system("control mmsys.cpl") if os.name == 'nt' else None)

        # 3. VIDEO
        video_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="VIDEO", menu=video_menu)
        video_menu.add_command(label="🖥 Attiva/Disattiva Schermo Sala", command=self.toggle_sala)
        video_menu.add_separator()
        video_menu.add_command(label="🖼 Cambia Sfondo Radio (OBS/Locale)...", command=self.load_radio_image)
        video_menu.add_command(label="✨ Modalità Visualizer", command=self.toggle_visualizer)

        # 4. YOUTUBE
        yt_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="YOUTUBE", menu=yt_menu)
        
        quality_menu = tk.Menu(yt_menu, tearoff=0)
        yt_menu.add_cascade(label="📺 Risoluzione Video", menu=quality_menu)
        quality_menu.add_radiobutton(label="Full HD (1080p)", command=lambda: self._update_setting("video", "res", "1080"))
        quality_menu.add_radiobutton(label="HD Ready (720p)", command=lambda: self._update_setting("video", "res", "720"))
        quality_menu.add_radiobutton(label="SD (480p - Leggero)", command=lambda: self._update_setting("video", "res", "480"))
        quality_menu.add_radiobutton(label="Solo Audio (MP3)", command=lambda: self._update_setting("video", "res", "audio_only"))
        
        yt_menu.add_separator()
        yt_menu.add_command(label="🧹 Pulisci Cache Temporanea", command=lambda: print("[YT] Cache Pulita"))

        # 5. OBS STUDIO
        obs_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="OBS", menu=obs_menu)
        obs_menu.add_command(label="🔄 Riconnetti WebSocket", command=lambda: self.obs.connect() if hasattr(self, 'obs') else None)
        obs_menu.add_separator()
        obs_menu.add_command(label="🎬 Test Scena: KARAOKE", command=lambda: self.obs.go_to_karaoke() if hasattr(self, 'obs') else None)
        obs_menu.add_command(label="🎬 Test Scena: IDLE (Radio)", command=lambda: self.obs.go_to_idle() if hasattr(self, 'obs') else None)
        obs_menu.add_command(label="🎬 Test Scena: CAMERA", command=lambda: self.obs.set_scene("SCENA_CAMERA") if hasattr(self, 'obs') else None)
        obs_menu.add_separator()
        obs_menu.add_command(label="⚠️ Verifica OBS (Popup)", command=lambda: self._show_obs_popup_universal(mode="menu"))

        # 6. AIUTO
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="?", menu=help_menu)
        help_menu.add_command(label="⌨ Comandi Rapidi", command=self._show_shortcuts)
        help_menu.add_command(label="ℹ Info Versione", command=lambda: tk.messagebox.showinfo("Info", "Karaoke Clean Pro\nv3.6 Enterprise"))

    def _show_shortcuts(self):
        msg = """
        F1  -> Scena KARAOKE
        F2  -> Scena CAMERA
        F3  -> Scena BROWSER
        F4  -> Scena IDLE
        
        SPAZIO -> Play/Pausa
        ESC    -> Stop / Reset
        """
        tk.messagebox.showinfo("Comandi Rapidi", msg)

    def _show_obs_popup_universal(self, mode="menu"):
        """Popup 'intelligente': se mode='menu', il tasto è CHIUDI."""
        popup = tk.Toplevel(self.root)
        popup.title("SISTEMA VIDEO - OBS STUDIO")
        popup.geometry("520x280")
        popup.config(bg="#2b2b2b")
        popup.transient(self.root) 
        
        try:
            x = self.root.winfo_screenwidth() // 2 - 260
            y = self.root.winfo_screenheight() // 2 - 140
            popup.geometry(f"+{x}+{y}")
        except: pass

        tk.Label(popup, text="⚠️", font=("Arial", 40), bg="#2b2b2b", fg="#ffcc00").pack(pady=(15, 0))
        tk.Label(popup, text="Controllo OBS Studio", font=("Arial", 16, "bold"), bg="#2b2b2b", fg="white").pack()
        
        tk.Label(popup, text="OBS Studio risulta non attivo o non rilevato.\nNecessario per regia automatica.", 
                 font=("Arial", 10), bg="#2b2b2b", fg="#cccccc").pack(pady=10)

        btn_frame = tk.Frame(popup, bg="#2b2b2b")
        btn_frame.pack(pady=20)

        tk.Button(btn_frame, text="ℹ️ GUIDA CONFIG.", bg="#17a2b8", fg="white", width=16, font=("Arial", 10, "bold"),
                  command=lambda: _show_obs_guide_internal(popup)).pack(side="left", padx=10)

        if mode == "startup":
            tk.Button(btn_frame, text="AVVIA COMUNQUE ➤", bg="#28a745", fg="white", width=18, font=("Arial", 10, "bold"),
                      command=popup.destroy).pack(side="left", padx=10)
        else:
            tk.Button(btn_frame, text="CHIUDI ✖", bg="#6c757d", fg="white", width=18, font=("Arial", 10, "bold"),
                      command=popup.destroy).pack(side="left", padx=10)

    def _load_startup_logo(self):
        """Carica logo_loop.mp4 con parametro loop=True."""
        logo_video = self.player.viz_manager.get_current_video()
        if logo_video and os.path.exists(logo_video):
            print(f"[AVVIO] Caricamento Loop Video: {logo_video}")
            if hasattr(self.ui, 'ent_bg_url'):
                self.ui.ent_bg_url.delete(0, tk.END)
                self.ui.ent_bg_url.insert(0, "Ready: logo_loop.mp4")
            # Passiamo loop=True per il logo iniziale
            self.player.load_media(logo_video, is_radio=False, start_paused=False, loop=True)
        else:
            print("[AVVIO] ATTENZIONE: File 'assets/logo_loop.mp4' mancante!")

    def _stop_drag(self, _):
        """Rilascia lo slider: se è alla fine (>95%), chiude il brano."""
        try:
            val = self.ui.slider_var.get()
            
            # Se siamo oltre il 95%, consideriamo il brano finito
            if val > 95.0:
                print(f"[GUI] Seek manuale al {val:.1f}% -> EOS Attivato.")
                self.is_dragging = False
                self.stop_karaoke_video() # Chiama la transizione radio
                return

            if self.player.player:
                duration = self.player.player.duration
                if duration:
                    target_seconds = (val / 100) * duration
                    self.player.player.time_pos = target_seconds

        except Exception as e:
            print(f"[SEEK ERROR] {e}")
        
        self.is_dragging = False

    def handle_archive_click_debug(self, event):
        self.actions.handle_archive_double_click(event)

    def _browse_single_file(self):
        p = filedialog.askopenfilename(filetypes=[("Media", "*.mp3 *.mp4 *.mkv *.wav *.flac"), ("All", "*.*")])
        if p:
            self.ui.ent_bg_url.delete(0, tk.END); self.ui.ent_bg_url.insert(0, os.path.basename(p))
            self.bg_manager.load_path(p) # Solo load

    def _browse_bg_folder(self, event=None):
        p = filedialog.askdirectory()
        if p:
            self.ui.ent_bg_url.delete(0, tk.END)
            self.ui.ent_bg_url.insert(0, os.path.basename(p))
            
            # 1. Carica la musica
            self.bg_manager.load_path(p) 
            
            # 2. SALVA IL PERCORSO NEI SETTINGS!
            print(f"[MEMORIA] Salvo cartella radio: {p}")
            self._update_setting("paths", "radio_root", p)

    def _quick_load_bg(self):
        """Carica la radio senza avviarla."""
        p = self.ui.ent_bg_url.get().strip()
        if p: self.bg_manager.load_path(p) # Solo load

    def toggle_mirror(self):
        """Prepara l'interfaccia e lancia il toggle in modo asincrono."""
        # Disabilita subito il bottone per evitare clic multipli accidentali
        try:
            self.ui.btn_mirror.config(state="disabled")
        except:
            pass

        # Esegui il toggle con un leggero ritardo per non bloccare il thread della GUI
        self.root.after(50, self._toggle_mirror_safe)

    def _toggle_mirror_safe(self):
        """Esegue il toggle del mirror proteggendo l'integrità dell'interfaccia."""
        try:
            # 1. Forza lo stato disabilitato durante l'elaborazione
            self.ui.btn_mirror.config(state="disabled")
            self.root.update_idletasks() 

            # 2. Chiama la logica Toggle definita in MainWindow/Actions
            self.on_mirror_click()

        except Exception as e:
            print(f"[ERRORE UI] Fallimento durante il toggle mirror: {e}")
        
        finally:
            # 3. Riabilita il bottone in ogni caso (anche se avviene un errore)
            try:
                self.ui.btn_mirror.config(state="normal")
            except:
                pass

    # ==========================================================
    # LOGICA VISUALIZER E BACKGROUND RADIO (PATCHATA)
    # ==========================================================
    def toggle_visualizer(self):
        """Alterna tra Logo Loop e Visualizer Loop."""
        if not self.player or not hasattr(self.player, 'viz_manager'): return

        # 1. Cambia lo stato nel manager (Logo <-> Viz)
        self.player.viz_manager.toggle()
        
        # 2. Aggiorna il colore del bottone
        self._update_viz_button()
        
        # 3. Se la radio sta suonando, ricarica subito per mostrare il cambio video
        if self.bg_manager.is_playing:
            print("[GUI] Switch Visualizer -> Reload immediato")
            self.bg_manager.reload_current()

    def _update_viz_button(self):
        """Aggiorna la grafica del bottone VIZ."""
        if not self.player or not hasattr(self.player, 'viz_manager'): return

        # CORREZIONE ERRORE: Usiamo 'show_viz_video' invece di 'enabled'
        if self.player.viz_manager.show_viz_video:
            self.ui.btn_viz_toggle.config(text="VIZ LOOP", bg="#44ff44") # Verde = Video Astratto
        else:
            self.ui.btn_viz_toggle.config(text="LOGO LOOP", bg="#ff9900") # Arancio = Logo Aziendale

    def load_radio_image(self):
        """Seleziona l'immagine statica (Logo) e aggiorna subito se necessario."""
        path = filedialog.askopenfilename(
            title="Seleziona Immagine Sfondo Radio",
            filetypes=[("Immagini", "*.jpg *.png *.jpeg *.webp"), ("Tutti i file", "*.*")]
        )
        if path:
            # Imposta il percorso nel visualizer manager
            self.player.viz_manager.bg_image = path
            
            # Aggiorna la casella di testo nella UI
            if hasattr(self.ui, 'ent_bg_url'):
                self.ui.ent_bg_url.delete(0, tk.END)
                self.ui.ent_bg_url.insert(0, os.path.basename(path))
            
            print(f"[SISTEMA] Background radio impostato: {os.path.basename(path)}")
            
            # Se la radio va e il visualizer è spento (quindi si vede il logo), ricarica subito per mostrare il nuovo logo
            if self.bg_manager.is_playing and not self.player.viz_manager.enabled:
                print("[SISTEMA] Aggiornamento immagine live...")
                self.bg_manager.reload_current()

    # ==========================================================
    # PATCH LAURA: BROWSER YOUTUBE GRAFICO & SMART LOAD
    # ==========================================================
    def _smart_load_browse(self):
        """Gestisce il caricamento intelligente."""
        if not hasattr(self.ui, 'ent_quick_url'): return

        entry = self.ui.ent_quick_url
        current_text = entry.get().strip()
        
        if not current_text:
            # CASO 1: Vuoto -> File Manager
            path = filedialog.askopenfilename(title="Seleziona Base")
            if path:
                entry.delete(0, tk.END)
                entry.insert(0, path)
        elif os.path.exists(current_text) or current_text.startswith("http"):
             # CASO 2: È un file vero o un link diretto -> Vecchio Popup veloce
             self._open_pitch_popup(current_text)
        else:
            # CASO 3: È UNA RICERCA -> APRI IL NUOVO BROWSER YOUTUBE!
            print(f"[SMART LOAD] Apro browser per: {current_text}")
            self._open_youtube_browser(current_text)

    def _open_youtube_browser(self, query):
        """Apre (o riusa) una finestra con le anteprime dei risultati YouTube."""
        
        # Finestra di caricamento temporanea
        loading_popup = tk.Toplevel(self.root)
        loading_popup.title("...")
        loading_popup.geometry("300x100")
        loading_popup.config(bg="#222")
        try:
            x = self.root.winfo_x() + (self.root.winfo_width() // 2) - 150
            y = self.root.winfo_y() + (self.root.winfo_height() // 2) - 50
            loading_popup.geometry(f"+{x}+{y}")
        except: pass
        tk.Label(loading_popup, text=f"🔍 Cerco su YouTube:\n{query}", fg="white", bg="#222", font=("Arial", 12)).pack(expand=True)
        self.root.update()

        # Eseguiamo la ricerca
        results = search_youtube(query, max_results=6)
        loading_popup.destroy()

        if not results:
            print("[BROWSER] Nessun risultato trovato.")
            return

        # --- GESTIONE FINESTRA UNICA (SINGLETON) PER OBS ---
        if self.yt_browser_window is not None and self.yt_browser_window.winfo_exists():
            browser = self.yt_browser_window
            for widget in browser.winfo_children(): widget.destroy()
            browser.lift() 
        else:
            browser = tk.Toplevel(self.root)
            self.yt_browser_window = browser
            browser.title("KARAOKE_SEARCH_SOURCE") 
            browser.geometry("860x600")
            browser.config(bg="#1a1a1a")

        # --- DISEGNO INTERFACCIA ---
        tk.Label(browser, text=f"Risultati per: '{query}'", fg="#ffcc00", bg="#1a1a1a", font=("Arial", 14, "bold")).pack(pady=10)

        canvas = tk.Canvas(browser, bg="#1a1a1a", highlightthickness=0)
        scrollbar = tk.Scrollbar(browser, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg="#1a1a1a")

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True, padx=10)
        scrollbar.pack(side="right", fill="y")

        # --- FUNZIONE SELECT (MODIFICATA PER USARE PL_LOGIC) ---
        def select_video(video_data):
            # 1. Chiudiamo la finestra
            browser.destroy()
            self.yt_browser_window = None 
            
            print(f"[GUI] Selezionato da browser interno: {video_data['title']}")
            
            # Callback che riceve i dati dal SingerPopup
            def on_popup_confirmed(name, song, source, pitch, mode):
                # Se manca la logica, la creiamo
                if not hasattr(self, 'pl_logic'):
                    from karaoke_b3.core.playlist_logic import PlaylistLogic
                    self.pl_logic = PlaylistLogic(self)

                if mode == "karaoke":
                    # --- FIX CRITICO: USIAMO LA LOGICA BLINDATA ---
                    # Invece di aggiungere a mano, passiamo tutto al gestore sicuro
                    # che ha i timer e i thread di protezione.
                    print(f"[GUI] Passo alla Logica Blindata: {song}")
                    self.pl_logic.add_to_playlist(name, song, source, pitch)
                else:
                    # Piano Bar (Play Immediato)
                    print(f"[SISTEMA] Play istantaneo.")
                    # Per il play immediato usiamo ancora il metodo diretto
                    item = {
                        "name": name, "song": song, "source": source,
                        "pitch": int(pitch), "phase": "WAITING", "progress": 0
                    }
                    self._is_switching = True
                    self.playlist_data.insert(0, item)
                    self.refresh_tree()
                    self.tree.selection_set(self.tree.get_children()[0])
                    self.actions.safe_play()

            # Apre il popup per confermare tonalità e nome
            try:
                SingerPopup(self.root, on_popup_confirmed, "", video_data['title'], video_data['url'], 0)
                if hasattr(self.ui, 'ent_quick_url'):
                    self.ui.ent_quick_url.delete(0, tk.END)
            except Exception as e:
                print(f"[ERRORE POPUP] {e}")

        # --- POPOLAMENTO LISTA ---
        for vid in results:
            row_frame = tk.Frame(scrollable_frame, bg="#333", pady=5, padx=5)
            row_frame.pack(fill="x", pady=5, padx=5)

            photo = None
            try:
                if vid['thumb']:
                    response = requests.get(vid['thumb'], timeout=2)
                    img = Image.open(BytesIO(response.content))
                    img.thumbnail((160, 90))
                    photo = ImageTk.PhotoImage(img)
            except: pass

            btn_img = tk.Button(row_frame, image=photo, bg="black", command=lambda v=vid: select_video(v))
            btn_img.image = photo 
            btn_img.pack(side="left", padx=10)

            info_frame = tk.Frame(row_frame, bg="#333")
            info_frame.pack(side="left", fill="both", expand=True)

            tk.Label(info_frame, text=vid['title'], fg="white", bg="#333", font=("Arial", 12, "bold"), wraplength=450, justify="left").pack(anchor="w", pady=(5,0))
            tk.Label(info_frame, text=f"Durata: {vid.get('duration', '?')}", fg="#aaa", bg="#333", font=("Arial", 10)).pack(anchor="w")

            tk.Button(row_frame, text="SELEZIONA ➤", bg="#007acc", fg="white", font=("Arial", 10, "bold"),
                      command=lambda v=vid: select_video(v)).pack(side="right", padx=10)

    def _open_pitch_popup(self, source):
        """
        Popup Pitch CLASSICO per file diretti o link incollati.
        Ora gestisce anche i MIDI dopo la conferma!
        """
        
        # --- 1. ABBIAMO RIMOSSO IL BLOCCO INIZIALE ---
        # (Ora il codice scende subito giù e crea la finestra)

        popup = tk.Toplevel(self.root)
        popup.title("Tonalità & Avvio")
        popup.geometry("400x250")
        popup.config(bg="#333") 
        try:
            x = self.root.winfo_x() + (self.root.winfo_width() // 2) - 200
            y = self.root.winfo_y() + (self.root.winfo_height() // 2) - 125
            popup.geometry(f"+{x}+{y}")
        except: pass

        lbl_info = tk.Label(popup, text=f"File/Link:\n{source[-40:]}...", bg="#333", fg="cyan", font=("Arial", 10))
        lbl_info.pack(pady=10)

        tk.Label(popup, text="Scegli Tonalità (Pitch)", bg="#333", fg="white", font=("Arial", 11, "bold")).pack(pady=5)
        
        pitch_val = tk.IntVar(value=0)
        tk.Scale(popup, from_=-12, to=12, orient=tk.HORIZONTAL, variable=pitch_val, 
                 bg="#333", fg="white", length=300, tickinterval=4).pack()
        
        # --- FUNZIONE INTERNA CHE SCATTA AL CLICK DEI TASTI ---
        def play(paused=False):
            p = pitch_val.get()
            popup.destroy()
            print(f"[GUI] Avvio Richiesto: {source} | Pitch: {p}")

            # --- 2. IL BIVIO DECISIONALE È ORA QUI ---
            if source.lower().endswith(('.mid', '.midi', '.kar')):
                # SE È MIDI -> Apri la Workstation col Pitch scelto!
                self.open_midi_workstation(source, start_pitch=p)
            else:
                # SE È VIDEO/MP3 -> Usa il player normale
                self.player.load_media(source, pitch=p, start_paused=paused, is_radio=False)
            
            if hasattr(self.ui, 'ent_quick_url'):
                self.ui.ent_quick_url.delete(0, tk.END)

        btn_frame = tk.Frame(popup, bg="#333")
        btn_frame.pack(fill='x', pady=20, padx=20)

        # Tasto Verde (Carica e Attendi / Playlist)
        tk.Button(btn_frame, text="✅ CARICA E ATTENDI", bg="#28a745", fg="white", font=("Arial", 10, "bold"), 
                  command=lambda: play(True)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        # Tasto Arancione (Piano Bar / Live)
        tk.Button(btn_frame, text="▶ PIANO BAR (LIVE)", bg="#ff9800", fg="black", font=("Arial", 10, "bold"),
                  command=lambda: play(False)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

    # ==========================================================
    # MIDI WORKSTATION ENGINE (SINCRONIZZATA, AUTO-RADIO & SMART CLOSE)
    # ==========================================================
    def open_midi_workstation(self, path=None, start_pitch=0):
        print(f"\n[MIDI] --- AVVIO WORKSTATION: {path} | Pitch: {start_pitch} ---")
        
        # 1. FIX RADIO: Zittiamo la radio per lasciare spazio al MIDI
        if hasattr(self, 'bg_manager') and self.bg_manager.is_playing:
            print("[MIDI] Radio attiva rilevata -> Stop forzato.")
            self.bg_manager.stop()
            self.bg_manager.is_playing = False 
        
        # 2. Fermiamo eventuale video player
        if hasattr(self, 'player'):
            self.player.stop()

        if not path:
            path = filedialog.askopenfilename(filetypes=[("File MIDI/Karaoke", "*.mid *.midi *.kar"),("Tutti i file", "*.*")])
        if not path: return

        # Reset MIDI Player precedente
        self.midi_player.stop()
        
        # Cleanup finestre precedenti (per sicurezza)
        if hasattr(self, 'viz_window') and self.viz_window:
            try: self.viz_window.win.destroy()
            except: pass
            self.viz_window = None
        
        if hasattr(self, 'lyrics_window') and self.lyrics_window:
            try: self.lyrics_window.win.destroy()
            except: pass
            self.lyrics_window = None

        # 3. Carica il file MIDI
        success = self.midi_player.load_file(path)
        if not success: return

        if start_pitch != 0: self.midi_player.set_pitch(start_pitch)

        rx = self.root.winfo_rootx()
        ry = self.root.winfo_rooty()
        rw = self.root.winfo_width()
        rh = self.root.winfo_height()

        # 4a. Crea VISUALIZER 
        def on_viz_close(): self.viz_window = None
        try:
            self.viz_window = MidiVisualizerPopup(self.root, self.midi_player, on_viz_close)
            self.viz_window.load_midi(path)
            # Posizionamento
            viz_w, viz_h = 1000, 210
            vx, vy = rx, ry + rh - viz_h - 60 
            self.viz_window.set_position(vx, vy, viz_w)
        except Exception as e:
            print(f"❌ ERRORE VISUALIZER: {e}")

        # 4b. Crea LYRICS POPUP
        try:
            self.lyrics_window = MidiLyricsPopup(self.root, self.midi_player)
            self.lyrics_window.load_lyrics(path)
            # Posizionamento
            lx, ly = rx + (rw // 2) - 300, ry + (rh // 2) - 200
            self.lyrics_window.set_position(lx, ly)
        except Exception as e:
            print(f"Errore Lyrics: {e}")

        # --- LOGICA DI CONTROLLO UNIFICATA ---
        def perform_stop():
            """Esegue lo stop pulito: ferma MIDI e chiama il Reset Generale."""
            print("[MIDI ENGINE] Stop Richiesto.")
            self.midi_player.stop()
            
            # Ferma animazioni finestre
            if self.viz_window: self.viz_window.stop_animation()
            if hasattr(self, 'lyrics_window'): self.lyrics_window.stop()
            
            # --- USIAMO LA FUNZIONE CENTRALE (Così fa lo shuffle radio!) ---
            self.stop_karaoke_video() 
            # ---------------------------------------------------------------

        # 5. Callback Mixer
        def mixer_callback(action, channel=None, value=None):
            if action == "play_pause":
                if self.midi_player.is_playing:
                    if self.midi_player.is_paused:
                        # RIPRENDI
                        self.midi_player.pause() 
                        if self.viz_window: self.viz_window.start_animation()
                        if hasattr(self, 'lyrics_window'): self.lyrics_window.start()
                    else:
                        # PAUSA
                        self.midi_player.pause()
                        if self.viz_window: self.viz_window.stop_animation()
                        if hasattr(self, 'lyrics_window'): self.lyrics_window.stop()
                else:
                    # PLAY START
                    self.midi_player.play()
                    if self.viz_window: self.viz_window.start_animation()
                    if hasattr(self, 'lyrics_window'): self.lyrics_window.start()
                    # [OBS] SCENA KARAOKE
                    self.obs.set_stato_karaoke() 

            elif action == "stop":
                perform_stop()
            
            elif action == "rewind":
                self.midi_player.stop()
                if self.viz_window: self.viz_window.stop_animation()
                if hasattr(self, 'lyrics_window'): 
                    self.lyrics_window.stop()
                    self.lyrics_window.start()
                time.sleep(0.1)
                self.midi_player.play()
                if self.viz_window: self.viz_window.start_animation()
            
            elif action == "pitch": self.midi_player.set_pitch(value)
            elif action == "mute": self.midi_player.set_mute(channel, value)
            elif action == "tempo": self.midi_player.set_tempo(value)

        # 6. Crea MIXER
        try:
            popup = MidiMixerPopup(self.root, mixer_callback)
            
            # --- MONITORAGGIO FINE BRANO (AUTO-RESTART RADIO) ---
            def check_midi_end():
                # Se la finestra mixer non esiste più, smetti di controllare
                if not popup or not popup.win.winfo_exists(): return
                
                # Se il player ha finito (non suona, non è in pausa, ma la canzone era partita)
                # Nota: Dipende dalla logica interna di midi_player. 
                # Assumiamo che midi_player.is_playing diventi False alla fine.
                if not self.midi_player.is_playing and not self.midi_player.is_paused:
                    # Controlliamo se era stato avviato (per evitare loop all'avvio)
                    # Usiamo una flag sul popup o controlliamo lo stato OBS
                    pass 
                    # Implementazione semplice: Se il tempo > 0 e non suona
                    # Spesso i player MIDI resettano il tempo a 0.
                
                # Metodo alternativo robusto: se OBS è su KARAOKE ma il MIDI è fermo -> È finito.
                # (Assumendo che tu non abbia premuto pausa)
                # Ma per ora, affidiamoci all'operatore o al fatto che preme STOP.
                # SE VUOI L'AUTO-STOP ESATTO, serve sapere come midi_player segnala la fine.
                
                self.root.after(1000, check_midi_end)
            
            check_midi_end() # Avvia monitoraggio
            
            # --- CHIUSURA UNIFICATA ---
            # Se l'operatore chiude il MIXER (la finestra principale dei controlli)
            # chiudiamo tutto e riavviamo la radio.
            def on_close_all():
                print("[MIDI] Chiusura pannello Mixer -> Chiudo tutto.")
                perform_stop() # Ferma audio e riavvia radio
                
                # Distruggi finestre se esistono ancora
                try: popup.win.destroy()
                except: pass
                if self.viz_window: 
                    try: self.viz_window.win.destroy()
                    except: pass
                if hasattr(self, 'lyrics_window') and self.lyrics_window:
                    try: self.lyrics_window.win.destroy()
                    except: pass
            
            # Sovrascriviamo la X rossa del Mixer
            popup.win.protocol("WM_DELETE_WINDOW", on_close_all)

            # Posizionamento Mixer
            mix_w = 300
            screen_w = self.root.winfo_screenwidth()
            mix_x = rx + rw + 10
            if mix_x + mix_w > screen_w: mix_x = rx + rw - mix_w - 20
            mix_y = ry 
            popup.win.geometry(f"+{int(mix_x)}+{int(mix_y)}")
            popup.set_initial_pitch(start_pitch) 

            instrument_names = self.midi_engine.scan_midi(path)
            if self.viz_window:
                self.viz_window.set_instrument_list(instrument_names)
            for i, name in enumerate(instrument_names):
                popup.set_instrument_name(i, name)
                if name != "---": popup.flash_led(i)

        except Exception as e:
            print(f"Errore apertura mixer: {e}")

    def _start_monitoring(self):
        """Avvia il monitoraggio della barra di avanzamento."""
        self._update_progress()

    def _on_browser_confirm(self, url, title):
        """
        Callback dal Browser. 
        VERSIONE BLINDATA: Usa self.root.after per saltare nel MainThread.
        """
        print(f"[GUI DEBUG] RAW CALLBACK ricevuta per: {title}")

        # Funzione interna che verrà eseguita AL SICURO nel Main Thread tra 0.1 secondi
        def _safe_work():
            print(f"[GUI DEBUG] MAIN THREAD WORK - Inizio procedura sicura...")
            try:
                # A. Chiude il browser (Mirror)
                print("[GUI DEBUG] Chiudo il browser...")
                if hasattr(self, 'on_mirror_click'):
                    self.on_mirror_click()
                elif hasattr(self, 'actions') and hasattr(self.actions, 'on_mirror_click'):
                    self.actions.on_mirror_click()

                # B. Inizializza logic se manca
                if not hasattr(self, 'pl_logic'):
                    print("[GUI DEBUG] Inizializzo PlaylistLogic...")
                    from karaoke_b3.core.playlist_logic import PlaylistLogic
                    self.pl_logic = PlaylistLogic(self)

                # C. Aggiunge alla playlist
                clean_title = str(title).strip()
                clean_url = str(url).strip()
                print(f"[GUI] Invio alla playlist: {clean_title}")
                
                # Chiamata diretta alla logica
                self.pl_logic.add_to_playlist(clean_title, clean_title, clean_url, 0)
                
            except Exception as e:
                print(f"[GUI ERROR] Errore critico durante l'aggiunta: {e}")
                import traceback
                traceback.print_exc()

        # --- IL TRAMPOLINO SALVA-VITA ---
        # Questo comando dice a Python: "Non farlo ora (che crasheresti), fallo tra 100ms nel thread principale"
        self.root.after(100, _safe_work)

    def _update_progress(self):
        """
        CUORE UNIVERSALE: Gestisce la barra E forza il cambio radio (Watchdog Aggressivo).
        """
        try:
            # Evita errori in chiusura
            if getattr(self, '_is_closing', False): return

            # 1. Recupera dati dal Player (La Verità Assoluta)
            t, d = 0, 1
            if hasattr(self, 'player') and self.player and hasattr(self.player, 'player'):
                mpv = self.player.player
                t = mpv.time_pos or 0
                d = mpv.duration or 1

            # 2. Aggiorna Grafica (Slider e Tempo)
            if d > 0:
                pct = (t / d) * 100
                
                # Aggiorna slider solo se non lo stiamo trascinando
                if not getattr(self, 'is_dragging', False):
                    if hasattr(self.ui, 'slider_var'):
                        self.ui.slider_var.set(pct)
                
                # Aggiorna testo
                if hasattr(self.ui, 'lbl_time'):
                    self.ui.lbl_time.config(text=f"{self.format_time(t)} / {self.format_time(d)}")

            # 3. WATCHDOG RADIO (VERSIONE CORRETTA E ATTIVA)
            if hasattr(self, 'bg_manager') and self.bg_manager.is_playing:
                if not getattr(self, '_is_switching', False):
                    
                    # LOGICA: Se mancano < 2.5s O se siamo oltre il 98%
                    time_left = d - t
                    percentage = (t / d) * 100
                    
                    if d > 10 and (time_left < 2.5 or percentage > 98.0):
                        print(f"[WATCHDOG] Trigger attivato! (Pct: {percentage:.1f}%)")
                        self.bg_manager.next()

        except Exception:
            pass
        
        # IMPORTANTE: Richiama SE STESSO con il nome corretto (con underscore)
        self.root.after(500, self._update_progress)
