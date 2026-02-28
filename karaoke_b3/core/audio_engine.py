import fluidsynth
import time
import os
import sys
import platform

class FluidSynthEngine:
    def __init__(self):
        # All'avvio NON creiamo il sintetizzatore. Zero spreco di CPU e Audio!
        self.fs = None 
        self.sfid = -1
        
        # --- PREPARAZIONE PERCORSO SOUNDFONT ---
        if getattr(sys, 'frozen', False):
            self.base_dir = os.path.dirname(sys.executable)
        else:
            self.base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

        self.sf2_name = "FluidR3_GM.sf2"
        self.sf2_path = os.path.join(self.base_dir, self.sf2_name)
        
        if not os.path.exists(self.sf2_path):
             self.sf2_path = os.path.join(self.base_dir, "engine", self.sf2_name)

    def _accendi_motore(self):
        """Metodo Segreto: Accende la scheda audio SOLO se serve veramente."""
        if self.fs is not None:
            return # È già acceso
            
        print("[ENGINE] ⚡ Accensione Sintonizzatore MIDI On-Demand...")
        self.fs = fluidsynth.Synth()
        
        # FIX LINUX: Diamo il "calmante" al MIDI
        if platform.system() != "Windows":
            self.fs.setting('audio.driver', 'pulseaudio')
            self.fs.setting('audio.periods', 8)
            self.fs.setting('audio.period-size', 4096)
            self.fs.setting('synth.cpu-cores', 1)
            self.fs.setting('synth.polyphony', 64)
        
        # AVVIO DRIVER AUDIO
        if platform.system() == "Windows":
            try: self.fs.start(driver="waveout")
            except: 
                try: self.fs.start()
                except: pass
        else:
            try: self.fs.start()
            except Exception as e: print(f"[ENGINE CRITICAL] Impossibile avviare driver audio: {e}")

        # CARICAMENTO SOUNDFONT
        if os.path.exists(self.sf2_path):
            self.sfid = self.fs.sfload(self.sf2_path)
            self.fs.program_select(0, self.sfid, 0, 0)
            print(f"[ENGINE] SoundFont caricato: {self.sf2_name}")
            
            for i in range(16):
                self.fs.cc(i, 7, 100) # Volume 100
                self.fs.cc(i, 11, 127) # Expression 127
        else:
            print(f"[ENGINE ERROR] SoundFont non trovato in: {self.sf2_path}")

    def note_on(self, channel, note, velocity):
        """Suona una nota. Se il motore è spento, lo accende al volo!"""
        if self.fs is None: self._accendi_motore()
        
        if self.sfid != -1:
            self.fs.noteon(channel, note, velocity)

    def note_off(self, channel, note):
        if self.fs is not None and self.sfid != -1:
            self.fs.noteoff(channel, note)

    def set_instrument(self, channel, bank, preset):
        """Cambia strumento. Se il motore è spento, lo accende al volo!"""
        if self.fs is None: self._accendi_motore()
            
        if self.sfid != -1:
            self.fs.program_select(channel, self.sfid, bank, preset)

    def set_gain(self, volume):
        if self.fs is not None:
            gain = float(volume) * 2.0 
            self.fs.setting('synth.gain', gain)

    def stop_all(self):
        """Spegne le note e DISTRUGGE il motore liberando la scheda audio!"""
        if self.fs is not None:
            print("[ENGINE] 🛑 Spegnimento MIDI. Libero la scheda audio PulseAudio...")
            for i in range(16):
                self.fs.cc(i, 123, 0) # All Notes Off
            
            # Stacchiamo fisicamente la spina a FluidSynth
            try:
                self.fs.delete()
            except:
                pass
            
            # Lo riportiamo allo stato di fantasma!
            self.fs = None
            self.sfid = -1
