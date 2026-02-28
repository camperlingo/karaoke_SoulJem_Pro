import mpv
import os
import sys
import atexit
import threading
import time
import platform
from .visualizer_logic import Visualizer 

class MidiPlayerDummy:
    """Fantoccio: l'audio MIDI è gestito interamente da AudioServer in un processo separato!"""
    def __init__(self): pass
    def stop_all(self): pass
    def set_volume(self, val): pass

class KaraokePlayer:
    def __init__(self, main_window=None):
        self.mw = main_window 
        self.midi_engine = MidiPlayerDummy() 
        
        current_script_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.abspath(os.path.join(current_script_dir, "..", ".."))
        self.black_file = os.path.join(project_root, "assets", "black.mp4")
        
        self.viz_manager = Visualizer()
        
        self._is_loading = False 
        self._is_closing = False 
        self.anticipo_attivo = True 
        
        # 1. PARAMETRI ORIGINALI ULTRA-LEGGERI
        self.params = {
            "vo": "gpu",
            "hwdec": "vaapi" if platform.system() != "Windows" else "auto",
            "hwdec-codecs": "h264,vc1,wmv3,hevc", 
            "profile": "fast",                 
            "vd-lavc-fast": "yes",             
            "vd-lavc-skiploopfilter": "all",   
            "keep_open": "yes",
            "idle": "yes",
            "osc": "no",
            "audio-display": "no", 
            "video_sync": "audio", 
            "cache": "yes",
            "demuxer-max-bytes": "800M",
            "demuxer-readahead-secs": "20",
        }
        
        try:
            # Player Operatore (L'unico che deve suonare!)
            self.player = mpv.MPV(**self.params)
            
            # 2. LA TUA INTUIZIONE: Spegniamo COMPLETAMENTE l'audio dalla Sala!
            sala_params = self.params.copy()
            sala_params["ao"] = "null" # La Sala non toccherà MAI la scheda audio!
            
            # Diciamo a MPV di preferire il secondo monitor (HDMI) se esiste
            sala_params["screen"] = "1"
            sala_params["fs-screen"] = "1"
            
            # --- DIMENSIONE FINESTRA NORMALE E GESTIBILE ---
            sala_params["geometry"] = "640x360"
            
            # Player Pubblico (Muto a livello hardware)
            self.sala_player = mpv.MPV(**sala_params, title="SALA_KARAOKE", force_window="yes")
            
            # Variabile sicura per il bottone della GUI
            self.is_sala_on = False
            
            # Mettiamolo IN BACKGROUND pulito all'avvio
            try:
                self.sala_player.window_minimized = True
            except: pass
            
            self.sync_active = True
            threading.Thread(target=self._continuous_sync, daemon=True).start()
            
            print("[PLAYER] Motore MPV (Singolo Audio) Inizializzato Correttamente.")
        except Exception as e:
            print(f"[ERRORE CRITICO PLAYER] {e}")

        atexit.register(self.cleanup)

    def get_time(self):
        try:
            if self.player: return self.player.time_pos or 0
        except: pass
        return 0

    def get_length(self):
        try:
            if self.player: return self.player.duration or 0
        except: pass
        return 0

    def is_paused(self):
        try:
            if self.player: return self.player.pause
        except: pass
        return False

    def load_media(self, path, pitch=0, start_paused=True, is_radio=False, start_time=0, loop=False):
        if not path or self._is_closing: return
        self.midi_engine.stop_all() 
        
        threading.Thread(target=self._load_media_thread, 
                         args=(path, pitch, start_paused, is_radio, start_time, loop), 
                         daemon=True).start()

    def _load_media_thread(self, path, pitch, start_paused, is_radio, start_time, loop):
        import sys
        
        wait_cycles = 0
        while self._is_loading and wait_cycles < 25: 
            time.sleep(0.1)
            wait_cycles += 1
            
        self._is_loading = True 

        try:
            is_url = path.startswith("http") or path.startswith("ytdl://")
            
            if getattr(sys, 'frozen', False) and not os.path.isabs(path) and not is_url:
                 base_path = sys._MEIPASS
                 path = os.path.join(base_path, path)

            viz_path_ready = None
            if is_radio:
                audio_exts = ('.mp3', '.wav', '.flac', '.m4a', '.wma', '.aac', '.ogg', '.webm')
                if path.lower().endswith(audio_exts):
                    vp = None
                    if self.viz_manager and hasattr(self.viz_manager, 'get_current_video'):
                        try: vp = self.viz_manager.get_current_video()
                        except: pass
                    
                    if not vp or not os.path.exists(str(vp)):
                        current_script_dir = os.path.dirname(os.path.abspath(__file__))
                        project_root = os.path.abspath(os.path.join(current_script_dir, "..", ".."))
                        vp = os.path.join(project_root, "assets", "logo_loop.mp4")

                    if vp and os.path.exists(str(vp)):
                        viz_path_ready = vp

            # 3. RIPRISTINO DELLA PAUSA INVISIBILE
            if self.player: self.player.pause = True
            if self.sala_player: self.sala_player.pause = True

            # NESSUN COMANDO STOP! Lasciamo che "replace" faccia il suo lavoro in modo sicuro
            if self.player: self.player.loadfile(path, "replace")
            if self.sala_player: self.sala_player.loadfile(path, "replace")
            
            time.sleep(0.5) # Diamo il tempo all'interfaccia di inglobare il video e al disco di leggere
            
            if self.player:
                if viz_path_ready:
                    try: self.player.command("video-add", viz_path_ready, "select")
                    except Exception: pass

                self.player.volume = self.mw.bg_manager.base_volume if is_radio else 100
                self.player.mute = False
                self.player.loop_file = "inf" if loop else "no"

            if self.sala_player:
                if viz_path_ready:
                    try: self.sala_player.command("video-add", viz_path_ready, "select")
                    except Exception: pass
                        
                self.sala_player.volume = 0
                self.sala_player.mute = True
                self.sala_player.loop_file = "inf" if loop else "no"

            self.set_pitch(pitch if pitch != 0 else 0)

            if self.player: self.player.pause = False
            if self.sala_player: self.sala_player.pause = False

            # --- FIX DEFINITIVO E DELICATO PER CINNAMON ---
            # Lasciamo che X11 e MPV finiscano totalmente di caricare e disegnare il video.
            # Solo dopo 800ms, il thread principale di Tkinter minimizzerà la finestra con calma.
            if self.sala_player and not getattr(self, 'is_sala_on', False):
                def _sicuro_minimizza():
                    try:
                        if self.sala_player:
                            self.sala_player.command("set", "window-minimized", "yes")
                    except: pass

                if self.mw and hasattr(self.mw, 'root'):
                    self.mw.root.after(800, _sicuro_minimizza)

        except Exception as e:
            print(f"[PLAYER THREAD ERROR] {e}")
        finally:
            self._is_loading = False

    def stop(self):
        try:
            self._is_loading = False
            self.midi_engine.stop_all()
            if self.player: self.player.command("stop")
            if self.sala_player: self.sala_player.command("stop")
        except: pass

    def load_logo(self):
        try:
            logo = None
            if self.viz_manager and hasattr(self.viz_manager, 'get_current_video'):
                try: logo = self.viz_manager.get_current_video()
                except: pass
            
            if not logo or not os.path.exists(str(logo)):
                current_script_dir = os.path.dirname(os.path.abspath(__file__))
                project_root = os.path.abspath(os.path.join(current_script_dir, "..", ".."))
                logo = os.path.join(project_root, "assets", "logo_loop.mp4")

            if logo and os.path.exists(str(logo)):
                # Carica il media, MA NON FORZARE L'APERTURA DELLA FINESTRA!
                self.load_media(logo, pitch=0, start_paused=False, loop=True, is_radio=True)
                
        except Exception as e:
            pass

    def load_black(self):
        if not os.path.exists(self.black_file): return
        try:
            if self.player: 
                self.player.loadfile(self.black_file, "replace")
                self.player.pause = False
            if self.sala_player: 
                self.sala_player.loadfile(self.black_file, "replace")
                self.sala_player.pause = False
        except: pass
    
    def toggle_sala(self):
        try:
            if not self.sala_player: return False
            
            if not hasattr(self, 'is_sala_on'):
                self.is_sala_on = False
                
            if self.is_sala_on:
                # Era accesa, togliamo il fullscreen e la minimizziamo (torna 640x360)
                self.sala_player.fullscreen = False
                self.sala_player.window_minimized = True
                self.is_sala_on = False
            else:
                # Era spenta, la accendiamo a tutto schermo!
                self.sala_player.window_minimized = False
                self.sala_player.fullscreen = True
                self.is_sala_on = True
                
            return self.is_sala_on
        except: return False

    def set_window(self, wid):
        try:
            if self.player: self.player.wid = str(wid)
        except: pass

    def toggle_pause(self, force_play=None):
        try:
            if not self.player: return
            new_state = not force_play if force_play is not None else not self.player.pause
            self.player.pause = new_state
            self.sala_player.pause = new_state
        except: pass

    def set_pitch(self, val):
        """
        Cambia il Pitch al volo. 
        Agisce SOLO se il Turbo Pitch è abilitato nei Settings dell'app.
        """
        try:
            if not self.player: return
            
            # Leggiamo dalle impostazioni se il Turbo è attivo
            turbo_active = False
            settings_path = os.path.expanduser("~/karaoke_clean/settings.json")
            if os.path.exists(settings_path):
                try:
                    with open(settings_path, 'r') as f:
                        data = json.load(f)
                        turbo_active = data.get("audio", {}).get("turbo_pitch", False)
                except: pass

            # Se il pitch è 0 o il Turbo è SPENTO, non fa nulla (se c'è un pitch l'ha già fatto FFmpeg)
            if float(val) == 0.0 or not turbo_active:
                self.player.af = ""
                return

            print(f"[TURBO] Applico Pitch Real-Time: {val}")
            # Formula esatta per il pitch RubberBand in MPV
            pitch_factor = 2 ** (float(val) / 12.0)
            
            # Usiamo librubberband, il migliore algoritmo per il pitch senza toccare il tempo
            self.player.af = f"rubberband=pitch-scale={pitch_factor}"
            
        except Exception as e:
            print(f"[TURBO ERROR] {e}")

    def set_volume(self, val):
        try: 
            if self.player: self.player.volume = int(float(val))
        except: pass

    def set_anticipo_sala(self, attivo):
        self.anticipo_attivo = attivo

    def _continuous_sync(self):
        while self.sync_active:
            try:
                if self._is_closing: break
                
                # Sincronizziamo solo se entrambi i player stanno suonando
                if self.player and self.sala_player and not self.player.pause:
                    p_t = self.player.time_pos
                    s_t = self.sala_player.time_pos
                    
                    if p_t is not None and s_t is not None:
                        # --- NUOVA LOGICA ANTICIPO (0.3 Secondi) ---
                        target_time = p_t
                        if self.anticipo_attivo:
                            target_time = p_t + 0.3 # Spinge la sala in avanti di 0.3s

                        # Se la distanza tra il tempo reale della Sala e il tempo target è troppo grande (desync),
                        # forziamo il riallineamento
                        tolleranza = 0.5 
                        
                        if abs(s_t - target_time) > tolleranza:
                            # print(f"[SYNC] Riallineamento Sala. Target: {target_time:.2f} (Attuale: {s_t:.2f})")
                            self.sala_player.time_pos = target_time
                        # -------------------------------------------
                        
            except Exception as e:
                pass
            
            # Controlla il sync ogni mezzo secondo per essere sempre pronto
            time.sleep(0.5) 

    def cleanup(self):
        self._is_closing = True
        self.sync_active = False
        try:
            if self.player: 
                self.player.command("quit")
                self.player.terminate()
            if self.sala_player: 
                self.sala_player.command("quit")
                self.sala_player.terminate()
        except: pass
