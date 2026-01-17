import tkinter as tk
from tkinter import ttk
import mido

class MidiVisualizerPopup:
    def __init__(self, root, player_ref, stop_callback):
        print("👀 [VISUALIZER] Inizializzazione: FULL RANGE VIEW") 
        self.root = root 
        self.player = player_ref 
        self.stop_callback = stop_callback
        
        self.win = tk.Toplevel()
        self.win.title("WORKSTATION: SPARTITO INTERATTIVO")
        self.win.config(bg="black")
        self.win.attributes("-topmost", True)
        
        self.use_italian = True 
        
        # --- LATO SINISTRO ---
        self.left_frame = tk.Frame(self.win, bg="#1a1a1a", width=320)
        self.left_frame.pack(side="left", fill="y")
        self.left_frame.pack_propagate(False)

        row_top = tk.Frame(self.left_frame, bg="#1a1a1a")
        row_top.pack(fill="x", padx=10, pady=10)

        self.btn_lang = tk.Button(row_top, text="ITA", bg="#008800", fg="white", width=4,
                                  font=("Arial", 9, "bold"), command=self._toggle_language)
        self.btn_lang.pack(side="left", padx=(0, 10))

        self.combo_var = tk.StringVar()
        self.combo = ttk.Combobox(row_top, textvariable=self.combo_var, state="readonly")
        self.combo.pack(side="left", fill="x", expand=True)
        self.combo.bind("<<ComboboxSelected>>", self._on_instrument_selected)
        self.combo.set("Caricamento...")

        self.panel_data = tk.Frame(self.left_frame, bg="#1a1a1a")
        self.panel_data.pack(fill="x", padx=10, pady=5)

        frame_note = tk.Frame(self.panel_data, bg="#222", bd=1, relief="sunken", width=130, height=90)
        frame_note.pack(side="left", fill="both", expand=True, padx=(0, 5))
        frame_note.pack_propagate(False)
        tk.Label(frame_note, text="NOTA", bg="#222", fg="#888", font=("Arial", 8)).pack(pady=(2,0))
        self.lbl_note = tk.Label(frame_note, text="--", font=("Arial", 24, "bold"), bg="#222", fg="#00ccff")
        self.lbl_note.pack(expand=True)

        frame_chord = tk.Frame(self.panel_data, bg="#222", bd=1, relief="sunken", width=130, height=90)
        frame_chord.pack(side="right", fill="both", expand=True, padx=(5, 0))
        frame_chord.pack_propagate(False)
        tk.Label(frame_chord, text="ACCORDO", bg="#222", fg="#888", font=("Arial", 8)).pack(pady=(2,0))
        self.lbl_chord = tk.Label(frame_chord, text="--", font=("Arial", 20, "bold"), bg="#222", fg="#ffaa00")
        self.lbl_chord.pack(expand=True)

        # --- CANVAS ---
        self.canvas_height = 210 
        self.canvas = tk.Canvas(self.win, bg="black", height=self.canvas_height, highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)

        self.notes = []        
        self.chord_track = [] 
        self.is_running = False
        self.pixels_per_second = 100 # Leggermente più lento per vedere meglio
        self.filter_channel = None 
        self.channel_map = {}
        
        self.colors = ["#ff5555", "#55ff55", "#5555ff", "#ffff55", "#ff55ff", "#55ffff", "#ffaa00", "#00aaff",
                       "#aa00ff", "#ffffff", "#888888", "#ff0000", "#00ff00", "#0000ff", "#ffff00", "#00ffff"]

        self._init_piano_grid()
        self.win.protocol("WM_DELETE_WINDOW", self._on_close)

    def set_position(self, x, y, width=1000):
        try:
            self.win.geometry(f"{width}x{self.canvas_height}+{int(x)}+{int(y)}")
            self.win.update_idletasks()
        except: pass

    def _init_piano_grid(self):
        self.top_margin = 35 
        self.available_height = self.canvas_height - self.top_margin
        # --- FIX: RANGE ESTESO PER VEDERE TUTTE LE NOTE ---
        self.min_pitch = 21  # La0 (Pianoforte basso)
        self.max_pitch = 108 # Do8 (Pianoforte alto)
        # --------------------------------------------------
        self.pitch_range = self.max_pitch - self.min_pitch
        self.row_h = self.available_height / self.pitch_range 

    def _get_y_for_pitch(self, pitch):
        # Clamp per evitare crash se fuori range
        if pitch < self.min_pitch: pitch = self.min_pitch
        if pitch > self.max_pitch: pitch = self.max_pitch
        rel_pitch = pitch - self.min_pitch
        return self.canvas_height - (rel_pitch * self.row_h)

    def set_instrument_list(self, names_list):
        menu_items = ["TUTTI (Ascolto)"]
        self.channel_map = {} 
        for i, name in enumerate(names_list):
            label = f"{i+1}: {name}"
            menu_items.append(label)
            self.channel_map[label] = i 
        
        self.combo['values'] = menu_items
        if len(menu_items) > 0: self.combo.current(0)
        print(f"[VISUALIZER] Menu popolato con {len(menu_items)} voci.")

    def _on_instrument_selected(self, event=None):
        val = self.combo_var.get()
        for i in range(16):
            if hasattr(self.player, 'set_mute'): self.player.set_mute(i, False)

        if "TUTTI" in val:
            self.filter_channel = None
        else:
            ch_idx = self.channel_map.get(val)
            self.filter_channel = ch_idx
            if hasattr(self.player, 'set_mute'): self.player.set_mute(ch_idx, True)

        try:
            now = self.player.get_current_time()
            self.canvas.delete("all")
            self._draw_scene(now)
        except: pass

    def load_midi(self, file_path):
        self.canvas.delete("all")
        self.notes = []
        self.chord_track = []
        self.win.update_idletasks()
        
        try:
            mid = mido.MidiFile(file_path)
            # Ripristina mute se c'era
            if self.filter_channel is not None and hasattr(self.player, 'set_mute'):
                self.win.after(100, lambda: self.player.set_mute(self.filter_channel, True))

            current_time = 0.0
            active_notes = {}
            temp_notes_for_chords = [] 
            
            for msg in mid:
                current_time += msg.time
                if msg.type == 'note_on' and msg.velocity > 0:
                    active_notes[(msg.channel, msg.note)] = current_time
                    temp_notes_for_chords.append({'time': current_time, 'note': msg.note})
                    
                elif msg.type == 'note_off' or (msg.type == 'note_on' and msg.velocity == 0):
                    key = (msg.channel, msg.note)
                    if key in active_notes:
                        start = active_notes.pop(key)
                        y = self._get_y_for_pitch(msg.note)
                        # Salva la nota
                        self.notes.append({
                            'start': start, 'end': current_time,
                            'y': y, 'ch': msg.channel, 'note': msg.note
                        })
                        temp_notes_for_chords.append({'time': current_time, 'note': msg.note})

            self.notes.sort(key=lambda x: x['start'])
            print(f"[VISUALIZER LOAD] Note caricate: {len(self.notes)}") # DEBUG
            
            self._analyze_chords_track(temp_notes_for_chords)
            self._draw_scene(0.0)
            self.win.update()
            return True
        except Exception as e:
            print(f"❌ [VISUALIZER] Errore Load: {e}")
            return False

    def _analyze_chords_track(self, events):
        if not events: return
        duration = events[-1]['time']
        cursor = 0.0
        step = 0.5 
        while cursor < duration:
            notes_on = []
            for n in self.notes:
                if n['start'] <= cursor <= n['end']:
                    notes_on.append(n['note'])
            if notes_on:
                chord_data = self._detect_chord_data(notes_on)
                if chord_data:
                    if not self.chord_track or self.chord_track[-1]['root'] != chord_data['root']:
                        self.chord_track.append({
                            'time': cursor, 
                            'root': chord_data['root'], 
                            'suffix': chord_data['suffix']
                        })
            cursor += step

    def start_animation(self):
        if not self.is_running:
            self.is_running = True
            try:
                self.win.deiconify()
                self.win.lift()
            except: pass
            self._animate()

    def stop_animation(self):
        self.is_running = False

    def process_message(self, msg): pass

    def _animate(self):
        if not self.is_running: return
        try:
            if not self.win.winfo_exists():
                self.is_running = False
                return
            now = self.player.get_current_time()
            self.canvas.delete("all")
            self._draw_scene(now)
            self.win.after(33, self._animate)
        except: self.is_running = False

    def _draw_scene(self, now):
        try:
            w = self.win.winfo_width()
            # Disegna sfondo e griglia
            self.canvas.create_rectangle(0, 0, w, self.top_margin, fill="#222", outline="") 
            self.canvas.create_line(0, self.top_margin, w, self.top_margin, fill="#555", width=1)
            
            # Cursore
            cursor_x = 100 
            self.canvas.create_line(cursor_x, 0, cursor_x, self.canvas_height, fill="white", width=2, dash=(4,4))
            
            self._draw_notes_optimized(now, cursor_x, w)
            self._draw_chords_track(now, cursor_x)
        except: pass

    def _draw_notes_optimized(self, now, cursor_x, w):
        view_start = now
        view_end = now + 4.0 
        scale = self.pixels_per_second
        visible_notes_text = []
        
        for note in self.notes:
            if note['start'] > view_end: break 
            if note['end'] < view_start - 0.5: continue
            if self.filter_channel is not None and note['ch'] != self.filter_channel: continue 
            
            x1 = cursor_x + ((note['start'] - now) * scale)
            x2 = cursor_x + ((note['end'] - now) * scale)
            
            # Disegna solo se visibile
            if x2 > 0 and x1 < w:
                y = note['y']
                h = self.row_h - 1
                col = self.colors[note['ch'] % 16]
                if self.filter_channel is not None: col = "#00ff00" 
                
                self.canvas.create_rectangle(x1, y, x2, y+h, fill=col, outline="black")
                
                # Testo Nota (Do, Re, Mi...) dentro il rettangolo se c'è spazio
                if (x2 - x1) > 25: 
                    note_str = self._get_note_text(note['note'])
                    self.canvas.create_text(x1 + 5, y + h/2, text=note_str, anchor="w", font=("Arial", 8, "bold"), fill="black")
                
                if note['start'] <= now <= note['end']:
                    visible_notes_text.append(note['note'])

        if visible_notes_text:
            self.lbl_note.config(text=self._get_note_text(visible_notes_text[0]))
        else:
            self.lbl_note.config(text="--")

    def _draw_chords_track(self, now, cursor_x):
        view_start = now
        view_end = now + 4.0
        scale = self.pixels_per_second
        visible_chord = "--"

        for item in self.chord_track:
            t = item['time']
            if t > view_end: break 
            if t < view_start - 2.0: continue 

            root_txt = self._get_note_text(item['root'])
            full_chord_txt = f"{root_txt}{item['suffix']}"

            if t > view_start - 1.0:
                x = cursor_x + ((t - now) * scale)
                self.canvas.create_oval(x-3, self.top_margin-3, x+3, self.top_margin+3, fill="yellow", outline="")
                self.canvas.create_text(x, self.top_margin/2, text=full_chord_txt, fill="yellow", font=("Arial", 14, "bold"), anchor="center")
            
            if t <= now: visible_chord = full_chord_txt

        self.lbl_chord.config(text=visible_chord)

    def _toggle_language(self):
        self.use_italian = not self.use_italian
        self.btn_lang.config(text="ITA" if self.use_italian else "ENG", bg="#008800" if self.use_italian else "#444")

    def _get_note_text(self, note_num):
        if self.use_italian: names = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]
        else: names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        return names[note_num % 12]
        
    def _detect_chord_data(self, note_numbers):
        unique = sorted(list(set([n % 12 for n in note_numbers])))
        if not unique: return None
        root = unique[0]
        intervals = [n - root for n in unique]
        suffix = ""
        if [0, 4, 7] == intervals: suffix = " Maj"
        elif [0, 3, 7] == intervals: suffix = " min"
        elif [0, 4, 7, 10] == intervals or [0, 4, 10] == intervals: suffix = " 7"
        elif [0, 4, 7, 11] == intervals: suffix = " Maj7"
        elif len(intervals) >= 2: suffix = "" 
        else: return None
        return {'root': root, 'suffix': suffix}

    def _on_close(self):
        self.stop_animation()
        if self.stop_callback: self.stop_callback()
        try: self.win.destroy()
        except: pass