import tkinter as tk
from tkinter import ttk

class MidiMixerPopup:
    def __init__(self, parent, callback, start_pitch=0):
        self.callback = callback
        self.start_pitch = start_pitch # Pitch iniziale
        
        self.win = tk.Toplevel(parent)
        self.win.title("MIDI STUDIO MIXER")
        
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        w = 360
        h = sh - 60 
        x = sw - w
        y = 0 
        
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        self.win.configure(bg="#1e1e1e")
        self.win.attributes("-topmost", True)
        self.win.resizable(False, True)

        self.bg_col = "#1e1e1e"
        self.fg_col = "white"
        self.accent_col = "#007acc"
        self.mute_col = "#d32f2f" 
        self.active_col = "#388e3c" 
        
        self.current_lang = "ENG"

        self.muted_states = [False] * 16
        self.channel_widgets = [] 

        self._build_header()
        self._build_transport()
        self._build_volume()    
        self._build_globals()   
        self._build_channels()  

    def _build_header(self):
        f = tk.Frame(self.win, bg="#2d2d2d", pady=5)
        f.pack(fill="x")
        
        tk.Label(f, text="🎛 MIDI WORKSTATION", bg="#2d2d2d", fg="#ffcc00", 
                 font=("Arial", 12, "bold")).pack(side="top")
        
        tk.Label(f, text="[Click Nome: SOLO VIDEO]  [Tasto Dx: RESET]", 
                 bg="#2d2d2d", fg="#888", font=("Arial", 7)).pack(side="top")
        
        btn_frame = tk.Frame(f, bg="#2d2d2d")
        btn_frame.pack(side="top", pady=2)
        
        btn_style = {"bg": "#444", "fg": "white", "width": 6, "font": ("Arial", 8)}
        
        tk.Button(btn_frame, text="TESTO", **btn_style,
                  command=lambda: self.callback("toggle_lyrics", None, None)).pack(side="left", padx=2)
        tk.Button(btn_frame, text="SALA", **btn_style,
                  command=lambda: self.callback("toggle_mirror", None, None)).pack(side="left", padx=2)
        tk.Button(btn_frame, text="ROLL", **btn_style,
                  command=lambda: self.callback("toggle_viz", None, None)).pack(side="left", padx=2)

    def _build_transport(self):
        f = tk.Frame(self.win, bg=self.bg_col, pady=5)
        f.pack(fill="x", padx=5)
        btn_style = {"font": ("Arial", 10, "bold"), "width": 8}
        tk.Button(f, text="⏮ REW", bg="#444", fg="white", **btn_style,
                  command=lambda: self.callback("rewind", None, None)).pack(side="left", padx=2)
        tk.Button(f, text="⏯ PLAY", bg=self.active_col, fg="white", **btn_style,
                  command=lambda: self.callback("play_pause", None, None)).pack(side="left", padx=2)
        tk.Button(f, text="⏹ STOP", bg=self.mute_col, fg="white", **btn_style,
                  command=lambda: self.callback("stop", None, None)).pack(side="left", padx=2)

    def _build_volume(self):
        vf = tk.Frame(self.win, bg=self.bg_col, pady=5)
        vf.pack(fill="x", padx=10)
        tk.Label(vf, text="Volume Master:", bg=self.bg_col, fg="white", font=("Arial", 9)).pack(anchor="w")
        self.vol_var = tk.DoubleVar(value=70)
        scale = ttk.Scale(vf, from_=0, to=100, orient="horizontal", variable=self.vol_var,
                          command=lambda v: self.callback("volume", None, float(v)))
        scale.pack(fill="x", pady=2)

    def _build_globals(self):
        gf = tk.LabelFrame(self.win, text="Master Controls", bg=self.bg_col, fg="gray")
        gf.pack(fill="x", padx=5, pady=5)
        
        r1 = tk.Frame(gf, bg=self.bg_col)
        r1.pack(fill="x", pady=2)
        tk.Label(r1, text="Pitch:", bg=self.bg_col, fg="white").pack(side="left")
        
        # USA IL PITCH INIZIALE QUI
        self.lbl_pitch = tk.Label(r1, text=str(self.start_pitch), bg="black", fg="#00ff00", width=3)
        self.lbl_pitch.pack(side="left", padx=5)
        
        tk.Button(r1, text="-", width=2, bg="#333", fg="white", 
                  command=lambda: self._update_pitch(-1)).pack(side="left")
        tk.Button(r1, text="+", width=2, bg="#333", fg="white", 
                  command=lambda: self._update_pitch(1)).pack(side="left", padx=(0, 10))
        self.btn_lang = tk.Button(r1, text="🇺🇸 ENG", width=6, bg="#555", fg="white", font=("Arial", 8, "bold"),
                                  command=self._toggle_lang)
        self.btn_lang.pack(side="right", padx=5)

        tf = tk.Frame(gf, bg=self.bg_col)
        tf.pack(fill="x", pady=5)
        tk.Label(tf, text="Tempo:", bg=self.bg_col, fg="white", width=6).pack(side="left")
        self.lbl_tempo = tk.Label(tf, text="100%", bg="black", fg="cyan", width=5)
        self.lbl_tempo.pack(side="left", padx=2)
        self.tempo_val = tk.DoubleVar(value=1.0)
        tk.Scale(tf, from_=0.5, to=1.5, resolution=0.1, orient="horizontal", 
                 variable=self.tempo_val, showvalue=0, bg=self.bg_col, highlightthickness=0,
                 command=self._on_tempo_change).pack(side="left", fill="x", expand=True)

    def _build_channels(self):
        container = tk.Frame(self.win, bg=self.bg_col)
        container.pack(fill="both", expand=True, padx=2, pady=2)
        canvas = tk.Canvas(container, bg=self.bg_col, highlightthickness=0)
        scrollbar = tk.Scrollbar(container, orient="vertical", command=canvas.yview)
        self.scroll_frame = tk.Frame(canvas, bg=self.bg_col)
        self.scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw", width=320)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y") 
        canvas.pack(side="left", fill="both", expand=True)
        for i in range(16): self._create_channel_strip(i)

    def _create_channel_strip(self, index):
        row = tk.Frame(self.scroll_frame, bg="#2b2b2b", pady=2)
        row.pack(fill="x", pady=1, padx=2)
        led = tk.Canvas(row, width=10, height=10, bg="#2b2b2b", highlightthickness=0)
        led.create_oval(2, 2, 8, 8, fill="#555", tags="led")
        led.pack(side="left", padx=5)
        tk.Label(row, text=f"{index+1:02}", fg="#666", bg="#2b2b2b", width=3).pack(side="left")
        lbl_name = tk.Label(row, text="...", fg="white", bg="#2b2b2b", width=18, anchor="w", cursor="hand2")
        lbl_name.pack(side="left", padx=5)
        lbl_name.bind("<Button-1>", lambda e, ch=index: self._on_name_click(ch)) 
        lbl_name.bind("<Button-3>", lambda e: self._on_name_reset())             
        var_mute = tk.IntVar()
        chk = tk.Checkbutton(row, text="MUTE", variable=var_mute, bg="#2b2b2b", fg="#ff5555", 
                             selectcolor="#440000", activebackground="#2b2b2b",
                             command=lambda ch=index, v=var_mute: self._on_mute(ch, v))
        chk.pack(side="right", padx=5)
        self.channel_widgets.append({"label": lbl_name, "mute_var": var_mute, "led": led, "row": row})

    def set_instrument_name(self, index, name):
        if 0 <= index < 16:
            lbl = self.channel_widgets[index]["label"]
            lbl.config(text=name[:18])
            if "Drum" in name or "Kit" in name: lbl.config(fg="#ffcc00")

    def _on_mute(self, channel, var):
        is_muted = var.get() == 1
        self.muted_states[channel] = is_muted
        self.callback("mute", channel, is_muted)

    def _on_name_click(self, channel):
        for idx, widget in enumerate(self.channel_widgets):
            lbl = widget["label"]; row = widget["row"]
            if idx == channel:
                row.config(bg="#444"); lbl.config(bg="#444", fg="#00ff00") 
            else:
                row.config(bg="#2b2b2b"); lbl.config(bg="#2b2b2b", fg="white") 
                if "Drum" in lbl.cget("text") or "Kit" in lbl.cget("text"): lbl.config(fg="#ffcc00")
        self.callback("focus", channel, None)

    def _on_name_reset(self):
        for widget in self.channel_widgets:
            lbl = widget["label"]; row = widget["row"]
            row.config(bg="#2b2b2b"); lbl.config(bg="#2b2b2b", fg="white")
            if "Drum" in lbl.cget("text") or "Kit" in lbl.cget("text"): lbl.config(fg="#ffcc00")
        self.callback("focus", None, None)

    def _update_pitch(self, direction):
        current = int(self.lbl_pitch.cget("text"))
        new_val = current + direction
        self.lbl_pitch.config(text=str(new_val))
        self.callback("pitch", None, new_val)

    def _on_tempo_change(self, val):
        percent = int(float(val) * 100)
        self.lbl_tempo.config(text=f"{percent}%")
        self.callback("tempo", None, float(val))
        
    def _toggle_lang(self):
        if self.current_lang == "ENG":
            self.current_lang = "ITA"
            self.btn_lang.config(text="🇮🇹 ITA")
        else:
            self.current_lang = "ENG"
            self.btn_lang.config(text="🇺🇸 ENG")
        self.callback("toggle_lang", None, self.current_lang)

    def get_muted_channels(self):
        return [i for i, m in enumerate(self.muted_states) if m]
