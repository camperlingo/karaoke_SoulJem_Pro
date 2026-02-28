import multiprocessing
import threading
import time
import fluidsynth
import mido
import os
import platform

class AudioServer(multiprocessing.Process):
    def __init__(self, pipe, soundfont_path):
        super().__init__()
        self.pipe = pipe
        self.sf_path = soundfont_path
        
        # Variabili Audio
        self.fs = None  # FANTASMA! All'avvio non accendiamo nulla.
        self.driver = None
        self.sf_id = -1
        
        # Variabili Player (Sequencer Manuale)
        self.mid = None
        self.playing_thread = None
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        
        # Stato
        self.is_playing = False
        self.is_paused = False
        self.current_midi_path = None
        
        # Parametri Live
        self.tempo_scale = 1.0
        self.transpose = 0
        self.volume = 70
        self.muted_channels = set() # Set per accesso veloce

    def _accendi_motore(self):
        """Lazy Loading: Accende la scheda audio SOLO quando serve"""
        if self.fs is not None:
            return

        print("[AUDIO SERVER] ⚡ Avvio Sintonizzatore MIDI On-Demand...")
        self.fs = fluidsynth.Synth()

        if platform.system() != "Windows":
            # IL DRIVER IMPERATORE: PulseAudio
            self.fs.setting('audio.driver', 'pulseaudio')
            
            # --- LA FORMULA MATEMATICA DEFINITIVA (Consigliata dal Log) ---
            self.fs.setting('synth.sample-rate', 48000.0) # Il tuo valore nativo!
            self.fs.setting('audio.period-size', 512)     # Secchio piccolo (Reattività ai comandi)
            self.fs.setting('audio.periods', 16)          # Tanti secchi (Protezione totale CPU)
            self.fs.setting('synth.polyphony', 128)       # Nessuna nota tagliata
            self.fs.setting('synth.cpu-cores', 1)
            
            # --- LA CURA DIMAGRANTE PER LA CPU ---
            self.fs.setting('synth.chorus.active', False)
            self.fs.setting('synth.reverb.active', False)

        # Avvio Driver Audio
        if platform.system() == "Windows":
            try: self.fs.start(driver="waveout")
            except:
                try: self.fs.start()
                except: pass
        else:
            # Ricordiamoci PulseAudio!
            try: self.fs.start(driver="pulseaudio")
            except Exception as e: print(f"[AUDIO SERVER CRITICAL] Driver error: {e}")

        # Caricamento SoundFont
        if os.path.exists(self.sf_path):
            self.sf_id = self.fs.sfload(self.sf_path)
            print(f"[AUDIO SERVER] SoundFont caricato: {self.sf_path}")
            
            # --- IL COLPEVOLE DEI GRAFFI (CLIPPING) ---
            # Abbassiamo il volume base da 2.0 a 0.5 per evitare la distorsione
            gain = self.volume / 100.0 * 0.5
            self.fs.setting('synth.gain', gain)
        else:
            print(f"[AUDIO SERVER ERROR] SoundFont non trovato in: {self.sf_path}")

    def run(self):
        print(f"[AUDIO SERVER] Processo in ascolto (Zero spreco risorse)...")
        
        try:
            # 2. Loop Ascolto Comandi (Main Thread del Processo)
            running = True
            while running:
                if self.pipe.poll(0.01): 
                    try:
                        cmd, data = self.pipe.recv()
                        
                        if cmd == "LOAD":
                            self.load_midi(data)
                        elif cmd == "PLAY":
                            self.play()
                        elif cmd == "PAUSE":
                            self.pause()
                        elif cmd == "STOP":
                            self.stop_playback()
                        elif cmd == "REWIND":
                            self.rewind(data) 
                        elif cmd == "VOLUME":
                            self.set_volume(float(data))
                        elif cmd == "PITCH":
                            self.transpose = int(data)
                        elif cmd == "TEMPO":
                            self.tempo_scale = float(data)
                        elif cmd == "MUTE":
                            ch, val = data
                            if val: self.muted_channels.add(ch)
                            else: self.muted_channels.discard(ch)
                            if self.fs:
                                self.fs.cc(ch, 7, 0 if val else int(self.volume * 1.27))
                        elif cmd == "TERMINATE":
                            running = False
                            self.stop_playback()
                            
                    except Exception as e:
                        print(f"[AUDIO SERVER CMD ERROR] {e}")
                
                time.sleep(0.005)

        except Exception as e:
            print(f"[AUDIO SERVER CRASH] {e}")
        finally:
            print("[AUDIO SERVER] Chiusura...")
            self.stop_playback()

    def load_midi(self, path):
        self.stop_playback()
        self.current_midi_path = path
        try:
            self.mid = mido.MidiFile(path)
            print(f"[AUDIO SERVER] MIDI Caricato (Mido): {path}")
        except Exception as e:
            print(f"[AUDIO SERVER ERROR] Load failed: {e}")
            self.mid = None

    def play(self):
        if not self.mid: return
        
        # ACCENDIAMO LA SCHEDA AUDIO SOLO ORA!
        self._accendi_motore()
        
        with self.lock:
            if self.is_playing and not self.is_paused: return 
            
            if self.is_paused:
                self.is_paused = False 
            else:
                self.stop_event.clear()
                self.is_playing = True
                self.is_paused = False
                self.playing_thread = threading.Thread(target=self._playback_loop, daemon=True)
                self.playing_thread.start()

    def pause(self):
        self.is_paused = True
        self.panic() 

    def stop_playback(self):
        self.stop_event.set() 
        if self.playing_thread and self.playing_thread.is_alive():
            self.playing_thread.join(timeout=0.2)
        
        self.is_playing = False
        self.is_paused = False
        self.panic()
        
        # SPEGNIMENTO ON-DEMAND! Rilasciamo PulseAudio!
        if self.fs:
            print("[AUDIO SERVER] 🛑 Spegnimento Sintonizzatore e rilascio Audio...")
            try: self.fs.delete()
            except: pass
            self.fs = None
            self.sf_id = -1

    def rewind(self, desired_state):
        print("[AUDIO SERVER] Rewind...")
        self.stop_playback()
        if self.current_midi_path:
            self.load_midi(self.current_midi_path)
            if desired_state == "PLAY":
                self.play()

    def set_volume(self, val):
        self.volume = val
        gain = val / 100.0 * 0.5  # <--- Modificato a 0.5 anche qui!
        if self.fs: self.fs.setting('synth.gain', gain)

    def panic(self):
        if self.fs:
            for ch in range(16):
                self.fs.cc(ch, 123, 0) 

    def _playback_loop(self):
        if not self.mid: return
        
        # Svuotiamo eventuali note appese prima di iniziare
        self.panic()
        
        # Usiamo l'orologio ad altissima precisione del processore
        current_perf_time = time.perf_counter()
        
        for msg in self.mid:
            if self.stop_event.is_set(): break
            
            while self.is_paused:
                if self.stop_event.is_set(): return
                time.sleep(0.05)
                # Resettiamo l'orologio quando togliamo la pausa
                current_perf_time = time.perf_counter() 
            
            if msg.time > 0:
                scale = max(0.1, self.tempo_scale)
                delay = msg.time / scale
                
                target_time = current_perf_time + delay
                
                # --- OROLOGIO IBRIDO (La cura definitiva per il Vinile) ---
                while True:
                    if self.stop_event.is_set(): return
                    
                    time_to_wait = target_time - time.perf_counter()
                    
                    if time_to_wait <= 0:
                        break # È scoccata l'ora esatta!
                    elif time_to_wait > 0.002:
                        # Se manca più di 2 millisecondi, la CPU dorme profondamente
                        time.sleep(time_to_wait - 0.002) 
                    else:
                        # Negli ultimi 2 millisecondi restiamo svegli per centrare il bersaglio!
                        pass 
                
                current_perf_time = target_time
            
            if not msg.is_meta and self.fs:
                if hasattr(msg, 'channel') and msg.channel in self.muted_channels:
                    continue
                
                if msg.type == 'note_on' or msg.type == 'note_off':
                    if msg.channel != 9: 
                        note = msg.note + self.transpose
                        note = max(0, min(127, note))
                    else:
                        note = msg.note
                    
                    if msg.type == 'note_on' and msg.velocity > 0:
                        self.fs.noteon(msg.channel, note, msg.velocity)
                    else:
                        self.fs.noteoff(msg.channel, note)
                
                elif msg.type == 'control_change':
                    self.fs.cc(msg.channel, msg.control, msg.value)
                
                elif msg.type == 'program_change':
                    self.fs.program_change(msg.channel, msg.program)
                
                elif msg.type == 'pitchwheel':
                    self.fs.pitch_bend(msg.channel, msg.pitch)

        self.is_playing = False
        print("[AUDIO SERVER] Fine brano.")
