import mpv
import os
import sys
import atexit
import threading
import time
import platform
import fluidsynth
from .visualizer_logic import Visualizer 

class MidiPlayer:
    """Classe dedicata alla riproduzione dell'audio MIDI tramite FluidSynth."""
    def __init__(self):
        self.fs = fluidsynth.Synth()
        
        # --- MODIFICA DRIVER: FORZIAMO WAVEOUT ---
        # Windows LTSC spesso fallisce con dsound. Waveout è più sicuro.
        try:
            print("[MIDI] Tentativo avvio driver waveout...")
            self.fs.start(driver="waveout") 
        except Exception as e:
            print(f"[MIDI ERROR] Waveout fallito ({e}), provo fallback automatico...")
            self.fs.start() # Lascia scegliere a lui se waveout fallisce
        # -----------------------------------------

        # --- FIX PERCORSO SOUNDFONT PER EXE ---
        if getattr(sys, 'frozen', False):
            base_dir = os.path.dirname(sys.executable)
        else:
            base_dir = os.path.abspath(".")

        self.sf2_path = os.path.join(base_dir, "FluidR3_GM.sf2")
        
        self.sfid = -1
        if os.path.exists(self.sf2_path):
            self.sfid = self.fs.sfload(self.sf2_path)
            self.fs.program_select(0, self.sfid, 0, 0)
            print(f"[MIDI] SoundFont caricato con successo da: {self.sf2_path}")
        else:
            print(f"[ERRORE MIDI] SoundFont NON TROVATO in: {self.sf2_path}")

    def play_event(self, event):
        """Suona i singoli messaggi MIDI inviati dal visualizer."""
        if self.sfid == -1: return
        if event.type == 'note_on':
            self.fs.noteon(0, event.note, event.velocity)
        elif event.type == 'note_off':
            self.fs.noteoff(0, event.note)

    def set_volume(self, val):
        """Regola il guadagno di FluidSynth (0-100)."""
        # Fluidsynth usa un gain da 0.0 a 5.0
        gain = (float(val) / 100.0) * 1.5 
        self.fs.setting('synth.gain', gain)

    def stop_all(self):
        """Spegne tutte le note immediatamente."""
        for i in range(128):
            self.fs.noteoff(0, i)

class KaraokePlayer:
    def __init__(self, main_window=None):
        self.mw = main_window 
        
        # --- INIZIALIZZAZIONE MOTORE MIDI ---
        self.midi_engine = MidiPlayer()
        
        # --- FIX PERCORSO BLACK.MP4 ---
        current_script_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.abspath(os.path.join(current_script_dir, "..", ".."))
        self.black_file = os.path.join(project_root, "assets", "black.mp4")
        
        self.viz_manager = Visualizer()
        
        self._is_loading = False 
        self._is_closing = False 
        
        self.params = {
            "vo": "gpu",
            "hwdec": "auto",
            "keep_open": "yes",
            "idle": "yes",          
            "force_window": "yes",  
            "osc": "no",            
            "input_default_bindings": "no",
            "video_sync": "audio",
            "gpu-context": "d3d11" if platform.system() == "Windows" else "x11egl"
        }
        
        try:
            self.player = mpv.MPV(**self.params)
            self.sala_player = mpv.MPV(**self.params, title="SALA_KARAOKE", volume=0)
            
            self.sync_active = True
            threading.Thread(target=self._continuous_sync, daemon=True).start()
            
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
        self.midi_engine.stop_all() # Ferma MIDI precedenti
        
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
                    vp = self.viz_manager.get_current_video()
                    if vp and not os.path.isabs(vp) and getattr(sys, 'frozen', False):
                        vp = os.path.join(sys._MEIPASS, vp)
                    if vp and os.path.exists(vp):
                        viz_path_ready = vp

            if self.player: self.player.loadfile(path, "replace")
            if self.sala_player: self.sala_player.loadfile(path, "replace")
            
            time.sleep(0.5)
            
            if self.player:
                if viz_path_ready:
                    self.player.command("video-add", viz_path_ready, "select")
                    self.player.vid = 1 

                self.player.volume = self.mw.bg_manager.base_volume if is_radio else 100
                self.player.mute = False
                self.player.loop_file = "inf" if loop else "no"
                self.player.pause = False 

            if self.sala_player:
                if viz_path_ready:
                    self.sala_player.command("video-add", viz_path_ready, "select")
                self.sala_player.volume = 0
                self.sala_player.mute = False
                self.sala_player.loop_file = "inf" if loop else "no"
                self.sala_player.pause = False

        except Exception as e:
            print(f"[PLAYER ERROR] {e}")
        finally:
            self._is_loading = False

    def stop(self):
        try:
            self._is_loading = False
            self.midi_engine.stop_all()
            if self.player: self.player.command("stop")
            if self.sala_player: self.sala_player.command("stop")
        except: pass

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
            if not self.sala_player: return
            if getattr(self.sala_player, 'window_minimized', 'yes') == 'yes':
                self.sala_player.window_minimized = "no"
                self.sala_player.fullscreen = "yes"
            else:
                self.sala_player.window_minimized = "yes"
        except: pass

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
        try:
            speed = 2**(float(val)/12.0)
            if self.player: self.player.speed = speed
            if self.sala_player: self.sala_player.speed = speed
        except: pass

    def set_volume(self, val):
        try: 
            if self.player: self.player.volume = float(val)
            self.midi_engine.set_volume(val) # Sincronizza volume MIDI
        except: pass

    def _continuous_sync(self):
        while self.sync_active:
            try:
                if self._is_closing: break
                if self.player and self.sala_player and not self.player.pause:
                    p_t = self.player.time_pos
                    s_t = self.sala_player.time_pos
                    if p_t is not None and s_t is not None and abs(p_t - s_t) > 0.5:
                        self.sala_player.time_pos = p_t
            except: pass
            time.sleep(1.0) 

    def cleanup(self):
        self._is_closing = True
        self.sync_active = False
        try:
            self.midi_engine.stop_all()
            if self.player: self.player.terminate()
            if self.sala_player: self.sala_player.terminate()
        except: pass