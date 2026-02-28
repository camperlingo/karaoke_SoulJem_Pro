import os
import pygame

CHANNEL_COLORS = [
    (0, 255, 0), (255, 50, 50), (50, 100, 255), (255, 255, 0),
    (0, 255, 255), (255, 0, 255), (255, 128, 0), (150, 0, 255),
    (255, 255, 255), (100, 100, 100), (0, 128, 0), (128, 0, 0),
    (0, 0, 128), (128, 128, 0), (0, 128, 128), (128, 0, 128)
]

NOTE_NAMES_ENG = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_NAMES_ITA = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]

class PyGameVisualizer:
    def __init__(self, parent_id, width, height):
        self.width = width
        self.height = height
        self.notes = [] 
        self.chords_timeline = [] 
        self.surface = None
        self.font = None
        self.chord_font = None
        self.muted_channels = [] 
        self.solo_channel = None 
        self.notation_mode = "ENG" 

        print(f"[PYGAME INIT] Avvio Visualizer Hardware ({width}x{height})")
        
        try:
            # Pulizia sicura senza forzature
            for var in ["SDL_WINDOWID", "SDL_VIDEODRIVER"]:
                if var in os.environ: del os.environ[var]
                
            pygame.init()
            pygame.font.init()
            
            # Finestra bellissima, fluida e indipendente
            self.surface = pygame.display.set_mode((width, height), pygame.RESIZABLE)
            pygame.display.set_caption("MIDI Visualizer Roll")
            
            try: 
                self.font = pygame.font.SysFont("DejaVu Sans", 14)
                self.chord_font = pygame.font.SysFont("Arial", 24, bold=True)
            except: 
                self.font = pygame.font.SysFont(None, 14)
                self.chord_font = pygame.font.SysFont(None, 24)
            
        except Exception as e:
            print(f"[PYGAME ERROR] Init fallito: {e}")

        self.BG_COLOR = (20, 20, 20)
        self.LINE_COLOR = (200, 50, 50)
        self.CHORD_BAR_HEIGHT = 40 
        self.pixels_per_second = 120
        self.note_height = 2 
        self.min_note = 21 
        self.max_note = 108 
        denom = self.max_note - self.min_note
        self.note_scale = (self.height - self.CHORD_BAR_HEIGHT) / denom if denom > 0 else 1

    def set_notation(self, mode):
        self.notation_mode = mode

    def load_midi_data(self, mid_path):
        try:
            import mido
            mid = mido.MidiFile(mid_path)
            self.notes = []
            
            for track in mid.tracks:
                current_time = 0.0
                active_notes = {}
                for msg in track:
                    dt = mido.tick2second(msg.time, mid.ticks_per_beat, 500000) 
                    current_time += dt
                    if msg.type == 'note_on' and msg.velocity > 0:
                        active_notes[msg.note] = current_time
                    elif (msg.type == 'note_off') or (msg.type == 'note_on' and msg.velocity == 0):
                        if msg.note in active_notes:
                            start = active_notes.pop(msg.note)
                            duration = current_time - start
                            channel = msg.channel if hasattr(msg, 'channel') else 0
                            self.notes.append((start, duration, msg.note, channel))
            self.notes.sort(key=lambda x: x[0])
            self._analyze_chords() 
        except Exception as e: pass

    def set_muted_channels(self, channels):
        self.muted_channels = channels
        self._analyze_chords() 

    def set_solo_channel(self, channel):
        self.solo_channel = channel
        self._analyze_chords() 

    def _analyze_chords(self):
        self.chords_timeline = []
        if not self.notes: return
        time_step = 0.25
        valid_notes = [n for n in self.notes if self._is_note_visible(n[3])]
        if not valid_notes: return
        duration = valid_notes[-1][0] + valid_notes[-1][1]
        t = 0.0
        last_chord_name = ""
        chord_start_time = 0.0
        
        while t < duration:
            active_pitches = []
            for start, dur, pitch, ch in valid_notes:
                if ch == 9: continue 
                if start <= t and (start + dur) > t:
                    active_pitches.append(pitch)
                if start > t + 2: break 
            current_chord_name = self._identify_chord_raw(active_pitches)
            if current_chord_name != last_chord_name:
                if last_chord_name:
                    self.chords_timeline.append({'start': chord_start_time, 'end': t, 'name': last_chord_name})
                last_chord_name = current_chord_name
                chord_start_time = t
            t += time_step
            
        if last_chord_name:
             self.chords_timeline.append({'start': chord_start_time, 'end': duration, 'name': last_chord_name})

    def _is_note_visible(self, channel):
        if self.solo_channel is not None: return channel == self.solo_channel
        if channel in self.muted_channels: return False
        return True

    def _identify_chord_raw(self, pitches):
        if not pitches: return ""
        pitches = sorted(list(set([p % 12 for p in pitches])))
        if len(pitches) == 1 and self.solo_channel is not None: return f"{pitches[0]}:" 
        if len(pitches) < 2: return "" 
        root = pitches[0]
        intervals = set([(p - root) % 12 for p in pitches])
        chord_type = ""
        if 4 in intervals and 7 in intervals: chord_type = "" 
        elif 3 in intervals and 7 in intervals: chord_type = "m"
        elif 4 in intervals and 10 in intervals: chord_type = "7"
        elif 3 in intervals and 10 in intervals: chord_type = "m7"
        else: return "" 
        return f"{root}:{chord_type}"

    def _translate_chord(self, raw_chord):
        if not raw_chord: return ""
        try:
            parts = raw_chord.split(":")
            root_idx = int(parts[0])
            suffix = parts[1] if len(parts) > 1 else ""
            names = NOTE_NAMES_ITA if self.notation_mode == "ITA" else NOTE_NAMES_ENG
            return f"{names[root_idx]}{suffix}"
        except: return ""

    def update(self, time_ms):
        if not self.surface: return
        for event in pygame.event.get():
            if event.type == pygame.QUIT: return 
            elif event.type == pygame.VIDEORESIZE:
                self.width, self.height = event.w, event.h
                self.surface = pygame.display.set_mode((self.width, self.height), pygame.RESIZABLE)
                denom = self.max_note - self.min_note
                self.note_scale = (self.height - self.CHORD_BAR_HEIGHT) / denom if denom > 0 else 1

        self.surface.fill(self.BG_COLOR)
        t_now = time_ms / 1000.0
        cursor_x = 150 
        
        pygame.draw.rect(self.surface, (15, 15, 15), (0, 0, self.width, self.CHORD_BAR_HEIGHT))
        pygame.draw.line(self.surface, (60, 60, 60), (0, self.CHORD_BAR_HEIGHT), (self.width, self.CHORD_BAR_HEIGHT), 1)
        
        for chord in self.chords_timeline:
            if chord['end'] < t_now - 2: continue
            if chord['start'] > t_now + 10: break
            txt_str = self._translate_chord(chord['name'])
            if not txt_str: continue
            x_start = int(cursor_x + (chord['start'] - t_now) * self.pixels_per_second)
            color = (255, 255, 0) if chord['start'] <= t_now < chord['end'] else (180, 180, 180)
            if self.chord_font:
                txt_surf = self.chord_font.render(txt_str, True, color)
                if x_start > -50 and x_start < self.width:
                    pygame.draw.line(self.surface, (50, 50, 50), (x_start, 0), (x_start, self.CHORD_BAR_HEIGHT), 1)
                    self.surface.blit(txt_surf, (x_start + 5, 8))

        pygame.draw.line(self.surface, self.LINE_COLOR, (cursor_x, 0), (cursor_x, self.height), 2)
        
        for start, duration, pitch, channel in self.notes:
            if not self._is_note_visible(channel): continue
            if start + duration < t_now - 2: continue
            if start > t_now + 8: break
            
            x = int(cursor_x + (start - t_now) * self.pixels_per_second)
            w = int(duration * self.pixels_per_second)
            if w < 2: w = 2
            normalized_pitch = pitch - self.min_note
            y = self.height - int(normalized_pitch * self.note_scale) - self.note_height - 2
            color = CHANNEL_COLORS[channel % 16]

            if x + w > 0 and x < self.width:
                pygame.draw.rect(self.surface, color, (x, y, w, self.note_height))

        if self.font:
            lang = "ITA" if self.notation_mode == "ITA" else "ENG"
            mode = f"SOLO: {self.solo_channel+1}" if self.solo_channel is not None else "ALL"
            info = self.font.render(f"{lang} | {mode}", True, (100, 100, 100))
            self.surface.blit(info, (self.width - 100, self.height - 20))

        # La magia fluida originale
        pygame.display.flip()

    def quit(self):
        try: pygame.quit()
        except: pass
        self.surface = None
