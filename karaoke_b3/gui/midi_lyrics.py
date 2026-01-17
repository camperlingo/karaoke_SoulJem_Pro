import tkinter as tk
import mido

class MidiLyricsPopup:
    def __init__(self, root, player_ref, on_close_callback=None):
        self.root = root # Può essere None
        self.player = player_ref 
        self.on_close = on_close_callback
        
        # Se root è None, usiamo win come master per after()
        self.win = tk.Toplevel(root) if root else tk.Toplevel()
        self.win.title("KARAOKE PROMPTER")
        self.win.geometry("800x500") 
        self.win.config(bg="black")
        self.win.attributes("-topmost", True)
        
        self.canvas = tk.Canvas(self.win, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=20, pady=20)
        
        self.lines = [] 
        self.current_line_idx = -1
        self.is_running = False
        
        self.win.protocol("WM_DELETE_WINDOW", self._on_close)

    def load_lyrics(self, midi_path):
        self.lines = []
        self.current_line_idx = -1
        self.canvas.delete("all")
        try:
            mid = mido.MidiFile(midi_path)
            current_time = 0.0
            buffer_words = [] 
            for msg in mid:
                current_time += msg.time
                if msg.type in ['lyrics', 'text']:
                    text = msg.text
                    if not text: continue
                    raw = text.replace('\r', '').replace('\n', '')
                    is_new_line = (raw.startswith('/') or raw.startswith('\\') or raw.strip() == "")
                    clean_text = raw.replace('/', '').replace('\\', '')
                    if not clean_text and is_new_line:
                        if buffer_words:
                            self._flush_line(buffer_words)
                            buffer_words = []
                        continue
                    if not clean_text: continue
                    if is_new_line and buffer_words:
                        self._flush_line(buffer_words)
                        buffer_words = []
                    buffer_words.append({'text': clean_text, 'time': current_time})
            if buffer_words:
                self._flush_line(buffer_words)
                
            print(f"[LYRICS] Righe caricate correttamente: {len(self.lines)}")
            if len(self.lines) > 0:
                self._redraw_static("PRONTI A CANTARE...")
                # NON avviamo subito l'animazione qui, aspettiamo il Play dal Mixer
            else:
                self._redraw_static("NESSUN TESTO KARAOKE TROVATO")
        except Exception as e:
            print(f"[LYRICS] Errore critico: {e}")
            self._redraw_static("ERRORE LETTURA MIDI")

    def _flush_line(self, words):
        if not words: return
        start = words[0]['time']
        end = words[-1]['time'] + 2.0 
        self.lines.append({
            'start': start, 'end': end,
            'words': words, 'full_text': "".join([w['text'] for w in words])
        })

    def start(self):
        if not self.lines: return
        if not self.is_running:
            self.is_running = True
            self._animate()

    def stop(self):
        self.is_running = False

    def process_message(self, msg, current_time):
        """Metodo ponte per evitare crash."""
        pass 

    def _animate(self):
        if not self.is_running: return
        
        try:
            now = self.player.get_current_time()
        except:
            now = 0.0
        
        active_idx = -1
        for i, line in enumerate(self.lines):
            if now >= line['start'] - 2.0 and now < line['end']:
                active_idx = i
                break
        if active_idx == -1:
             for i, line in enumerate(self.lines):
                if line['start'] > now:
                    active_idx = i 
                    break
        
        self._draw_scene(active_idx, now)
        # FIX CRITICO: Usiamo self.win.after invece di self.root.after
        self.win.after(50, self._animate) 

    def _draw_scene(self, idx, now):
        self.canvas.delete("all")
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        cy = h / 2
        
        if idx == -1: return 

        if 0 <= idx < len(self.lines):
            line = self.lines[idx]
            font_main = ("Arial", 36, "bold")
            tmp_id = self.canvas.create_text(0,0, text=line['full_text'], font=font_main)
            bbox = self.canvas.bbox(tmp_id)
            self.canvas.delete(tmp_id)
            total_width = bbox[2] - bbox[0]
            start_x = (w / 2) - (total_width / 2)
            cursor_x = start_x
            for word in line['words']:
                color = "#ffff00" if now >= word['time'] else "white"
                txt_id = self.canvas.create_text(cursor_x, cy, text=word['text'], 
                                                 fill=color, font=font_main, anchor="w")
                bbox = self.canvas.bbox(txt_id)
                word_w = bbox[2] - bbox[0]
                cursor_x += word_w

        spacing = 70
        for i in range(1, 4):
            future_idx = idx + i
            if future_idx < len(self.lines):
                txt = self.lines[future_idx]['full_text']
                y_pos = cy + (spacing * i) + 10
                col = "#cccccc" if i==1 else "#888888"
                if i == 3: col = "#444444"
                self.canvas.create_text(w/2, y_pos, text=txt, fill=col, 
                                        font=("Arial", 22), width=w-20, justify="center")
        if idx - 1 >= 0:
            txt = self.lines[idx-1]['full_text']
            self.canvas.create_text(w/2, cy - spacing - 20, text=txt, fill="#333333", 
                                    font=("Arial", 20), width=w-20, justify="center")

    def _redraw_static(self, msg):
        self.canvas.delete("all")
        w = self.canvas.winfo_width() if self.canvas.winfo_width() > 1 else 800
        h = self.canvas.winfo_height() if self.canvas.winfo_height() > 1 else 500
        self.canvas.create_text(w/2, h/2, text=msg, fill="cyan", font=("Arial", 24))

    def set_position(self, x, y):
        self.win.geometry(f"+{int(x)}+{int(y)}")

    def _on_close(self):
        self.stop()
        self.win.destroy()
        if self.on_close: self.on_close()