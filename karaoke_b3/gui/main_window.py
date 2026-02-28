import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
import multiprocessing
import time
import os
import json
import requests
from io import BytesIO
from PIL import Image, ImageTk
import random
import subprocess

# --- IMPORT COMPONENTI INTERNI ---
from karaoke_b3.core.obs_controller import OBSController
from karaoke_b3.gui.ui_layout import UILayout
from karaoke_b3.gui.playlist_view import PlaylistView

from .actions import WindowActions            
from .playlist_manager import PlaylistManager 
from .scanner import LocalScanner              
from .singer_popup import SingerPopup
from .midi_mixer import MidiMixerPopup

from karaoke_b3.core.media_logic import MediaLogic
from .playlist_logic import PlaylistLogic 

from karaoke_b3.core.youtube_handler import search_youtube
from karaoke_b3.core.midi_engine import MidiEngine

# --- CONTROLLER ESTERNI ---
from karaoke_b3.core.mirror_controller import MirrorController
from karaoke_b3.core.browser_controller import BrowserController

# --- MODULI IBRIDI ---
from karaoke_b3.core.audio_server import AudioServer          
from .midi_lyrics import MidiLyricsPopup        

# --- UTILITY GRAFICHE ---
class ToolTip(object):
    def __init__(self, widget, text='widget info'):
        self.waittime = 500     
        self.wraplength = 180   
        self.widget = widget
        self.text = text
        self.widget.bind("<Enter>", self.enter)
        self.widget.bind("<Leave>", self.leave)
        self.widget.bind("<ButtonPress>", self.leave)
        self.id = None
        self.tw = None

    def enter(self, event=None):
        self.schedule()

    def leave(self, event=None):
        self.unschedule()
        self.hidetip()

    def schedule(self):
        self.unschedule()
        self.id = self.widget.after(self.waittime, self.showtip)

    def unschedule(self):
        id = self.id
        self.id = None
        if id:
            self.widget.after_cancel(id)

    def showtip(self, event=None):
        x = y = 0
        try:
            x, y, cx, cy = self.widget.bbox("insert")
        except: pass
        x += self.widget.winfo_rootx() + 25
        y += self.widget.winfo_rooty() + 20
        self.tw = tk.Toplevel(self.widget)
        self.tw.wm_overrideredirect(True)
        self.tw.wm_geometry("+%d+%d" % (x, y))
        label = tk.Label(self.tw, text=self.text, justify='left',
                       background="#ffffe0", relief='solid', borderwidth=1,
                       wraplength = self.wraplength)
        label.pack(ipadx=1)

    def hidetip(self):
        tw = self.tw
        self.tw= None
        if tw:
            tw.destroy()

