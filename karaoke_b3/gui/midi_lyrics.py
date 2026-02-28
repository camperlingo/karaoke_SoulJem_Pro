import tkinter as tk
import mido
import time

class MidiLyricsPopup:
    def __init__(self, root, main_app_ref):
        self.root = root 
        self.main_app = main_app_ref 
        
        self.win = tk.Toplevel(root)
        self.win.title("KARAOKE PROMPTER")
        
        screen_w = self.win.winfo_screenwidth()
        w, h = 900, 350 
        x = 0
        y = 0 
        
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        self.win.config(bg="black")
        self.win.attributes("-topmost", True)
        
        self.canvas = tk.Canvas(self.win, bg="black", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=20, pady=20)
        
        self.lines = [] 
        self.is_running = False
        self.current_line_idx = 0 
        self.is_destroyed = False
        
        # Mirror Variables
        self.mirror_win = None
        self.mirror_canvas = None # Ora usiamo una Canvas anche per il Mirror
        
        self.win.protocol("WM_DELETE_WINDOW", self.stop)

    def load_lyrics(self, midi_path):
        self.lines = []
        self.canvas.delete("all")
        if self.mirror_canvas: self.mirror_canvas.delete("all")
        self.current_line_idx = 0
        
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
                        if buffer_words: self._flush_line(buffer_words)
                        buffer_words = []
                        continue
                    if not clean_text: continue
                    if is_new_line and buffer_words:
                        self._flush_line(buffer_words)
                        buffer_words = []
                    buffer_words.append({'text': clean_text, 'time': current_time})
            if buffer_words: self._flush_line(buffer_words)
            
            print(f"[LYRICS] Righe caricate: {len(self.lines)}")
            if len(self.lines) > 0:
                self._draw_scene(0, 0.0)
            else:
                self._redraw_static("NESSUN TESTO KARAOKE")
                
        except Exception as e:
            self._redraw_static("ERRORE LETTURA")

    def _flush_line(self, words):
        if not words: return
        start = words[0]['time']
        end = words[-1]['time'] + 2.0 
        full_text = "".join([w['text'] for w in words])
        self.lines.append({'start': start, 'end': end, 'words': words, 'full_text': full_text})

    def start(self):
        if not self.lines: return
        self.win.deiconify()
        self.is_running = True
        self.is_destroyed = False
        self._animate()

    def stop(self):
        self.is_running = False
        self.is_destroyed = True
        try:
            if self.win.winfo_exists(): self.win.destroy()
        except: pass
        try:
            if self.mirror_win: self.mirror_win.destroy()
        except: pass

    def reset_to_start(self):
        self.current_line_idx = 0
        self._draw_scene(0, 0.0)

    def toggle_mirror(self):
        if self.mirror_win and self.mirror_win.winfo_exists():
            self.mirror_win.destroy()
            self.mirror_win = None
            self.mirror_canvas = None
        else:
            self.create_mirror_window()

    def create_mirror_window(self):
        if self.mirror_win and self.mirror_win.winfo_exists(): return 
        self.mirror_win = tk.Toplevel(self.root)
        self.mirror_win.title("SALA_KARAOKE")
        self.mirror_win.configure(bg="black")
        
        # --- LOGICA INTELLIGENTE AUTO-MONITOR ---
        total_width = self.root.winfo_screenwidth()
        
        if total_width > 2000:
            print("[SISTEMA] Secondo monitor rilevato! Sposto il Testo MIDI sull'HDMI.")
            # Calcoliamo lo spostamento in base alla larghezza del PC principale
            pc_width = 1920 if total_width > 3000 else 1366 
            self.mirror_win.geometry(f"1280x720+{pc_width}+0")
            self.mirror_win.attributes("-fullscreen", True)
        else:
            print("[SISTEMA] Un solo monitor rilevato. Avvio Testo MIDI in Modalità Sicura.")
            self.mirror_win.geometry("900x600") 
        
        # --- ORA USIAMO UNA CANVAS ANCHE QUI ---
        self.mirror_canvas = tk.Canvas(self.mirror_win, bg="black", highlightthickness=0)
        self.mirror_canvas.pack(fill="both", expand=True, padx=40, pady=40)

    def _animate(self):
        if not self.is_running or self.is_destroyed: return
        try:
            if not self.win.winfo_exists():
                self.is_running = False
                return

            now = 0.0
            is_paused = True
            if hasattr(self.main_app, 'get_current_midi_time'):
                now = self.main_app.get_current_midi_time()
                is_paused = self.main_app.is_paused
            elif hasattr(self.main_app, 'midi_current_pos'):
                now = self.main_app.midi_current_pos
                is_paused = getattr(self.main_app, 'is_paused', True)
            
            if not is_paused:
                if self.current_line_idx < len(self.lines) - 1:
                    next_line = self.lines[self.current_line_idx + 1]
                    if now >= next_line['start'] - 0.5:
                        self.current_line_idx += 1
                
                if self.current_line_idx > 0:
                    current_start = self.lines[self.current_line_idx]['start']
                    if now < current_start - 5.0:
                        self.current_line_idx = 0
                
            self._draw_scene(self.current_line_idx, now)

        except Exception: pass
        
        if self.is_running:
            self.win.after(30, self._animate) 

    def _draw_scene(self, idx, now):
        # Disegna sulla finestra operatore
        if self.win.winfo_exists():
            self._paint_canvas(self.canvas, idx, now)
        
        # Disegna sulla finestra sala (Se esiste)
        if self.mirror_win and self.mirror_win.winfo_exists() and self.mirror_canvas:
            self._paint_canvas(self.mirror_canvas, idx, now)

    def _paint_canvas(self, canvas, idx, now):
        """Funzione di disegno universale per Operatore e Sala"""
        try:
            canvas.delete("all")
            w = canvas.winfo_width()
            h = canvas.winfo_height()
            cy = h / 2 - 20 
            
            if idx < 0: idx = 0
            if idx >= len(self.lines): return

            # RIGA CORRENTE (Evidenziata)
            line = self.lines[idx]
            # Adatta font in base alla finestra (Sala più grande)
            font_size = 38
            if w > 1200: font_size = 55 # Sala grande
            font_main = ("Arial", font_size, "bold") 
            
            tmp_id = canvas.create_text(0,0, text=line['full_text'], font=font_main)
            bbox = canvas.bbox(tmp_id)
            canvas.delete(tmp_id)
            if bbox:
                total_width = bbox[2] - bbox[0]
                cursor_x = (w / 2) - (total_width / 2)
                
                for word in line['words']:
                    color = "#ffff00" if now >= word['time'] else "white"
                    txt_id = canvas.create_text(cursor_x, cy, text=word['text'], 
                                                     fill=color, font=font_main, anchor="w")
                    bbox_w = canvas.bbox(txt_id)
                    if bbox_w: cursor_x += (bbox_w[2] - bbox_w[0])

            # RIGHE FUTURE
            spacing = int(font_size * 1.5)
            for i in range(1, 4): 
                future_idx = idx + i
                if future_idx < len(self.lines):
                    txt = self.lines[future_idx]['full_text']
                    col = "#cccccc" if i==1 else "#888888"
                    if i == 3: col = "#444444"
                    canvas.create_text(w/2, cy + (spacing * i) + 10, text=txt, fill=col, 
                                            font=("Arial", int(font_size*0.6)), width=w-40, justify="center")
        except: pass

    def _redraw_static(self, msg):
        for cv in [self.canvas, self.mirror_canvas]:
            if cv:
                try:
                    cv.delete("all")
                    w = cv.winfo_width() if cv.winfo_width() > 1 else 800
                    h = cv.winfo_height() if cv.winfo_height() > 1 else 400
                    cv.create_text(w/2, h/2, text=msg, fill="cyan", font=("Arial", 24))
                except: pass
