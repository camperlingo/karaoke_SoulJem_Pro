import mido
import time
import threading

class MidiPlayer:
    def __init__(self):
        self.is_playing = False
        self.is_paused = False
        self.stop_signal = False
        self.current_mid = None
        self.output_port = None
        self.thread = None
        
        # Stato Audio Live
        self.pitch_shift = 0
        self.tempo_scale = 1.0 
        self.channel_mutes = [False] * 16 
        
        # MASTER CLOCK (Nuovo!)
        self.current_time = 0.0 # Tiene il tempo esatto della canzone

    def open_port(self):
        try:
            self.output_port = mido.open_output()
            print(f"[MIDI PLAYER] Porta audio aperta: {self.output_port.name}")
            return True
        except Exception as e:
            print(f"[MIDI PLAYER] Errore apertura porta audio: {e}")
            return False

    def load_file(self, file_path):
        try:
            self.current_mid = mido.MidiFile(file_path)
            print(f"[MIDI PLAYER] File caricato: {file_path}")
            return True
        except Exception as e:
            print(f"[MIDI PLAYER] Errore caricamento file: {e}")
            return False

    def play(self):
        if not self.current_mid or not self.output_port:
            print("[MIDI PLAYER] Nessun file caricato o porta non aperta!")
            return

        self.stop_signal = False
        self.is_playing = True
        self.is_paused = False
        
        # Avvia il thread audio
        self.thread = threading.Thread(target=self._play_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_signal = True
        self.is_playing = False
        self.panic() 

    def pause(self):
        self.is_paused = not self.is_paused 

    def set_mute(self, channel, state):
        self.channel_mutes[channel] = state
        if state:
            self._silence_channel(channel)

    def set_pitch(self, val):
        self.pitch_shift = val

    def set_tempo(self, val):
        if val < 0.1: val = 0.1
        self.tempo_scale = val

    def panic(self):
        if self.output_port:
            for ch in range(16):
                self.output_port.send(mido.Message('control_change', channel=ch, control=123, value=0))

    def _silence_channel(self, channel):
        if self.output_port:
            self.output_port.send(mido.Message('control_change', channel=channel, control=123, value=0))

    def get_current_time(self):
        """Restituisce il tempo attuale della canzone sincronizzato con la velocità"""
        return self.current_time

    # --- MOTORE AUDIO SINCRONIZZATO ---
    def _play_loop(self):
        print("[MIDI PLAYER] Start riproduzione...")
        self.current_time = 0.0 # Reset del tempo
        
        for msg in self.current_mid:
            if self.stop_signal: break
            
            while self.is_paused:
                if self.stop_signal: break
                time.sleep(0.1)

            # 1. Aggiorna il tempo MASTER (Sincronizza la grafica)
            self.current_time += msg.time

            # 2. Gestisci l'attesa (Sincronizza l'audio con la velocità)
            if msg.time > 0:
                safe_scale = max(0.1, self.tempo_scale)
                real_delay = msg.time / safe_scale
                time.sleep(real_delay)

            # 3. Invia messaggio
            if not msg.is_meta:
                if hasattr(msg, 'channel') and self.channel_mutes[msg.channel]:
                    continue 
                
                if msg.type in ['note_on', 'note_off']:
                    if msg.channel != 9: 
                        new_note = msg.note + self.pitch_shift
                        new_note = max(0, min(127, new_note))
                        msg = msg.copy(note=new_note)

                self.output_port.send(msg)

        print("[MIDI PLAYER] Fine riproduzione.")
        self.is_playing = False