class MainWindow:
    def __init__(self, root, player, processor, bg_manager):
        self.root = root
        self.player = player
        self.video_player = player
        self.media_logic = MediaLogic(self)
        self.processor = self.media_logic 
        
        self.bg_manager = bg_manager
        self.player.mw = self
        self.bg_manager.mw = self 
        
        # 1. SETUP MULTIPROCESSING AUDIO
        self.pipe_parent, self.pipe_child = multiprocessing.Pipe()
        
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        sf_path = os.path.join(base_dir, "assets", "FluidR3_GM.sf2")
        if not os.path.exists(sf_path): sf_path = "/usr/share/sounds/sf2/FluidR3_GM.sf2"
        
        print("[MAIN] Avvio Audio Server su processo separato...")
        self.audio_process = AudioServer(self.pipe_child, sf_path)
        self.audio_process.start()
        
        # Variabili di Stato
        self.playlist_data = []
        self.play_history = []  
        self.is_dragging = False
        self.sala_active = False 
        self._is_switching = False 
        self._is_closing = False
        self.mirror_active = False 
        self._was_playing = False 
        self.yt_browser_window = None
        
        # Variabili Stato MIDI Ibrido
        self.is_playing_midi = False
        self.midi_start_time = None
        self.midi_paused_time = 0.0
        self.last_pause_timestamp = 0.0
        self.is_paused = False
        
        # Variabile per l'interruttore Anticipo Sala
        self.anticipo_var = tk.BooleanVar(value=False) # DISATTIVATO di default (era True)
        self.turbo_var = tk.BooleanVar(value=False)    # Variabile per il Turbo Pitch

        self.root.title("KARAOKE CLEAN PROFESSIONAL SYSTEM (Hybrid GPU/CPU)")
        self.root.configure(bg="#121212")
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        self.pl_logic = PlaylistLogic(self)
        self.actions = WindowActions(self)
        self.mirror = MirrorController()   
        self.browser = BrowserController() 
        self.obs_ctrl = OBSController()
        self.midi_engine = MidiEngine()  
        
        self.ui = UILayout(self.root)
        self.ui.build()

        # Frame MIDI Overlay
        vf_ref = getattr(self.ui, 'v_frame', getattr(self.ui, 'video_frame', None))
        container = vf_ref.master if vf_ref else self.root
        self.midi_frame = tk.Frame(container, bg="black")
        
        self.playlist_view = PlaylistView(self.ui.col_right, self)
        self.tree = self.playlist_view.tree
        self.lsb_files = self.ui.lsb_files
        self.lbl_status = self.ui.lbl_status
        
        self._bind_events()
        
        # Ascoltatori per la minimizzazione della finestra
        self.root.bind("<Unmap>", self.on_window_state_change)
        self.root.bind("<Map>", self.on_window_state_change)
        
        self.scanner = LocalScanner(self.lsb_files, self.lbl_status)
        self.pl_manager = PlaylistManager(self.tree, self.playlist_data, self.refresh_tree)
        
        self._load_session()
        self._load_persistent_paths() 
        
        self.root.after(4000, self._safe_init_mpv)
        self._update_viz_button()
        self._setup_menu()
        
        self._start_monitoring()

    def _set_mpv_engine(self, mode):
        targets = []
        if hasattr(self.player, 'player') and self.player.player:
            targets.append(self.player.player)
        if hasattr(self.player, 'sala_player') and self.player.sala_player:
            targets.append(self.player.sala_player)
        print(f"[ENGINE CHECK] Player attivi: {len(targets)} (Mode: GPU)")

    def on_mirror_click(self):
        if not self.mirror_active:
            print("[SISTEMA] Apertura finestra ricerca YouTube...")
            self.browser.launch_video("https://www.youtube.com") 
            self.mirror_active = True
            self.lbl_status.config(text="RICERCA: APERTA", fg="#00ff00")
        else:
            print("[SISTEMA] Chiusura finestra ricerca...")
            self.browser.close_video() 
            self.mirror_active = False
            self.lbl_status.config(text="RICERCA: CHIUSA", fg="#888888")

    def play_karaoke_video(self, url):
        if hasattr(self, 'bg_manager') and not getattr(self, '_is_closing', False):
            self.bg_manager.is_playing = False
        print(f"[SISTEMA] Avvio video karaoke: {url}")
        self.stop_karaoke_video(shutdown=False)
        self.browser.launch_video(url)
        self.lbl_status.config(text="VIDEO ATTIVO (BROWSER)", fg="#00ff00")

    def stop_karaoke_video(self, shutdown=False, is_new_play=False, is_midi=False):
        if getattr(self, '_is_switching', False): return
        self._is_switching = True
        
        print("[SISTEMA] Stop Karaoke richiesto...")
        
        self.close_midi_workstation() 
        try: self.pipe_parent.send(("STOP", None))
        except: pass
        
        if hasattr(self, 'browser'): self.browser.close_video()
        
        self.ui.slider_var.set(0)
        self.lbl_status.config(text="PRONTO", fg="white")

        if shutdown: 
            if hasattr(self, 'player'): self.player.stop()
            return
        
        if hasattr(self, 'bg_manager') and not getattr(self, '_is_closing', False):
            self.bg_manager.set_ducking(False, force=True)
            
            if not is_new_play:
                # --- STOP MANUALE (Pulsante Stop) ---
                if getattr(self, '_was_playing', False):
                    self.bg_manager.is_playing = True 
                    
                    # Verifichiamo se avevamo solo messo in pausa MPV per un MIDI
                    if getattr(self, '_mpv_paused_for_midi', False):
                        # MAGIA: Togliamo solo la pausa! Il brano riprende fluido e X11 non crasha.
                        if hasattr(self, 'player') and hasattr(self.player, 'player'):
                            try: self.player.player.pause = False 
                            except: pass
                        self._mpv_paused_for_midi = False
                    else:
                        # Se invece avevamo suonato un MP4 standard, dobbiamo ricaricare la radio.
                        self._shuffle_radio()
                        self._safe_radio_start() 
                else:
                    self._load_startup_logo() 
            else:
                # --- AVVIO NUOVO BRANO ---
                if self.bg_manager.is_playing:
                    self._was_playing = True
                
                if is_midi:
                    # Segniamoci che stiamo mettendo in pausa!
                    self._mpv_paused_for_midi = True
                    if hasattr(self, 'player') and hasattr(self.player, 'player'):
                        try: self.player.player.pause = True
                        except: pass
                    self.bg_manager.is_playing = False
                else:
                    # Per gli MP4 standard fermiamo del tutto
                    self._mpv_paused_for_midi = False
                    self.bg_manager.stop()
                    self.bg_manager.is_playing = False
                
        self.root.after(1500, lambda: setattr(self, '_is_switching', False))

    def _shuffle_radio(self):
        try:
            if hasattr(self, 'bg_manager') and self.bg_manager.playlist:
                candidates = self.bg_manager.playlist
                current = getattr(self.bg_manager, 'current_track', None)
                better_candidates = [s for s in candidates if s != current]
                next_song = random.choice(better_candidates) if better_candidates else random.choice(candidates)
                
                if next_song in self.bg_manager.playlist:
                    self.bg_manager.playlist.remove(next_song)
                    self.bg_manager.playlist.insert(0, next_song)
                if hasattr(self.ui, 'ent_bg_url'):
                    self.ui.ent_bg_url.delete(0, tk.END)
                    self.ui.ent_bg_url.insert(0, os.path.basename(next_song))
        except: pass

    def _safe_radio_start(self):
        try:
            if self._is_closing: return
            self.bg_manager.play_current()    
            if hasattr(self.player, 'player'):
                self.player.player.loop_file = "no"
        except Exception as e:
            print(f"[RADIO START ERROR] {e}")

    def _load_persistent_paths(self):
        try:
            settings_path = os.path.expanduser("~/karaoke_clean/settings.json")
            if os.path.exists(settings_path):
                with open(settings_path, 'r') as f:
                    data = json.load(f)
                    paths = data.get("paths", {})
                    k_root = paths.get("karaoke_root")
                    if k_root and os.path.exists(k_root):
                        self.scanner.scan(k_root)
                    r_root = paths.get("radio_root")
                    if r_root and os.path.exists(r_root):
                        self.bg_manager.load_path(r_root)
                        if hasattr(self.ui, 'ent_bg_url'):
                            self.ui.ent_bg_url.delete(0, tk.END)
                            self.ui.ent_bg_url.insert(0, os.path.basename(r_root))
                        if self.bg_manager.is_playing:
                             self.bg_manager.stop() 
                        self.bg_manager.is_playing = False
        except Exception as e:
            print(f"[MEMORIA ERROR] {e}")

    def play_file(self, file_path=None, singer_name=None, pitch=0):
        self.is_dragging = False 
        
        if not file_path:
            sel = self.tree.selection()
            if not sel: return
            item = self.tree.item(sel[0])
            if len(item['values']) > 1:
                file_path = item['values'][1]
            else: return
        if not os.path.exists(file_path):
            print(f"[ERRORE] File non trovato: {file_path}")
            return
            
        is_midi = file_path.lower().endswith(('.mid', '.kar', '.midi'))
        
        # Comunichiamo allo STOP se stiamo per avviare un MIDI o no!
        self.stop_karaoke_video(is_new_play=True, is_midi=is_midi)
        
        if is_midi:
            self.root.after(400, lambda: self.open_midi_workstation(file_path, pitch))
        else:
            print(f"[PLAY] 🎬 Rilevato Media Standard -> Uso MPV")
            if hasattr(self, 'video_player') and hasattr(self.video_player, 'play_media'):
                self.video_player.play_media(file_path)
            elif hasattr(self.player, 'load_media'):
                self.player.load_media(file_path, pitch=pitch, start_paused=False)
            self.lbl_status.config(text=f"VIDEO ATTIVO: {os.path.basename(file_path)}", fg="#00ff00")
            
        if hasattr(self, 'pl_logic'):
            self.pl_logic.add_recent(file_path)

    def on_closing(self):
        print("\n[SISTEMA] Chiusura di sicurezza in corso...")
        self._is_closing = True 
        try:
            if hasattr(self, 'scanner') and self.scanner.current_folder:
                self._update_setting("paths", "karaoke_root", self.scanner.current_folder)
            self._save_session()
            
            try:
                self.pipe_parent.send(("TERMINATE", None))
                self.audio_process.join(timeout=1.0)
                if self.audio_process.is_alive():
                    self.audio_process.terminate()
            except: pass

            if hasattr(self, 'stop_karaoke_video'):
                self.stop_karaoke_video(shutdown=True)
            
            subprocess.call(["killall", "-9", "mpv"], stderr=subprocess.DEVNULL)
            self.root.destroy()
        except: pass
        print("[SISTEMA] Risorse liberate. Arrivederci!")
        os._exit(0)

    def on_stop_click(self):
        if self._is_switching: return
        self.stop_karaoke_video()
        self.root.after(300, self._finalize_stop)

    def _finalize_stop(self):
        if self._is_switching: return
        if hasattr(self, 'bg_manager') and not getattr(self, '_is_closing', False):
            self.bg_manager.set_ducking(False, force=True)
        self.ui.slider_var.set(0)
        self.lbl_status.config(text="SISTEMA PRONTO", fg="cyan")
        self.refresh_tree()

    def _on_eos(self):
        if self._is_switching or self._is_closing: return
        print("[SISTEMA] SENTINELLA: Fine brano rilevata.")
        if not self.bg_manager.is_playing:
            print("[AUTO-DJ] Attivazione Radio.")
            self.stop_karaoke_video()
        else:
            self.bg_manager.next()

    def update_progress_bars(self):
        main_val = 0
        needs_processing = False
        for d in list(self.playlist_data): 
            phase = d.get("phase")
            if phase in ("DOWNLOAD", "ENCODING"):
                main_val = max(main_val, int(d.get("progress", 0)))
            if phase == "WAITING": 
                needs_processing = True
                
        try:
            # Recupera il colore attuale per evitare di spammarlo e far sfarfallare Linux
            current_color = getattr(self, '_pb_color', '')
            import tkinter.ttk as ttk
            
            # Se c'è un download in coda, la barra mostra quello (Celeste)
            if main_val > 0:
                if current_color != "#4fc3f7":
                    ttk.Style().configure("TProgressbar", background="#4fc3f7")
                    self._pb_color = "#4fc3f7"
                self.ui.prog_main["value"] = main_val
            else:
                # Se NON stiamo scaricando, vediamo se c'è lo streaming "Piano Bar"
                is_streaming = False
                if hasattr(self, 'player') and hasattr(self.player, 'player') and self.player.player:
                    current_path = str(getattr(self.player.player, 'path', ''))
                    if current_path.startswith("http") or current_path.startswith("ytdl://"):
                        is_streaming = True
                
                # Se non c'è download né streaming, azzera la barra e tienila celeste
                if not is_streaming:
                    if current_color != "#4fc3f7":
                        ttk.Style().configure("TProgressbar", background="#4fc3f7")
                        self._pb_color = "#4fc3f7"
                    self.ui.prog_main["value"] = 0
        except: pass
        
        if main_val == 0 and needs_processing: 
            self._trigger_next_in_queue()

    def _trigger_next_in_queue(self):
        for i, item in enumerate(self.playlist_data):
            if item.get("phase") == "WAITING":
                print(f"[CODA] Avvio processamento per: {item['song']}")
                self.media_logic.start_direct_process(item["source"], item["pitch"], index=i)
                break

    def on_process_finished(self, item):
        self._save_session()
        self.refresh_tree()

    def refresh_tree(self):
        children = self.tree.get_children()
        for i, d in enumerate(self.playlist_data):
            ph = d.get("phase", "IDLE")
            st, col = "⏳ ATTESA", "#b0bec5"
            if ph == "PAUSED": st, col = "⏸ PAUSA", "#fdd835"
            elif ph in ("DOWNLOAD", "ENCODING"): st, col = f"▶ RUN {d.get('progress', 0)}%", "#4fc3f7"
            elif ph == "PLAYING": st, col = "▶ IN ONDA", "#81c784"
            elif ph == "DONE": st, col = "✅ PRONTA", "#a5d6a7"
            elif ph == "ERROR": st, col = "❌ ERRORE", "#e57373"
            vals = (d["name"], d["song"], f"{d['pitch']:+}", st)
            if i < len(children):
                iid = children[i]
                self.tree.item(iid, values=vals)
            else:
                iid = self.tree.insert("", tk.END, values=vals)
            self.tree.tag_configure(f"col_{ph}", background=col, foreground="black")
            self.tree.item(iid, tags=(f"col_{ph}",))
        if len(children) > len(self.playlist_data):
            for j in range(len(self.playlist_data), len(children)):
                self.tree.delete(children[j])
        self._save_session()

    def _bind_events(self):
        self.ui.lsb_files.bind("<Double-Button-1>", self.actions.handle_archive_double_click)
        self.ui.btn_change_folder.config(command=self.actions.change_folder)
        self.ui.ent_search.bind("<KeyRelease>", lambda e: self.scanner.update_list(self.ui.ent_search.get()))
        if hasattr(self.ui, 'btn_refresh'):
            self.ui.btn_refresh.config(command=self.force_refresh_archive)
        self.ui.btn_toggle_archive.config(command=self.toggle_archive)
        self.ui.btn_toggle_playlist.config(command=self.toggle_playlist)
        self.ui.btn_radio_play.config(command=self._quick_load_bg) 
        self.ui.btn_radio_toggle.config(command=self.bg_manager.toggle_playback)
        self.ui.btn_browse_bg.config(command=self._browse_single_file)
        self.ui.btn_browse_bg.bind("<ButtonRelease-3>", self._browse_bg_folder)
        # --- NUOVO: TOOLTIP (NUVOLETTA) SUL PULSANTE RADIO ---
        ToolTip(self.ui.btn_browse_bg, text="ℹ️ Click SINISTRO: Seleziona Singolo File\n🖱️ Click DESTRO: Carica Intera Cartella Casuale")
        self.ui.vol_bg.config(command=self.bg_manager.set_volume)
        self.ui.btn_viz_toggle.config(command=self.toggle_visualizer)
        self.ui.btn_radio_img.config(command=self.load_radio_image)
        self.ui.btn_play_pause.config(command=self.toggle_pause)
        self.ui.btn_stop.config(command=self.on_stop_click)
        
        self.ui.btn_sala.config(command=self.toggle_sala)
        self.ui.btn_mirror.config(command=self.toggle_mirror)
        if hasattr(self.ui, 'btn_quick_load'):
            self.ui.btn_quick_load.config(command=self._smart_load_browse)
        if hasattr(self.ui, 'ent_quick_url'):
            self.ui.ent_quick_url.bind("<Return>", lambda e: self._smart_load_browse())
        def _set_main_vol(v):
            try: 
                self.player.player.volume = int(float(v))
                if self.is_playing_midi: self.pipe_parent.send(("VOLUME", v))
            except: pass
        self.ui.vol_main.config(command=_set_main_vol)
        self.ui.slider.bind("<ButtonPress-1>", lambda e: setattr(self, "is_dragging", True))
        self.ui.slider.bind("<ButtonRelease-1>", self._stop_drag)
        pv = self.playlist_view
        pv.tree.bind("<Double-Button-1>", self.actions.handle_playlist_double_click)
        pv.btn_add.config(command=self.actions.handle_load_button)
        pv.btn_play.config(command=self.actions.safe_play)
        pv.btn_save.config(command=self.actions.save_to_archive)
        pv.btn_delete.config(command=self.actions.remove_singer)
        pv.btn_history.config(command=self.actions.open_history)
        if hasattr(pv, "btn_toggle"):
            pv.btn_toggle.config(command=self.actions.toggle_processing)

    def force_refresh_archive(self):
        print("[ARCHIVIO] Refresh manuale richiesto.")
        if hasattr(self, 'scanner') and self.scanner.current_folder:
            self.ui.ent_search.delete(0, tk.END)
            self.scanner.scan(self.scanner.current_folder)

    # -------------------------------------------------------------------------
    # UTILITY INTERFACCIA E SESSIONE
    # -------------------------------------------------------------------------

    def toggle_sala(self):
        try:
            self.player.toggle_sala()
            is_min = self.player.sala_player.get_property("window-minimized")
            
            # Se NON è minimizzato (False o "no"), la Sala è accesa e visibile
            if is_min == "no" or is_min is False:
                self.sala_active = True
                self.ui.btn_sala.config(bg="#28a745", text="SALA ON")
            else:
                # Se è minimizzato, è in background
                self.sala_active = False
                self.ui.btn_sala.config(bg="#444", text="SALA OFF")
        except: pass

    def toggle_archive(self):
        try:
            left_col = self.ui.col_left
            radio_panel = self.ui.radio_box
            if left_col.winfo_viewable():
                left_col.pack_forget()
                if radio_panel: radio_panel.pack_forget()
                self.ui.btn_toggle_archive.config(text="ARCHIVIO", bg="#5e35b1", width=16)
            else:
                left_col.pack(side="left", fill="y", before=self.ui.col_center)
                if radio_panel: radio_panel.pack(side="top", fill="x", before=self.ui.v_frame, padx=5, pady=5)
                self.ui.btn_toggle_archive.config(text="◀|▶", bg="#333", width=4)
        except: pass

    def toggle_playlist(self):
        if self.ui.col_right.winfo_viewable():
            self.ui.col_right.pack_forget()
            self.ui.btn_toggle_playlist.config(text="◀")
        else:
            self.ui.col_right.pack(side="right", fill="y")
            self.ui.btn_toggle_playlist.config(text="▶|◀")

    def _save_session(self):
        f = os.path.expanduser("~/SoulJem_Linux_Dev/tmp/session.json")
        try:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            current_bg = self.player.viz_manager.bg_image
            def skip_errors(obj): return "<Processo non salvabile>" 
            with open(f, "w") as j: 
                json.dump({
                    "timestamp": time.time(), 
                    "playlist": self.playlist_data,
                    "history": self.play_history,
                    "radio_bg_image": current_bg 
                }, j, default=skip_errors)
        except Exception as e: pass

    def _load_session(self):
        f = os.path.expanduser("~/SoulJem_Linux_Dev/tmp/session.json")
        if os.path.exists(f):
            try:
                with open(f, "r") as j:
                    data = json.load(j)
                    saved_bg = data.get("radio_bg_image")
                    if saved_bg and os.path.exists(saved_bg):
                        self.player.viz_manager.bg_image = saved_bg
                    if time.time() - data.get("timestamp", 0) < 21600:
                        self.playlist_data.extend(data.get("playlist", []))
                        self.play_history.extend(data.get("history", [])) 
                        self.refresh_tree()
            except Exception as e: pass

    def _safe_init_mpv(self):
        """Inizializzazione blindata per Linux/X11."""
        self.root.update_idletasks()
        
        target = getattr(self.ui, 'v_frame', None)
        if not target: target = getattr(self.ui, 'video_frame', None)
        
        if target:
            try:
                width = target.winfo_width()
                visible = target.winfo_viewable()
                
                if not visible or width < 10:
                    print(f"[GUI] Frame video non pronto (L={width}). Attendo...")
                    self.root.after(1000, self._safe_init_mpv)
                    return

                wid = target.winfo_id()
                print(f"[GUI] Frame OK ({width}x{target.winfo_height()}). WID: {wid}")
                
                if not self.player:
                    from karaoke_b3.core.player import KaraokePlayer
                    self.player = KaraokePlayer(self)
                    self.bg_manager.player = self.player
                
                self.player.set_window(wid)
                
            except Exception as e:
                print(f"[ERRORE GRAFICO] {e}")
                self.root.after(2000, self._safe_init_mpv)
                return

        # RIMOSSO IL CONFLITTO CON L'EVENTO END-FILE! (Adesso decide solo la Sentinella)
        self.root.after(500, self._load_startup_logo)
        self._setup_menu()

    def _start_monitoring(self):
        """Avvia il monitoraggio della barra di avanzamento."""
        self._update_progress_loop() # Ora punta all'unica funzione corretta!

    def _update_setting(self, category, key, value):
        settings_path = os.path.expanduser("~/karaoke_clean/settings.json")
        current_settings = {}
        if os.path.exists(settings_path):
            try:
                with open(settings_path, 'r') as f:
                    current_settings = json.load(f)
            except: pass
        if category not in current_settings:
            current_settings[category] = {}
        current_settings[category][key] = value
        try:
            with open(settings_path, 'w') as f:
                json.dump(current_settings, f, indent=4)
        except Exception as e: pass

    # =========================================================================
    # SETUP DEL MENU IN ALTO
    # =========================================================================
    def _setup_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="FILE", menu=file_menu)
        file_menu.add_command(label="📂 Cambia Cartella Basi...", command=self.actions.change_folder)
        file_menu.add_separator()
        file_menu.add_command(label="💾 Salva Sessione", command=self._save_session)
        file_menu.add_separator()
        file_menu.add_command(label="❌ Esci", command=self.on_closing)
        
        audio_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="AUDIO", menu=audio_menu)
        hz_menu = tk.Menu(audio_menu, tearoff=0)
        audio_menu.add_cascade(label="🎚 Frequenza", menu=hz_menu)
        hz_menu.add_radiobutton(label="CD (44.1 kHz)", command=lambda: self._update_setting("audio", "rate", "44100"))
        
        video_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="VIDEO", menu=video_menu)
        video_menu.add_command(label="🖥 Attiva/Disattiva Schermo Sala (F1)", command=lambda: print("F1 Placeholder"))
        # --- MODIFICATO: Anticipo a 0.3s e Testo Aggiornato ---
        video_menu.add_separator()
        video_menu.add_checkbutton(
            label="⏱ Anticipo Sala 0.3s", 
            variable=self.anticipo_var, 
            command=self._toggle_anticipo
        )
        
        # --- NUOVO: MENU TURBO PITCH (Sostituisce OBS) ---
        turbo_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="🚀 TURBO", menu=turbo_menu)
        turbo_menu.add_command(label="⚡ Esegui Test Prestazioni PC", command=self._run_turbo_benchmark)
        turbo_menu.add_separator()
        turbo_menu.add_checkbutton(label="Forza Modalità Turbo (Pitch in Real-Time)", variable=self.turbo_var, command=self._toggle_turbo)
        
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="?", menu=help_menu)
        help_menu.add_command(label="ℹ Info & Versione", command=lambda: messagebox.showinfo("Info", "SoulJem Hybrid v4.0"))
        help_menu.add_command(label="📖 Guida all'Applicazione", command=self._show_help_guide)

    def _load_startup_logo(self):
        try:
            logo_path = None
            
            # 1. Prova a usare l'immagine di sfondo impostata dalla radio
            if hasattr(self.player, 'viz_manager') and hasattr(self.player.viz_manager, 'bg_image'):
                logo_path = self.player.viz_manager.bg_image
                
            # 2. Se non c'è, cerca un'immagine di default nella cartella assets
            if not logo_path or not os.path.exists(str(logo_path)):
                current_script_dir = os.path.dirname(os.path.abspath(__file__))
                project_root = os.path.abspath(os.path.join(current_script_dir, "..", ".."))
                
                # Cerca JPG o PNG invece dell'MP4!
                fallback_logos = ["logo.png", "logo.jpg", "logo.jpeg"]
                for fl in fallback_logos:
                    test_path = os.path.join(project_root, "assets", fl)
                    if os.path.exists(test_path):
                        logo_path = test_path
                        break

            # 3. Carica l'immagine in MPV in modalità "Infinita"
            if logo_path and os.path.exists(str(logo_path)):
                if hasattr(self.ui, 'ent_bg_url'):
                    self.ui.ent_bg_url.delete(0, tk.END)
                    self.ui.ent_bg_url.insert(0, f"Ready: {os.path.basename(logo_path)}")
                
                # IL TRUCCO: Diciamo a MPV di mostrare l'immagine per un tempo infinito!
                if hasattr(self.player, 'player') and self.player.player:
                    try: self.player.player.image_display_duration = "inf"
                    except: pass
                    
                self.player.load_media(logo_path, is_radio=False, start_paused=False, loop=True)
            else:
                print("[GUI WARN] Nessuna immagine logo trovata nella cartella assets (logo.png/jpg).")
                
        except Exception as e: 
            print(f"[GUI WARN] Errore avvio logo: {e}")

    def _stop_drag(self, event=None):
        try:
            # Prende il valore corretto della barra (da 0 a 100)
            val = self.ui.slider.get() 
            self.ui.slider_var.set(val)
            
            if self.player and hasattr(self.player, 'player') and self.player.player:
                d = self.player.player.duration or 1
                # Sposta la canzone al punto desiderato senza interromperla
                self.player.player.time_pos = (val / 100.0) * d
        except Exception as e:
            print(f"[SLIDER ERROR] {e}")
        finally:
            # Assicura sempre lo sblocco del mouse!
            self.is_dragging = False

    def _browse_single_file(self):
        p = filedialog.askopenfilename(filetypes=[("Media", "*.mp3 *.mp4 *.mkv *.wav *.flac"), ("All", "*.*")])
        if p:
            self.ui.ent_bg_url.delete(0, tk.END)
            self.ui.ent_bg_url.insert(0, os.path.basename(p))
            self.bg_manager.load_path(p) 

    def _browse_bg_folder(self, event=None):
        self.root.update()
        
        p = filedialog.askdirectory()
        
        if p:
            self.ui.ent_bg_url.delete(0, tk.END)
            self.ui.ent_bg_url.insert(0, os.path.basename(p))
            
            # 1. FORZIAMO LINUX A PULIRE LO SCHERMO DAL POPUP APPENA CHIUSO
            self.root.update_idletasks()
            
            # 2. Creiamo una funzione ritardata per il cambio radio
            def _apply_new_radio():
                self.bg_manager.stop()
                self.bg_manager.load_path(p) 
                self._update_setting("paths", "radio_root", p)
                if self.bg_manager.playlist:
                    self.bg_manager.is_playing = True
                    self.bg_manager.play_current()
            
            # 3. Aspettiamo mezzo secondo di sicurezza prima di toccare MPV
            self.root.after(500, _apply_new_radio)

    def _quick_load_bg(self):
        p = self.ui.ent_bg_url.get().strip()
        if p: 
            # Stessa logica di sicurezza anche per il caricamento rapido
            self.root.update_idletasks()
            
            def _apply_new_radio():
                self.bg_manager.stop()
                self.bg_manager.load_path(p)
                if self.bg_manager.playlist and not os.path.isfile(p):
                    self.bg_manager.is_playing = True
                    self.bg_manager.play_current()
                    
            self.root.after(500, _apply_new_radio) 

    def toggle_mirror(self):
        self.on_mirror_click()

    def toggle_visualizer(self):
        # TASTO "VISUALIZER": Carica un video animato (MP4/MKV)
        path = filedialog.askopenfilename(title="Seleziona Video Visualizer", filetypes=[("Video", "*.mp4 *.webm *.mkv"), ("Tutti i file", "*.*")])
        if path:
            self.ui.btn_viz_toggle.config(text="VISUALIZER", bg="#44ff44")
            self.ui.btn_radio_img.config(bg="#ff9900")
            
            if hasattr(self.ui, 'ent_bg_url'):
                self.ui.ent_bg_url.delete(0, tk.END)
                self.ui.ent_bg_url.insert(0, os.path.basename(path))
            
            # Sblocchiamo la durata per far scorrere il video normalmente
            if hasattr(self.player, 'player') and self.player.player:
                try: self.player.player.image_display_duration = 1
                except: pass
                
            self.player.load_media(path, is_radio=False, start_paused=False, loop=True)

    def _update_viz_button(self):
        # Imposta i nomi corretti sui pulsanti della GUI all'avvio
        if hasattr(self, 'ui'):
            if hasattr(self.ui, 'btn_viz_toggle'):
                self.ui.btn_viz_toggle.config(text="VISUALIZER", bg="#ff9900")
            if hasattr(self.ui, 'btn_radio_img'):
                self.ui.btn_radio_img.config(text="JPG/PNG", bg="#ff9900")

    def load_radio_image(self):
        # TASTO "JPG/PNG": Carica un'immagine statica senza audio
        path = filedialog.askopenfilename(title="Seleziona Immagine Sfondo", filetypes=[("Immagini", "*.jpg *.png *.jpeg *.webp")])
        if path:
            if hasattr(self.player, 'viz_manager'):
                self.player.viz_manager.bg_image = path # Memorizza per la sessione
                
            if hasattr(self.ui, 'ent_bg_url'):
                self.ui.ent_bg_url.delete(0, tk.END)
                self.ui.ent_bg_url.insert(0, os.path.basename(path))
                
            # Blocchiamo il tempo all'infinito per tenerla fissa su schermo
            if hasattr(self.player, 'player') and self.player.player:
                try: self.player.player.image_display_duration = "inf"
                except: pass
                
            self.player.load_media(path, is_radio=False, start_paused=False, loop=True)
            self.ui.btn_radio_img.config(bg="#44ff44")
            self.ui.btn_viz_toggle.config(bg="#ff9900")

    def _smart_load_browse(self):
        if not hasattr(self.ui, 'ent_quick_url'): return
        entry = self.ui.ent_quick_url
        current_text = entry.get().strip()
        if not current_text:
            path = filedialog.askopenfilename(title="Seleziona Base")
            if path:
                entry.delete(0, tk.END)
                entry.insert(0, path)
        elif os.path.exists(current_text) or current_text.startswith("http"):
             self._open_pitch_popup(current_text)
        else:
            self._open_youtube_browser(current_text)

    def _open_youtube_browser(self, query):
        """Apre la finestra di ricerca Operatore e la clona in Sala."""
        
        # --- FINESTRA DI CARICAMENTO ---
        loading_popup = tk.Toplevel(self.root)
        loading_popup.title("Attendere...")
        loading_popup.geometry("300x100")
        loading_popup.config(bg="#222")
        try:
            x = self.root.winfo_x() + (self.root.winfo_width() // 2) - 150
            y = self.root.winfo_y() + (self.root.winfo_height() // 2) - 50
            loading_popup.geometry(f"+{x}+{y}")
        except: pass
        tk.Label(loading_popup, text=f"🔍 Cerco su YouTube:\n{query}", fg="white", bg="#222", font=("Arial", 12)).pack(expand=True)
        self.root.update()

        # Eseguiamo la ricerca
        results = search_youtube(query, max_results=6)
        loading_popup.destroy()

        if not results:
            print("[BROWSER] Nessun risultato trovato.")
            return

        # --- 1. GESTIONE FINESTRA OPERATORE ---
        if getattr(self, 'yt_browser_window', None) is not None and self.yt_browser_window.winfo_exists():
            browser = self.yt_browser_window
            for widget in browser.winfo_children(): widget.destroy()
        else:
            browser = tk.Toplevel(self.root)
            self.yt_browser_window = browser
            browser.title("KARAOKE_SEARCH_SOURCE") 
            browser.geometry("860x600")
            browser.config(bg="#1a1a1a")

        # --- 2. GESTIONE FINESTRA SALA (MIRROR) ---
        if getattr(self, 'yt_mirror_window', None) is not None and self.yt_mirror_window.winfo_exists():
            mirror = self.yt_mirror_window
            for widget in mirror.winfo_children(): widget.destroy()
        else:
            mirror = tk.Toplevel(self.root)
            self.yt_mirror_window = mirror
            mirror.title("SALA_RICERCA")
            mirror.config(bg="black")
            
            # --- LOGICA INTELLIGENTE AUTO-MONITOR ---
            total_width = self.root.winfo_screenwidth()
            
            if total_width > 2000:
                print("[SISTEMA] Secondo monitor rilevato! Sposto la Sala Ricerca sull'HDMI.")
                pc_width = 1920 if total_width > 3000 else 1366 
                mirror.geometry(f"1280x720+{pc_width}+0")
                mirror.attributes("-fullscreen", True)
            else:
                print("[SISTEMA] Un solo monitor rilevato. Avvio finestra in Modalità Sicura.")
                mirror.geometry("1280x720")

        # --- 3. FORZA L'OPERATORE IN PRIMO PIANO ASSOLUTO ---
        browser.attributes("-topmost", True)
        browser.lift()

        # --- 4. SINCRONIZZAZIONE EVENTI MANUALI (FORZATA PER LINUX MINT) ---
        def sync_minimize(e):
            if str(e.widget) == str(browser):
                if getattr(self, 'yt_mirror_window', None) and self.yt_mirror_window.winfo_exists():
                    self.yt_mirror_window.withdraw()

        def sync_restore(e):
            if str(e.widget) == str(browser):
                if getattr(self, 'yt_mirror_window', None) and self.yt_mirror_window.winfo_exists():
                    self.yt_mirror_window.deiconify()

        def sync_close():
            if getattr(self, 'yt_mirror_window', None) and self.yt_mirror_window.winfo_exists():
                self.yt_mirror_window.destroy()
            if browser.winfo_exists(): 
                browser.destroy()
            self.yt_browser_window = None
            self.yt_mirror_window = None

        browser.bind("<Unmap>", sync_minimize)
        browser.bind("<Map>", sync_restore)
        browser.protocol("WM_DELETE_WINDOW", sync_close)

        # ========================================================
        # COSTRUZIONE GRAFICA OPERATORE (Lista Scorrevole)
        # ========================================================
        tk.Label(browser, text=f"Risultati per: '{query}'", fg="#ffcc00", bg="#1a1a1a", font=("Arial", 14, "bold")).pack(pady=10)
        
        canvas_op = tk.Canvas(browser, bg="#1a1a1a", highlightthickness=0)
        scroll_op = tk.Scrollbar(browser, orient="vertical", command=canvas_op.yview)
        frame_op = tk.Frame(canvas_op, bg="#1a1a1a")

        frame_op.bind("<Configure>", lambda e: canvas_op.configure(scrollregion=canvas_op.bbox("all")))
        canvas_op.create_window((0, 0), window=frame_op, anchor="nw", width=820)
        canvas_op.configure(yscrollcommand=scroll_op.set)
        
        canvas_op.pack(side="left", fill="both", expand=True, padx=10)
        scroll_op.pack(side="right", fill="y")

        # ========================================================
        # COSTRUZIONE GRAFICA SALA (GRIGLIA A 2 COLONNE)
        # ========================================================
        tk.Label(mirror, text=f"🔍 Ricerca in corso: '{query}'", fg="#ffcc00", bg="black", font=("Arial", 35, "bold")).pack(pady=15)
        
        container_sala = tk.Frame(mirror, bg="black")
        container_sala.pack(fill="both", expand=True, padx=40, pady=10)
        # Diciamo alla griglia di dividere lo spazio equamente al 50%
        container_sala.grid_columnconfigure(0, weight=1)
        container_sala.grid_columnconfigure(1, weight=1)

        # --- AZIONE AL CLICK: SELEZIONA VIDEO ---
        def select_video(video_data):
            sync_close() # Chiude entrambe le finestre automaticamente
            print(f"[GUI] Selezionato da browser interno: {video_data['title']}")
            
            def on_popup_confirmed(name, song, source, pitch, mode):
                # --- CARICHIAMO LA PLAYLIST LOGIC SE NON C'È ---
                if not hasattr(self, 'pl_logic'):
                    from karaoke_b3.core.playlist_logic import PlaylistLogic
                    self.pl_logic = PlaylistLogic(self)
                    
                if mode == "karaoke":
                    # Tasto VERDE: Aggiungi alla playlist
                    self.pl_logic.add_to_playlist(name, song, source, pitch)
                else:
                    # Tasto BLU/ARANCIONE: Piano Bar
                    # --- 1. PROTEZIONE DEVIAZIONE INTELLIGENTE ---
                    # Qualsiasi video di YouTube richiede tempo, quindi lo spostiamo SEMPRE nella playlist
                    from tkinter import messagebox
                    messagebox.showinfo("Elaborazione YouTube", 
                                      "I brani da YouTube richiedono tempo per il download e l'elaborazione.\n"
                                      "Il brano è stato spostato in modo sicuro nella Playlist Cantanti!")
                    self.pl_logic.add_to_playlist(name, song, source, pitch)
                    return
                    # ----------------------------------------------

            try:
                SingerPopup(self.root, on_popup_confirmed, "", video_data['title'], video_data['url'], 0)
                if hasattr(self.ui, 'ent_quick_url'):
                    self.ui.ent_quick_url.delete(0, tk.END)
            except Exception as e:
                print(f"[ERRORE POPUP] {e}")

        # --- POPOLAMENTO LISTA (OPERATORE) E GRIGLIA (SALA) ---
        for i, vid in enumerate(results):
            # 1. RIGA OPERATORE (Lista verticale classica)
            row_op = tk.Frame(frame_op, bg="#333", pady=5, padx=5)
            row_op.pack(fill="x", pady=5, padx=5)

            # 2. BOX SALA (Logica a griglia: riga e colonna basate sull'indice)
            riga_griglia = i // 2
            colonna_griglia = i % 2
            
            # Un box elegante con un bordino grigio scuro
            box_sala = tk.Frame(container_sala, bg="#111", highlightbackground="#222", highlightthickness=2)
            box_sala.grid(row=riga_griglia, column=colonna_griglia, padx=15, pady=15, sticky="nsew")

            photo_op = None
            photo_sala = None
            try:
                if vid['thumb']:
                    response = requests.get(vid['thumb'], timeout=2)
                    img = Image.open(BytesIO(response.content))
                    
                    img_op = img.copy()
                    img_op.thumbnail((160, 90))
                    photo_op = ImageTk.PhotoImage(img_op)
                    
                    # Immagine per Sala leggermente adattata alla griglia
                    img_sala = img.copy()
                    img_sala.thumbnail((220, 124)) 
                    photo_sala = ImageTk.PhotoImage(img_sala)
            except: pass

            # --- Riempi Riga Operatore ---
            btn_img = tk.Button(row_op, image=photo_op, bg="black", command=lambda v=vid: select_video(v))
            btn_img.image = photo_op 
            btn_img.pack(side="left", padx=10)

            info_op = tk.Frame(row_op, bg="#333")
            info_op.pack(side="left", fill="both", expand=True)
            tk.Label(info_op, text=vid['title'], fg="white", bg="#333", font=("Arial", 12, "bold"), wraplength=450, justify="left").pack(anchor="w", pady=(5,0))
            tk.Label(info_op, text=f"Durata: {vid.get('duration', '?')}", fg="#aaa", bg="#333", font=("Arial", 10)).pack(anchor="w")
            tk.Button(row_op, text="SELEZIONA ➤", bg="#007acc", fg="white", font=("Arial", 10, "bold"), command=lambda v=vid: select_video(v)).pack(side="right", padx=10)

            # --- Riempi Box Sala (Griglia) ---
            lbl_img_sala = tk.Label(box_sala, image=photo_sala, bg="black")
            lbl_img_sala.image = photo_sala
            lbl_img_sala.pack(side="left", padx=20, pady=15)

            info_sala = tk.Frame(box_sala, bg="#111")
            info_sala.pack(side="left", fill="both", expand=True, pady=15)
            # Font leggibile ma non troppo ingombrante
            tk.Label(info_sala, text=vid['title'], fg="white", bg="#111", font=("Arial", 18, "bold"), wraplength=350, justify="left").pack(anchor="w", pady=(5,0))
            tk.Label(info_sala, text=f"Durata: {vid.get('duration', '?')}", fg="#888", bg="#111", font=("Arial", 14)).pack(anchor="w", pady=(10,0))

        mirror.update_idletasks()

    def _open_pitch_popup(self, source):
        popup = tk.Toplevel(self.root)
        popup.title("Tonalità & Avvio")
        popup.geometry("400x250")
        popup.config(bg="#333") 
        try:
            x = self.root.winfo_x() + (self.root.winfo_width() // 2) - 200
            y = self.root.winfo_y() + (self.root.winfo_height() // 2) - 125
            popup.geometry(f"+{x}+{y}")
        except: pass
        lbl_info = tk.Label(popup, text=f"File/Link:\n{source[-40:]}...", bg="#333", fg="cyan", font=("Arial", 10))
        lbl_info.pack(pady=10)
        tk.Label(popup, text="Scegli Tonalità (Pitch)", bg="#333", fg="white", font=("Arial", 11, "bold")).pack(pady=5)
        pitch_val = tk.IntVar(value=0)
        tk.Scale(popup, from_=-12, to=12, orient=tk.HORIZONTAL, variable=pitch_val, bg="#333", fg="white", length=300, tickinterval=4).pack()
        def play(paused=False):
            p = pitch_val.get()
            popup.destroy()
            print(f"[GUI] Avvio Richiesto: {source} | Pitch: {p}")
            if source.lower().endswith(('.mid', '.midi', '.kar')):
                self.play_file(source, pitch=p)
            else:
                self.player.load_media(source, pitch=p, start_paused=paused, is_radio=False)
            if hasattr(self.ui, 'ent_quick_url'):
                self.ui.ent_quick_url.delete(0, tk.END)
        btn_frame = tk.Frame(popup, bg="#333")
        btn_frame.pack(fill='x', pady=20, padx=20)
        tk.Button(btn_frame, text="✅ CARICA E ATTENDI", bg="#28a745", fg="white", font=("Arial", 10, "bold"), command=lambda: play(True)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        tk.Button(btn_frame, text="▶ PIANO BAR (LIVE)", bg="#ff9800", fg="black", font=("Arial", 10, "bold"), command=lambda: play(False)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

    # -------------------------------------------------------------------------
    # SEZIONE MIDI WORKSTATION (NUOVA VERSIONE - BLOCCO UNICO)
    # -------------------------------------------------------------------------

    def open_midi_workstation(self, path=None, start_pitch=0):
        print(f"\n[MIDI] --- AVVIO WORKSTATION (PITCH: {start_pitch}) ---")
        if not path: return
        
        self.midi_current_pos = 0.0 
        self.last_loop_time = 0.0
        self.tempo_factor = 1.0     
        self.is_paused = True 
        self.is_playing_midi = True
        self._closing_lock = False 
        
        if hasattr(self, 'pipe_parent'):
            self.pipe_parent.send(("LOAD", path))
            self.pipe_parent.send(("PITCH", start_pitch))

        try:
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            viz_w, viz_h = 900, 260
            viz_x = (sw - viz_w) // 2 
            viz_y = sh - viz_h - 60   
            
            def _avvia_pygame_pulito():
                try:
                    import os
                    os.environ['SDL_VIDEO_WINDOW_POS'] = f"{viz_x},{viz_y}"
                    for var in ["SDL_WINDOWID", "SDL_VIDEODRIVER"]:
                        if var in os.environ: del os.environ[var]
                        
                    from karaoke_b3.gui.pygame_visualizer import PyGameVisualizer
                    # Avvio indipendente e accelerato
                    self.viz_window = PyGameVisualizer(0, viz_w, viz_h) 
                    self.viz_window.load_midi_data(path)
                    
                    self._launch_tools(path, start_pitch)
                    self.lbl_status.config(text=f"PRONTO: {os.path.basename(path)}", fg="yellow")
                except Exception as e:
                    print(f"[MIDI ERROR] Visualizer: {e}")

            self.root.after(50, _avvia_pygame_pulito)
            
        except Exception as e:
            print(f"[MIDI ERROR] Creazione base: {e}")

    def _launch_tools(self, path, start_pitch=0):
        def mixer_callback(action, channel=None, value=None):
            if action == "play_pause": self.toggle_pause()
            
            elif action == "stop": 
                print("[GUI] STOP dal Mixer -> Chiusura Totale")
                self.on_stop_click() # <--- FIX: Simula il pulsante STOP principale
            
            elif action == "rewind":
                print("[GUI] REWIND")
                self.midi_current_pos = 0.0
                self.last_loop_time = time.time()
                state = "PLAY" if not self.is_paused else "PAUSE"
                self.pipe_parent.send(("REWIND", state))
                if hasattr(self, 'lyrics_popup'):
                    self.lyrics_popup.reset_to_start()

            elif action == "volume": self.set_volume_slider(value)
            
            elif action == "mute": 
                self.pipe_parent.send(("MUTE", (channel, value)))
                if hasattr(self, 'viz_window') and hasattr(self, 'mixer_win'):
                    muted = self.mixer_win.get_muted_channels()
                    self.viz_window.set_muted_channels(muted)
            
            elif action == "focus":
                if hasattr(self, 'viz_window'): self.viz_window.set_solo_channel(channel)
            
            elif action == "toggle_lyrics":
                if hasattr(self, 'lyrics_popup'):
                    if self.lyrics_popup.win.winfo_viewable(): self.lyrics_popup.win.withdraw()
                    else: self.lyrics_popup.win.deiconify()
            elif action == "toggle_mirror":
                if hasattr(self, 'lyrics_popup'): self.lyrics_popup.toggle_mirror()
            elif action == "toggle_viz":
                try:
                    import pygame
                    win = pygame.Window.from_display_module()
                    is_minimized = getattr(self, '_viz_is_minimized', False)
                    
                    if is_minimized:
                        win.show()     # <--- Mossa extra: diciamo a Linux di renderla visibile
                        win.restore()  # <--- Poi la ripristiniamo
                        self._viz_is_minimized = False
                    else:
                        win.minimize()
                        self._viz_is_minimized = True
                except Exception as e:
                    print(f"[GUI] Errore tasto Roll: {e}")
            elif action == "toggle_lang":
                if hasattr(self, 'viz_window'): self.viz_window.set_notation(value)
            
            elif action == "pitch":
                self.pipe_parent.send(("PITCH", value))
            elif action == "tempo":
                self.tempo_factor = float(value)
                self.pipe_parent.send(("TEMPO", value))

        try:
            from karaoke_b3.gui.midi_lyrics import MidiLyricsPopup
            self.lyrics_popup = MidiLyricsPopup(self.root, self)
            self.lyrics_popup.load_lyrics(path)
            self.lyrics_popup.start()
            
            target_win = getattr(self.lyrics_popup, 'win', getattr(self.lyrics_popup, 'root', self.lyrics_popup))
            if hasattr(target_win, 'protocol'):
                # <--- FIX: La "X" del testo chiude TUTTO
                target_win.protocol("WM_DELETE_WINDOW", self.on_stop_click)

            if hasattr(self, 'mixer_win'):
                try: self.mixer_win.win.destroy()
                except: pass
            from .midi_mixer import MidiMixerPopup
            self.mixer_win = MidiMixerPopup(self.root, mixer_callback, start_pitch=start_pitch)
            
            # <--- FIX: La "X" del mixer chiude TUTTO
            if hasattr(self.mixer_win, 'win'):
                self.mixer_win.win.protocol("WM_DELETE_WINDOW", self.on_stop_click)
                
            try:
                instr = self.midi_engine.scan_midi(path)
                for i, name in enumerate(instr):
                    self.mixer_win.set_instrument_name(i, name)
            except: pass
            
        except Exception as e:
            print(f"[MIDI ERROR] Tools: {e}")

    def toggle_pause(self):
        if self.is_playing_midi:
            if self.is_paused:
                # PLAY / RESUME
                if self.last_loop_time == 0.0: # Primo avvio assoluto
                    self.midi_current_pos = 0.0
                
                self.last_loop_time = time.time() # Reset clock delta
                self.is_paused = False
                self.pipe_parent.send(("PLAY", None))
                self.lbl_status.config(text="MIDI IN RIPRODUZIONE", fg="#00ff00")
            else:
                # PAUSE
                self.is_paused = True
                self.pipe_parent.send(("PAUSE", None))
                self.lbl_status.config(text="MIDI IN PAUSA", fg="yellow")
        else:
            if self.player: self.player.toggle_pause()

    def get_current_midi_time(self):
        return self.midi_current_pos

    def close_midi_workstation(self):
        # PROTEZIONE TOTALE CHIUSURA
        if getattr(self, '_closing_lock', False): return 
        self._closing_lock = True
        
        print("[MIDI] Chiusura workstation...")
        self.is_playing_midi = False
        
        # 1. Stacca eventi per evitare loop
        if hasattr(self, 'mixer_win') and self.mixer_win:
            try: self.mixer_win.win.protocol("WM_DELETE_WINDOW", lambda: None)
            except: pass
            
        if hasattr(self, 'lyrics_popup') and self.lyrics_popup:
            try: self.lyrics_popup.win.protocol("WM_DELETE_WINDOW", lambda: None)
            except: pass

        # 2. Chiudi finestre
        if hasattr(self, 'lyrics_popup') and self.lyrics_popup: 
            try: self.lyrics_popup.stop() 
            except: pass
            self.lyrics_popup = None
            
        if hasattr(self, 'mixer_win') and self.mixer_win:
            try: self.mixer_win.win.destroy()
            except: pass
            self.mixer_win = None

        # 3. Stop Audio
        if hasattr(self, 'pipe_parent'):
            try: self.pipe_parent.send(("STOP", None))
            except: pass
            
        # 4. Stop Visualizer
        try:
            if hasattr(self, 'viz_window') and self.viz_window:
                self.viz_window.quit() 
                self.viz_window = None
            if hasattr(self, 'viz_root') and self.viz_root:
                self.viz_root.destroy()
                self.viz_root = None
        except Exception as e: pass
        
        self.midi_current_pos = 0.0
        self.root.after(1500, lambda: setattr(self, '_closing_lock', False))
        
        self.root.update_idletasks()
        
        # IL CODICE CHE FACEVA RIPARTIRE LA RADIO QUI E' STATO RIMOSSO 
        # PERCHE' CI PENSA GIA' LA FUNZIONE stop_karaoke_video() !
        
        self.ui.slider_var.set(0)

    def _update_progress_loop(self):
        try:
            # --- LOGICA MIDI ---
            if getattr(self, 'is_playing_midi', False):
                if not getattr(self, 'is_paused', False):
                    now = time.time()
                    dt = now - getattr(self, 'last_loop_time', time.time())
                    self.midi_current_pos += dt * getattr(self, 'tempo_factor', 1.0)
                    self.last_loop_time = now
                
                elapsed_ms = int(getattr(self, 'midi_current_pos', 0) * 1000)

                if hasattr(self, 'viz_window') and self.viz_window:
                    try: self.viz_window.update(elapsed_ms)
                    except: pass
                
                if elapsed_ms > 0 and hasattr(self, 'viz_window') and hasattr(self.viz_window, 'notes') and self.viz_window.notes:
                    total_ms = (self.viz_window.notes[-1][0] * 1000) + 2000
                    if total_ms > 0:
                        pct = (elapsed_ms / total_ms) * 100
                        if not getattr(self, 'is_dragging', False): 
                            self.ui.slider_var.set(pct)
                        if pct > 100.5: 
                            if hasattr(self, 'close_midi_workstation'):
                                self.close_midi_workstation()

                if hasattr(self.ui, 'lbl_time'):
                    self.ui.lbl_time.config(text=f"{self.format_time(elapsed_ms/1000)} / MIDI")
                
                self.root.after(16, self._update_progress_loop)
                return

            # --- LOGICA MPV STANDARD E RADIO ---
            if not getattr(self, 'is_dragging', False) and hasattr(self, 'player') and self.player and hasattr(self.player, 'player') and self.player.player:
                mpv = self.player.player
                
                t = mpv.time_pos or 0
                d = mpv.duration or 1
                
                if getattr(mpv, 'idle_active', False) or getattr(self.player, '_is_loading', False):
                    t = 0
                
                is_looping = mpv.loop_file != "no" and mpv.loop_file is not False
                
                if d > 0:
                    pct = (t / d) * 100
                    if hasattr(self.ui, 'slider_var'):
                        self.ui.slider_var.set(pct)
                    if hasattr(self.ui, 'lbl_time'):
                         self.ui.lbl_time.config(text=f"{self.format_time(t)} / {self.format_time(d)}")

                if hasattr(self, 'bg_manager') and self.bg_manager.is_playing:
                    if hasattr(self.ui, 'prog_radio'):
                        self.ui.prog_radio["value"] = (t / d) * 100 if d > 0 else 0

                current_path = str(getattr(mpv, 'path', ''))
                is_streaming = current_path.startswith("http") or current_path.startswith("ytdl://")
                
                if is_streaming and hasattr(self.ui, 'prog_main'):
                    import tkinter.ttk as ttk
                    try:
                        buffer_pct = getattr(mpv, 'cache_buffering_state', 0)
                        if buffer_pct is not None:
                            self.ui.prog_main["value"] = buffer_pct
                            current_color = getattr(self, '_pb_color', '')
                            
                            if buffer_pct < 2 and getattr(mpv, 'idle_active', False):
                                if current_color != "red":
                                    ttk.Style().configure("TProgressbar", background="red")
                                    self._pb_color = "red"
                            else:
                                if current_color != "#4fc3f7":
                                    ttk.Style().configure("TProgressbar", background="#4fc3f7")
                                    self._pb_color = "#4fc3f7"
                    except: pass
                elif not is_streaming and hasattr(self.ui, 'prog_main'):
                    if not any(d.get("phase") in ("DOWNLOAD", "ENCODING") for d in self.playlist_data):
                        self.ui.prog_main["value"] = 0

                if not hasattr(self, '_last_sentinella'): self._last_sentinella = 0
                
                if d > 5 and not is_looping:
                    time_left = d - t
                    if time_left < 0.5 or (t/d)*100 > 99.5:
                        if time.time() - self._last_sentinella > 3.0:
                            self._last_sentinella = time.time()
                            
                            if hasattr(self.ui, 'slider_var'): self.ui.slider_var.set(0)
                            if hasattr(self.ui, 'prog_radio'): self.ui.prog_radio["value"] = 0
                            
                            if hasattr(self, 'bg_manager') and self.bg_manager.is_playing:
                                print("[SENTINELLA] Fine traccia Radio. Avvio Auto-DJ...")
                                self.bg_manager.next()
                            else:
                                print("[SENTINELLA] Fine Base Karaoke. Ritorno alla Radio.")
                                self.stop_karaoke_video()
                        
        except Exception as e:
            pass
        
        if hasattr(self, 'update_progress_bars'):
            self.update_progress_bars()
            
        self.root.after(200, self._update_progress_loop)

    def set_volume_slider(self, val):
        self.player.player.volume = int(float(val))
        if self.is_playing_midi:
            if self.pipe_parent:
                self.pipe_parent.send(("VOLUME", val))

    def slider_drag_start(self, event):
        self.is_dragging = True

    def slider_drag_end(self, event):
        try:
            # Prende il valore corretto senza andare in crash
            val = self.ui.slider.get() 
            self.ui.slider_var.set(val)
            
            if self.player and hasattr(self.player, 'player') and self.player.player:
                d = self.player.player.duration or 1
                # Usa time_pos per il salto preciso
                self.player.player.time_pos = (val / 100) * d
        except Exception as e:
            print(f"[SLIDER ERROR] {e}")
        finally:
            # QUESTO SBLOCCA IL SISTEMA ANCHE IN CASO DI ERRORE
            self.is_dragging = False

    def toggle_mute(self):
        if self.player.player:
            self.player.player.mute = not self.player.player.mute

    def format_time(self, seconds):
        if not seconds: return "00:00"
        m, s = divmod(int(seconds), 60)
        return f"{m:02d}:{s:02d}"

    def on_window_state_change(self, event):
        """Nasconde o mostra i popup e la sala in base allo stato della finestra principale"""
        # Filtro: eseguiamo l'azione SOLO se a minimizzarsi è la finestra principale (root)
        if event.widget != self.root:
            return
            
        try:
            if self.root.wm_state() == 'iconic':  # Se l'app principale viene ridotta a icona
                # 1. Nascondi popup ricerca YouTube (se esiste ed è aperto)
                if hasattr(self, 'yt_browser_window') and self.yt_browser_window and self.yt_browser_window.winfo_exists():
                    self.yt_browser_window.withdraw()
                # 2. Nascondi finestra Sala MPV
                if self.player and hasattr(self.player, 'sala_player'):
                    self.player.sala_player.window_minimized = "yes"
                    
            else:  # Se l'app principale viene riaperta a schermo intero o normale
                # 1. Mostra ricerca YouTube
                if hasattr(self, 'yt_browser_window') and self.yt_browser_window and self.yt_browser_window.winfo_exists():
                    self.yt_browser_window.deiconify()
                # 2. Mostra finestra Sala MPV
                if self.player and hasattr(self.player, 'sala_player'):
                    self.player.sala_player.window_minimized = "no"
        except Exception as e:
            pass

    def _toggle_anticipo(self):
        """Invia l'impostazione dal Menu al Player"""
        if self.player and hasattr(self.player, 'set_anticipo_sala'):
            self.player.set_anticipo_sala(self.anticipo_var.get())

    # =========================================================================
    # FUNZIONI AGGIUNTIVE: TURBO E GUIDA
    # =========================================================================
    def _run_turbo_benchmark(self):
        """Esegue un test di calcolo per valutare se la CPU regge il Pitch Real-Time di MPV."""
        popup = tk.Toplevel(self.root)
        popup.title("Test Prestazioni")
        popup.geometry("300x120")
        popup.config(bg="#222")
        popup.transient(self.root)
        popup.grab_set() # Blocca l'interfaccia principale durante il test
        
        try:
            x = self.root.winfo_x() + (self.root.winfo_width() // 2) - 150
            y = self.root.winfo_y() + (self.root.winfo_height() // 2) - 60
            popup.geometry(f"+{x}+{y}")
        except: pass

        lbl = tk.Label(popup, text="⚙️ Valutazione CPU in corso...\nAttendere prego.", fg="white", bg="#222", font=("Arial", 11))
        lbl.pack(expand=True, pady=20)
        self.root.update()

        # Benchmark matematico fittizio ma intensivo
        start_time = time.time()
        _ = [x**2.5 for x in range(2500000)]
        elapsed = time.time() - start_time
        
        popup.destroy()

        # Soglia di successo (se ci mette meno di 0.3 secondi, il PC è molto veloce)
        if elapsed < 0.3:
            self.turbo_var.set(True)
            messagebox.showinfo("Turbo Attivato!", f"Test Superato! (Tempo: {elapsed:.2f}s)\nIl tuo PC è abbastanza veloce per elaborare il Pitch in Tempo Reale.")
        else:
            self.turbo_var.set(False)
            messagebox.showwarning("Test Fallito", f"CPU sotto sforzo (Tempo: {elapsed:.2f}s).\nPer evitare distorsioni audio, la Modalità Turbo è stata disattivata.\nIl sistema userà FFmpeg in modo sicuro.")
            
        self._toggle_turbo()

    def _toggle_turbo(self):
        """Salva l'impostazione Turbo nel file settings.json."""
        is_turbo = self.turbo_var.get()
        self._update_setting("audio", "turbo_pitch", is_turbo)
        print(f"[SISTEMA] Modalità Turbo Pitch impostata su: {is_turbo}")

    def _show_help_guide(self):
        """Mostra un popup con la guida completa dell'applicazione."""
        guida = tk.Toplevel(self.root)
        guida.title("Guida all'Uso - SoulJem Hybrid")
        guida.geometry("650x500")
        guida.config(bg="#1a1a1a")
        
        lbl_titolo = tk.Label(guida, text="📖 MANUALE OPERATORE", bg="#1a1a1a", fg="#ffcc00", font=("Arial", 14, "bold"))
        lbl_titolo.pack(pady=10)
        
        txt = scrolledtext.ScrolledText(guida, bg="#2b2b2b", fg="white", font=("Arial", 11), wrap=tk.WORD)
        txt.pack(fill="both", expand=True, padx=15, pady=10)
        
        testo_guida = """BENVENUTO IN SOULJEM HYBRID!

Ecco i comandi principali per gestire la serata in totale sicurezza:

🎵 RADIO E SOTTOFONDI
- Tasto Sinistro sull'icona 📁: Carica un singolo file audio o video come sottofondo.
- Tasto Destro sull'icona 📁: Seleziona un'intera cartella. L'app creerà una playlist automatica (Auto-DJ) mescolando i brani.
- Pulsanti VIZ ON / JPG: Permettono di sovrapporre un video animato o il logo statico del locale alla radio in esecuzione.

🎤 KARAOKE & RICERCA (YOUTUBE)
- Per cercare un brano, usa la barra di ricerca veloce e premi Invio. 
- Quando selezioni un brano da YouTube, usa il tasto "Piano Bar". Il sistema proteggerà lo streaming inviandolo automaticamente nella Playlist (a destra), permettendo al sistema di scaricarlo in modo fluido.

🎶 CAMBIO TONALITÀ (PITCH)
- L'app permette di cambiare la tonalità al volo.
- Se la Modalità Turbo è DISATTIVATA: Il programma creerà un nuovo file fisico con la tonalità incorporata (consigliato per stabilità).
- Se la Modalità Turbo è ATTIVATA: Il programma applicherà l'effetto in diretta (richiede un PC performante).

🚀 TEST TURBO E PRESTAZIONI
- Usa il menu in alto "TURBO -> Esegui Test Prestazioni PC". L'app valuterà la potenza del processore e attiverà o disattiverà il Turbo in automatico. Puoi sempre disattivarlo manualmente dal menu se l'audio inizia a gracchiare.

🪟 GESTIONE SCHERMI E SALA
- Il Player Sala (MPV) si adatta in automatico al secondo schermo se collegato.
- Fino a quando non avvii un brano, lo schermo sala resterà in un elegante stato di Standby (nero o col logo)."""
        
        txt.insert(tk.END, testo_guida)
        txt.config(state=tk.DISABLED) # Rende il testo in sola lettura
        
        tk.Button(guida, text="Chiudi Manuale", command=guida.destroy, bg="#dc3545", fg="white", font=("Arial", 11, "bold")).pack(pady=10)
