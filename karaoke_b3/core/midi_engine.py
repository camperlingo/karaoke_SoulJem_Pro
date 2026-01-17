import mido
# Importa dal file midi_definitions che deve essere NELLA STESSA CARTELLA (core)
try:
    from .midi_definitions import get_instrument_name
except ImportError:
    # Fallback di sicurezza se non trova il file delle definizioni
    def get_instrument_name(prog, is_drum=False):
        if is_drum: return "🥁 Drums"
        return f"Prog {prog}"

class MidiEngine:
    def __init__(self):
        self.current_midi = None

    def scan_midi(self, file_path):
        """Scansiona il MIDI e trova i nomi veri degli strumenti."""
        print(f"[MIDI ENGINE] Scansione file: {file_path}")
        
        channel_map = {i: None for i in range(16)}
        
        try:
            mid = mido.MidiFile(file_path)
            
            for track in mid.tracks:
                for msg in track:
                    if msg.type == 'program_change':
                        if 0 <= msg.channel <= 15:
                            # Se non abbiamo ancora assegnato un nome a questo canale
                            if channel_map[msg.channel] is None:
                                is_drum = (msg.channel == 9) 
                                name = get_instrument_name(msg.program, is_drum)
                                channel_map[msg.channel] = name

            instrument_list = []
            for i in range(16):
                name = channel_map[i]
                if name is None:
                    if i == 9: 
                        name = "🥁 Standard Kit (Default)"
                    else:
                        # Se il file MIDI non dice nulla, è un Piano
                        name = f"🎹 Grand Piano (Default Ch {i+1})"
                instrument_list.append(name)
                
            return instrument_list

        except Exception as e:
            print(f"[MIDI ENGINE ERROR] {e}")
            return [f"Channel {i+1}" for i in range(16)]