import tkinter as tk
from tkinter import ttk

class MidiMixerPopup:
    def __init__(self, root, on_action_callback):
        self.root = root
        self.callback = on_action_callback
        
        # Finestra Toplevel
        self.win = tk.Toplevel(root)
        self.win.title("MIDI STUDIO MIXER")
        self.win.geometry("320x780") # Leggermente più alta per il volume
        self.win.config(bg="#1e1e1e")
        self.win.attributes("-topmost", True)
        self.win.resizable(False, True)

        # Stili
        self.bg_col = "#1e1e1e"
        self.fg_col = "white"
        self.accent_col = "#007acc"
        self.mute_col = "#d32f2f" # Rosso
        self.active_col = "#388e3c" # Verde

        # --- STRUTTURA ---
        self._build_header()
        self._build_transport()
        self._build_volume() # <--- NUOVO!
        self._build_globals() # Pitch e Tempo
        self._build_channels()

    def _build_header(self):
        f = tk.Frame(self.win, bg="#2d2d2d", pady=5)
        f.pack(fill="x")
        
        tk.Label(f, text="🎛️ MIDI WORKSTATION", bg="#2d2d2d", fg="#ffcc00", 
                 font=("Arial", 12, "bold")).pack(side="top")
        
        btn_frame = tk.Frame(f, bg="#2d2d2d")
        btn_frame.pack(side="top", pady=2)
        
        tk.Button(btn_frame, text="📝 TESTO", bg="#444", fg="white", width=8,
                  font=("Arial", 8), command=lambda: self.callback("toggle_lyrics", None, None)
                  ).pack(side="left", padx=5)
        
        tk.Button(btn_frame, text="🎹 ROLL", bg="#444", fg="white", width=8,
                  font=("Arial", 8), command=lambda: self.callback("toggle_viz", None, None)
                  ).pack(side="left", padx=5)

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

    # --- NUOVO: MASTER VOLUME ---
    def _build_volume(self):
        vf = tk.Frame(self.win, bg=self.bg_col, pady=5)
        vf.pack(fill="x", padx=10)
        
        tk.Label(vf, text="Volume Master:", bg=self.bg_col, fg="white", font=("Arial", 9)).pack(anchor="w")
        
        self.vol_var = tk.DoubleVar(value=70) # Default 70%
        scale = ttk.Scale(vf, from_=0, to=100, orient="horizontal", variable=self.vol_var,
                          command=self._on_volume_change)
        scale.pack(fill="x", pady=2)

    def _build_globals(self):
        gf = tk.LabelFrame(self.win, text="Master Controls", bg=self.bg_col, fg="gray")
        gf.pack(fill="x", padx=5, pady=5)

        # Pitch
        pf = tk.Frame(gf, bg=self.bg_col)
        pf.pack(fill="x", pady=2)
        tk.Label(pf, text="Pitch:", bg=self.bg_col, fg="white", width=6).pack(side="left")
        self.lbl_pitch = tk.Label(pf, text="0", bg="black", fg="#00ff00", width=4)
        self.lbl_pitch.pack(side="left", padx=5)
        tk.Button(pf, text="-", width=3, bg="#333", fg="white", 
                  command=lambda: self._update_pitch(-1)).pack(side="left")
        tk.Button(pf, text="+", width=3, bg="#333", fg="white", 
                  command=lambda: self._update_pitch(1)).pack(side="left")

        # Tempo
        tf = tk.Frame(gf, bg=self.bg_col)
        tf.pack(fill="x", pady=5)
        tk.Label(tf, text="Tempo:", bg=self.bg_col, fg="white", width=6).pack(side="left")
        
        self.tempo_val = tk.DoubleVar(value=1.0)
        scale = tk.Scale(tf, from_=0.5, to=1.5, resolution=0.1, orient="horizontal", 
                         variable=self.tempo_val, bg=self.bg_col, fg="white", 
                         highlightthickness=0, showvalue=0, command=self._on_tempo_change)
        scale.pack(side="left", fill="x", expand=True, padx=5)
        self.lbl_tempo = tk.Label(tf, text="100%", bg="black", fg="cyan", width=5)
        self.lbl_tempo.pack(side="left", padx=2)

    def _build_channels(self):
        container = tk.Frame(self.win, bg=self.bg_col)
        container.pack(fill="both", expand=True, padx=2, pady=2)

        canvas = tk.Canvas(container, bg=self.bg_col, highlightthickness=0)
        scrollbar = tk.Scrollbar(container, orient="vertical", command=canvas.yview)
        self.scrollable_frame = tk.Frame(canvas, bg=self.bg_col)

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw", width=280)
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.channel_vars = [] 
        self.leds = [] 
        self.channel_labels = []

        for i in range(16):
            self._create_channel_strip(i)

    def _create_channel_strip(self, index):
        ch_frame = tk.Frame(self.scrollable_frame, bg="#2b2b2b", pady=2)
        ch_frame.pack(fill="x", pady=1, padx=2)

        led = tk.Canvas(ch_frame, width=15, height=15, bg="#2b2b2b", highlightthickness=0)
        led.create_oval(2, 2, 13, 13, fill="#444", outline="", tags="led")
        led.pack(side="left", padx=5)
        self.leds.append(led)

        tk.Label(ch_frame, text=f"{index+1}", fg="#aaa", bg="#2b2b2b", width=2).pack(side="left")

        lbl_instr = tk.Label(ch_frame, text=f"Ch {index+1}", fg="white", bg="#2b2b2b", anchor="w", width=18)
        lbl_instr.pack(side="left", padx=5)
        self.channel_labels.append(lbl_instr)

        is_muted = tk.BooleanVar(value=False)
        self.channel_vars.append(is_muted)
        
        btn_mute = tk.Checkbutton(ch_frame, text="MUTE", variable=is_muted, 
                                  bg="#2b2b2b", fg="#ff5555", selectcolor="#2b2b2b",
                                  activebackground="#2b2b2b", activeforeground="white",
                                  command=lambda i=index: self.callback("mute", i, is_muted.get()))
        btn_mute.pack(side="right", padx=5)

    def _update_pitch(self, direction):
        current = int(self.lbl_pitch.cget("text"))
        new_val = current + direction
        self.lbl_pitch.config(text=str(new_val))
        self.callback("pitch", None, new_val)

    def _on_tempo_change(self, val):
        percent = int(float(val) * 100)
        self.lbl_tempo.config(text=f"{percent}%")
        self.callback("tempo", None, float(val))

    # --- NUOVO: CALLBACK VOLUME ---
    def _on_volume_change(self, val):
        vol = int(float(val))
        self.callback("volume", None, vol)

    def set_instrument_name(self, channel_idx, name):
        if 0 <= channel_idx < len(self.channel_labels):
            lbl = self.channel_labels[channel_idx]
            lbl.config(text=name)
            if "Drum" in name or "Kit" in name:
                lbl.config(fg="#ffcc00")
            else:
                lbl.config(fg="white") 

    def set_initial_pitch(self, value):
        self.lbl_pitch.config(text=str(value))