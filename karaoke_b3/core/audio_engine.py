import fluidsynth
import time
import os
import sys

class FluidSynthEngine:
    def __init__(self):
        self.fs = fluidsynth.Synth()
        self.sfid = -1
        
        # --- 1. FIX DRIVER AUDIO (Waveout per EXE) ---
        # Come in player.py, forziamo waveout se dsound fallisce
        try:
            print("[ENGINE] Tentativo avvio driver waveout...")
            self.fs.start(driver="waveout")
        except Exception as e:
            print(f"[ENGINE] Waveout fallito ({e}), provo fallback automatico...")
            try:
                self.fs.start()
            except Exception as e2:
                print(f"[ENGINE CRITICAL] Impossibile avviare driver audio: {e2}")

        # --- 2. FIX PERCORSO SOUNDFONT (Dist vs Dev) ---
        if getattr(sys, 'frozen', False):
            # Se siamo nell'EXE, la cartella base è quella dell'eseguibile (dist)
            base_dir = os.path.dirname(sys.executable)
        else:
            # Se siamo in sviluppo, la cartella base è la root del progetto
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

        # Cerchiamo il file SF2
        sf2_name = "FluidR3_GM.sf2"
        self.sf2_path = os.path.join(base_dir, sf2_name)
        
        # Fallback: se non c'è nella root, prova in assets o engine (per sicurezza)
        if not os.path.exists(self.sf2_path):
             self.sf2_path = os.path.join(base_dir, "engine", sf2_name)

        if os.path.exists(self.sf2_path):
            self.sfid = self.fs.sfload(self.sf2_path)
            self.fs.program_select(0, self.sfid, 0, 0)
            print(f"[ENGINE] SoundFont caricato: {sf2_name}")
            
            # Reset canali
            print("[ENGINE] 🚀 Inizializzo tutti i 16 canali...")
            for i in range(16):
                self.fs.cc(i, 7, 100) # Volume 100
                self.fs.cc(i, 11, 127) # Expression 127
            print("[ENGINE] ✅ Canali pronti e volume al massimo.")
            
        else:
            print(f"[ENGINE ERROR] SoundFont non trovato in: {self.sf2_path}")

    def note_on(self, channel, note, velocity):
        """Suona una nota."""
        if self.sfid != -1:
            self.fs.noteon(channel, note, velocity)

    def note_off(self, channel, note):
        """Spegne una nota."""
        if self.sfid != -1:
            self.fs.noteoff(channel, note)

    def set_instrument(self, channel, bank, preset):
        """Cambia strumento."""
        if self.sfid != -1:
            self.fs.program_select(channel, self.sfid, bank, preset)

    def set_gain(self, volume):
        """Imposta il volume master (0.0 - 1.0 -> convertito in gain)."""
        # FluidSynth gain: 0.2 è basso, 1.0 è alto, 2.0+ può distorcere
        gain = float(volume) * 2.0 
        self.fs.setting('synth.gain', gain)

    def stop_all(self):
        """Spegne tutto (Panic)."""
        for i in range(16):
            self.fs.cc(i, 123, 0) # All Notes Off