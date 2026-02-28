import mido
try:
    from .midi_definitions import get_instrument_name
except ImportError:
    def get_instrument_name(prog, is_drum=False): return f"Prog {prog}"

class MidiEngine:
    def __init__(self):
        self.current_midi = None

    def scan_midi(self, file_path):
        channel_map = {i: None for i in range(16)}
        try:
            mid = mido.MidiFile(file_path)
            for track in mid.tracks:
                for msg in track:
                    if msg.type == 'program_change':
                        if 0 <= msg.channel <= 15 and channel_map[msg.channel] is None:
                            is_drum = (msg.channel == 9)
                            channel_map[msg.channel] = get_instrument_name(msg.program, is_drum)
            
            res = []
            for i in range(16):
                name = channel_map[i]
                if name is None:
                    name = "🥁 Standard Kit" if i == 9 else f"🎹 Grand Piano (Ch {i+1})"
                res.append(name)
            return res
        except: return [f"Ch {i+1}" for i in range(16)]
