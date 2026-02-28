import tkinter as tk
from tkinter import ttk
import mido
import bisect

class MidiVisualizerPopup:
    def __init__(self, parent):
        self.win = tk.Toplevel(parent)
        self.win.title("WORKSTATION: SPARTITO INTERATTIVO")
        
        screen_w = self.win.winfo_screenwidth()
        screen_h = self.win.winfo_screenheight()
        w, h = 1100, 220 
        x = (screen_w - w) // 2
        y = screen_h - h - 60 
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        self.win.configure(bg="#000000")
        self.win.attributes("-topmost", True)
        
        self.player = None
        self.notes = []      
        self.note_times = [] 
        self.running = False
        self.pixels_per_sec = 150 
        self.selected_channel = -1
        self.notation_mode = "ITA"
        self.channel_map = {} 
        
        self.canvas = tk.Canvas(self.win, bg="#000000", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        
        self.panel_bg = tk.Frame(self.win, bg="#1a1a1a", width=260, height=300)
        self.panel_bg.place(x=0, y=0)
        
        self.btn_lang = tk.Button(self.win, text="ITA", bg="#008000", fg="white", 
                                font=("Arial", 9, "bold"), width=4, bd=1,
                                command=self.toggle_lang)
        self.btn_lang.place(x=10, y=10)
        
        self.combo_var = tk.StringVar()
        self.combo = ttk.Combobox(self.win, textvariable=self.combo_var, state="readonly", width=22)
        self.combo.place(x=60, y=12)
        self.combo.bind("<<ComboboxSelected>>", self.on_channel_select)
        
        self.frame_n = tk.Frame(self.win, bg="#111", bd=1, relief="solid")
        self.frame_n.place(x=10, y=50, width=110, height=60)
        tk.Label(self.frame_n, text="NOTA", bg="#111", fg="#666", font=("Arial", 7)).pack(side="top")
        self.lbl_note = tk.Label(self.frame_n, text="--", bg="#111", fg="cyan", font=("Arial", 20, "bold"))
        self.lbl_note.pack(expand=True)
        
        self.frame_c = tk.Frame(self.win, bg="#111", bd=1, relief="solid")
        self.frame_c.place(x=130, y=50, width=120, height=60)
        tk.Label(self.frame_c, text="ACCORDO", bg="#111", fg="#666", font=("Arial", 7)).pack(side="top")
        self.lbl_chord = tk.Label(self.frame_c, text="--", bg="#111", fg="orange", font=("Arial", 16, "bold"))
        self.lbl_chord.pack(expand=True)
        
        self.win.protocol("WM_DELETE_WINDOW", self.stop)

    def toggle_lang(self):
        self.notation_mode = "ENG" if self.notation_mode == "ITA" else "ITA"
        self.btn_lang.config(text=self.notation_mode)

    def on_channel_select(self, event):
        val = self.combo_var.get()
        if "TUTTI" in val:
            self.selected_channel = -1
            if self.player: 
                for c in range(16): self.player.set_mute(c, 0)
        else:
            ch = self.channel_map.get(val, -1)
            if ch != -1:
                self.selected_channel = ch
                if self.player:
                    for c in range(16): self.player.set_mute(c, 0)
                    self.player.set_mute(ch, 1)

    def get_note_text(self, n):
        ita = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]
        eng = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        return ita[n%12] if self.notation_mode=="ITA" else eng[n%12]

    def identify_chord(self, notes):
        if len(notes) < 2: return "--"
        root = notes[0]
        intervals = [n-root for n in notes]
        name = self.get_note_text(root)
        if 4 in intervals: return name
        if 3 in intervals: return name + "m"
        return name

    def set_instrument_list(self, instr_list):
        self.channel_map = {}
        display_list = ["TUTTI (Ascolto)"]
        for i, name in enumerate(instr_list):
            label = f"{i+1}: {name}"
            display_list.append(label)
            self.channel_map[label] = i 
        self.combo['values'] = display_list
        self.combo.current(0)

    def start_visualization(self, path, player):
        self.player = player
        self.notes = []
        self.note_times = []
        try:
            mid = mido.MidiFile(path)
            t = 0.0
            for msg in mid:
                t += msg.time
                if msg.type == 'note_on' and msg.velocity > 0:
                    self.notes.append((t, msg.note, msg.channel))
                    self.note_times.append(t)
            
            print(f"[VIZ] Note caricate: {len(self.notes)}")
            self.running = True
            if self.win.winfo_exists():
                self.win.deiconify()
                self.win.lift()
                self.animate()
        except Exception as e: 
            print(f"[VIZ ERROR] {e}")

    def stop(self):
        self.running = False
        try: self.win.destroy()
        except: pass
        
    def toggle_visibility(self):
        try:
            if self.win.state() == 'normal': self.win.withdraw()
            else: self.win.deiconify(); self.win.lift()
        except: pass

    def animate(self):
        if not self.running: return
        if not self.win.winfo_exists():
            self.running = False
            return

        try:
            # Pulisce tutto (metodo sicuro per evitare artefatti)
            self.canvas.delete("all")
            
            w = self.canvas.winfo_width()
            h = self.canvas.winfo_height()
            if w < 10: w = 1100
            if h < 10: h = 220
            
            now = self.player.get_time() / 1000.0
            
            # Linea del tempo fissa
            ph_x = 270 
            self.canvas.create_line(ph_x, 0, ph_x, h, fill="white", dash=(2,4))
            
            # Overlay sinistro (strumenti)
            self.canvas.create_rectangle(0, 0, 260, h, fill="#1a1a1a", outline="")
            
            zoom_mode = (self.selected_channel != -1)
            active = []
            colors = ["#00ffff", "#ffff00", "#ff00ff", "#00ff00", "#ffaa00", "#ff0000"]
            
            # Range visibile ridotto (meno calcoli fuori schermo)
            view_start = now - 0.5 
            view_end = now + 3.5
            
            # Ricerca rapida con bisect
            start_idx = bisect.bisect_left(self.note_times, view_start)
            
            draw_count = 0
            # Disegna massimo 50 oggetti per frame per mantenere fluidità
            MAX_DRAW = 50 
            
            for i in range(start_idx, len(self.notes)):
                if draw_count > MAX_DRAW: break
                
                start, note, chan = self.notes[i]
                if start > view_end: break 
                
                if self.selected_channel != -1 and chan != self.selected_channel: continue
                
                # Calcolo posizione X
                x = ph_x + (start - now) * self.pixels_per_sec
                
                # Se è fuori dallo schermo, salta
                if x > w + 50: break 
                
                # Calcolo Y
                norm = note / 128.0 
                y = h - (norm * h) 
                
                if zoom_mode:
                    col = "#00ff00"
                    if x > 260:
                        # Rettangolo grande
                        self.canvas.create_rectangle(x, y-15, x+60, y+15, fill=col, outline="black", width=1)
                        if x < w-20:
                            self.canvas.create_text(x+5, y, text=self.get_note_text(note), 
                                                  fill="black", font=("Arial", 11, "bold"), anchor="w")
                else:
                    col_idx = chan % len(colors)
                    col = colors[col_idx]
                    rect_h = 3 
                    if x > 260:
                        self.canvas.create_rectangle(x, y, x+40, y+rect_h, fill=col, outline="")

                # Rilevamento note attive sotto la linea
                if x <= ph_x <= x+40: active.append(note)
                
                draw_count += 1
            
            # Aggiornamento pannello note
            if active:
                active.sort()
                self.lbl_note.config(text=self.get_note_text(active[0]))
                self.lbl_chord.config(text=self.identify_chord(active))
            else:
                self.lbl_note.config(text="--")
                self.lbl_chord.config(text="--")

        except Exception as e:
            pass # Ignora errori grafici temporanei
            
        # 40ms = 25 FPS (Cinematico e stabile)
        self.win.after(40, self.animate)
