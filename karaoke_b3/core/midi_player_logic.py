import mido
import threading
import time
import os
import sys

# --- IMPORTAZIONI MODULI ---
try:
    from .audio_engine import FluidSynthEngine
    from .midi_engine import MidiEngine
    from ..gui.midi_mixer import MidiMixerPopup
    from ..gui.midi_visualizer import MidiVisualizerPopup
    from ..gui.midi_lyrics import MidiLyricsPopup
except ImportError:
    # Fallback se i percorsi sono diversi (es. test locale)
    import sys
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'gui'))
    
    from audio_engine import FluidSynthEngine
    
    try:
        from midi_engine import MidiEngine
    except ImportError:
        class MidiEngine:
            def scan_midi(self, path): return []
    
    try:
        from midi_mixer import MidiMixerPopup
        from midi_visualizer import MidiVisualizerPopup
        from midi_lyrics import MidiLyricsPopup
    except ImportError:
        print("[WARN] Impossibile caricare le GUI. Modalità solo Audio.")
        MidiMixerPopup = None

class MidiPlayerLogic:
    def __init__(self, on_stop_callback=None):
        self.engine = FluidSynthEngine() 
        self.midi_scanner = MidiEngine()
        self.is_playing = False
        self.is_paused = False
        self.current_thread = None
        self._stop_event = False
        
        # Callback per riavviare la radio
        self.on_stop_callback = on_stop_callback

        # Riferimenti alle finestre
        self.mixer_win = None
        self.viz_win = None
        self.lyrics_win = None
        
        # Dati per sincronizzazione
        self.current_time = 0.0
        self.current_midi_path = None
        self.current_pitch = 0
        self.speed_factor = 1.0 # 1.0 = Normale, 0.5 = Lento, 1.5 = Veloce

    def play_file(self, midi_path, singer_name="Sconosciuto", pitch=0):
        if not os.path.exists(midi_path): return

        # 1. Ferma tutto
        self.stop(restart_radio=False)
        
        self.current_midi_path = midi_path
        self.current_pitch = pitch
        self.speed_factor = 1.0 # Reset velocità all'avvio
        
        # Scansiona strumenti
        instruments = self.midi_scanner.scan_midi(midi_path)
        
        # 2. Avvia Dashboard
        self._open_dashboard(midi_path, start_pitch=pitch, instruments=instruments)
        
        # 3. Prepara il Thread (PAUSA INIZIALE)
        self.is_paused = True 
        self._stop_event = False
        
        self.current_thread = threading.Thread(
            target=self._play_thread, 
            args=(midi_path,), 
            daemon=True
        )
        self.current_thread.start()
        print(f"[MIDI] File caricato e pronto: {os.path.basename(midi_path)}")

    def _open_dashboard(self, midi_path, start_pitch=0, instruments=None):
        if not MidiMixerPopup: return
        try:
            self.toggle_lyrics(True)
            self.toggle_visualizer(True)
            self.toggle_mixer(True)
            
            if self.viz_win and instruments:
                self.viz_win.set_instrument_list(instruments)
            
            if self.mixer_win and instruments:
                for i, name in enumerate(instruments):
                    self.mixer_win.set_instrument_name(i, name)

            try:
                screen_w = self.mixer_win.win.winfo_screenwidth()
                screen_h = self.mixer_win.win.winfo_screenheight()
                
                mix_w = 320
                mix_x = screen_w - mix_w - 10
                mix_y = 50
                self.mixer_win.win.geometry(f"{mix_w}x780+{mix_x}+{mix_y}")
                self.mixer_win.set_initial_pitch(start_pitch)
                
                if self.viz_win:
                    viz_w = 1200 
                    viz_h = 250
                    viz_x = 20 
                    viz_y = screen_h - viz_h - 80 
                    self.viz_win.set_position(viz_x, viz_y, viz_w)
                
                if self.lyrics_win:
                    lyr_w = 600
                    lyr_h = 200
                    lyr_x = mix_x - lyr_w - 20 
                    lyr_y = 50
                    self.lyrics_win.set_position(lyr_x, lyr_y)
            except:
                pass 

            print("[DASHBOARD] Cruscotto aperto e posizionato.")
        except Exception as e:
            print(f"[ERROR] Errore dashboard: {e}")

    def _close_dashboard(self):
        if self.lyrics_win:
            try: self.lyrics_win.win.destroy()
            except: pass
            self.lyrics_win = None
        if self.viz_win:
            try: self.viz_win.win.destroy()
            except: pass
            self.viz_win = None
        if self.mixer_win:
            try: self.mixer_win.win.destroy()
            except: pass
            self.mixer_win = None

    def toggle_lyrics(self, force_open=None):
        if self.lyrics_win:
            if force_open is True: return 
            try: self.lyrics_win.win.destroy()
            except: pass
            self.lyrics_win = None
        else:
            if force_open is False: return 
            if self.current_midi_path:
                self.lyrics_win = MidiLyricsPopup(None, self)
                self.lyrics_win.load_lyrics(self.current_midi_path)
                
                # ### FIX REOPEN: Se stiamo suonando, sincronizza subito! ###
                if self.is_playing:
                    # Forza un aggiornamento immediato con il tempo corrente
                    if hasattr(self.lyrics_win, 'process_message'):
                        # Passiamo un messaggio vuoto solo per triggerare l'update del tempo
                        self.lyrics_win.process_message(None, self.current_time)
                    if not self.is_paused:
                        self.lyrics_win.start()

    def toggle_visualizer(self, force_open=None):
        if self.viz_win:
            if force_open is True: return
            try: self.viz_win.win.destroy()
            except: pass
            self.viz_win = None
        else:
            if force_open is False: return
            if self.current_midi_path:
                self.viz_win = MidiVisualizerPopup(None, self, lambda: self.toggle_visualizer(False))
                self.viz_win.load_midi(self.current_midi_path)
                if self.midi_scanner:
                    instr = self.midi_scanner.scan_midi(self.current_midi_path)
                    self.viz_win.set_instrument_list(instr)
                
                # ### FIX REOPEN: Se stiamo suonando, avvia l'animazione e salta al tempo giusto ###
                if self.is_playing:
                    # Imposta manualmente il tempo interno del visualizer
                    if hasattr(self.viz_win, 'current_time'):
                        self.viz_win.current_time = self.current_time
                    
                    if not self.is_paused:
                        self.viz_win.start_animation()

    def toggle_mixer(self, force_open=None):
        if self.mixer_win:
            if force_open is True: return
            try: self.mixer_win.win.destroy()
            except: pass
            self.mixer_win = None
        else:
            if force_open is False: return
            self.mixer_win = MidiMixerPopup(None, self._handle_mixer_command)
            self.mixer_win.win.protocol("WM_DELETE_WINDOW", lambda: self.stop(restart_radio=True))
            self.mixer_win.set_initial_pitch(self.current_pitch)
            if self.midi_scanner and self.current_midi_path:
                instr = self.midi_scanner.scan_midi(self.current_midi_path)
                for i, name in enumerate(instr):
                    self.mixer_win.set_instrument_name(i, name)

    def _play_thread(self, midi_path):
        try:
            mid = mido.MidiFile(midi_path)
            self.is_playing = True
            self.current_time = 0.0
            
            # Attesa Pausa Iniziale
            while self.is_paused:
                if self._stop_event: return
                time.sleep(0.1)
            
            # --- FIX TEMPO: Ciclo Manuale invece di mid.play() ---
            for msg in mid:
                if self._stop_event: break
                
                # Gestione Pausa
                while self.is_paused:
                    if self._stop_event: return
                    time.sleep(0.1)

                # --- GESTIONE RITARDO DINAMICO (TEMPO) ---
                if msg.time > 0:
                    safe_speed = max(0.1, self.speed_factor) # Evita divisione per zero
                    time.sleep(msg.time / safe_speed)
                
                # Aggiorniamo il tempo corrente (usato dal visualizer)
                self.current_time += msg.time 
                
                if not msg.is_meta:
                    live_pitch = self.current_pitch 
                    
                    if msg.type == 'note_on':
                        shifted = max(0, min(127, msg.note + live_pitch))
                        self.engine.note_on(msg.channel, shifted, msg.velocity)
                        if self.viz_win and hasattr(self.viz_win, 'process_message'): 
                            self.viz_win.process_message(msg.copy(note=shifted))
                    
                    elif msg.type == 'note_off':
                        shifted = max(0, min(127, msg.note + live_pitch))
                        self.engine.note_off(msg.channel, shifted)
                        if self.viz_win and hasattr(self.viz_win, 'process_message'): 
                            self.viz_win.process_message(msg.copy(note=shifted))
                    
                    elif msg.type == 'program_change':
                        self.engine.set_instrument(msg.channel, 0, msg.program)

                if self.lyrics_win and hasattr(self.lyrics_win, 'process_message'):
                    self.lyrics_win.process_message(msg, self.current_time)

            if not self._stop_event:
                self.stop(restart_radio=True)

        except Exception as e:
            print(f"[MIDI ERROR] {e}")
            self.stop(restart_radio=True)

    def stop(self, restart_radio=True):
        self._stop_event = True
        self.engine.stop_all()
        self.is_playing = False
        self._close_dashboard()
        if restart_radio and self.on_stop_callback:
            self.on_stop_callback()

    def _handle_mixer_command(self, cmd_type, channel, value):
        if cmd_type == "stop":
            self.stop(restart_radio=True)
        
        elif cmd_type == "play_pause":
            if self.is_playing:
                self.is_paused = not self.is_paused
                print(f"[MIDI] {'PAUSA' if self.is_paused else 'RIPRENDI'}")
                if self.lyrics_win: 
                    if self.is_paused: self.lyrics_win.stop()
                    else: self.lyrics_win.start()
                if self.viz_win:
                    if self.is_paused: self.viz_win.stop_animation()
                    else: self.viz_win.start_animation()

        elif cmd_type == "rewind":
            print("[MIDI] Rewind...")
            if self.current_midi_path:
                self.play_file(self.current_midi_path, pitch=self.current_pitch)

        elif cmd_type == "mute":
            print(f"[MIXER] Mute Canale {channel+1}: {value}")
            self.set_mute(channel, value)
        
        elif cmd_type == "volume":
            print(f"[MIXER] Volume Master: {value}")
            if self.engine and hasattr(self.engine, 'set_gain'):
                self.engine.set_gain(value / 100.0)
            elif self.engine and hasattr(self.engine, 'fs'):
                 try: self.engine.fs.setting('synth.gain', value / 100.0)
                 except: pass

        elif cmd_type == "toggle_lyrics": self.toggle_lyrics()
        elif cmd_type == "toggle_viz": self.toggle_visualizer()
        elif cmd_type == "pitch": self.current_pitch = int(value)
        
        elif cmd_type == "tempo":
            self.speed_factor = float(value)
            print(f"[MIXER] Velocità impostata a: {int(self.speed_factor * 100)}%")

    def get_current_time(self): return self.current_time
    
    def set_mute(self, channel, is_muted):
        if self.engine and self.engine.fs:
            vol = 0 if is_muted else 100
            self.engine.fs.cc(channel, 7, vol)