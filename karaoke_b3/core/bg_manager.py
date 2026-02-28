import os
import random

class BackgroundManager:
    def __init__(self, main_window=None):
        self.mw = main_window 
        self.playlist = []
        self.is_playing = False
        self.random_mode = True
        self.base_volume = 50 
        self.is_ducked = False 
        self._timer_id = None # Per cancellare il play_delayed

    def set_volume(self, value):
        try:
            val = int(float(value))
            self.base_volume = val
            if self.is_ducked:
                self.is_ducked = False
            target = val 
            if self.mw and hasattr(self.mw, 'player'):
                if getattr(self.mw.player, '_is_loading', False): return
                self.mw.player.set_volume(target)
        except: pass

    def load_path(self, path):
        if not path: return
        new_playlist = []
        target_file = None 
        
        if os.path.isfile(path):
            target_file = path.replace("\\", "/") 
            directory = os.path.dirname(path)
        else:
            directory = path
            
        if os.path.isdir(directory):
            ext = ('.mp3', '.m4a', '.wav', '.flac', '.mp4', '.avi', '.mkv', '.webm')
            try:
                for root, _, files in os.walk(directory):
                    for f in files:
                        if f.lower().endswith(ext):
                            new_playlist.append(os.path.join(root, f).replace("\\", "/"))
            except: pass
            
        if new_playlist:
            if self.random_mode: random.shuffle(new_playlist)
            else: new_playlist.sort()
            
            if target_file and target_file in new_playlist:
                new_playlist.remove(target_file)
                new_playlist.insert(0, target_file) 
            
            self.playlist = new_playlist
            print(f"[RADIO] Caricati {len(self.playlist)} brani.")
            
            if target_file:
                self.is_playing = True
                self.play_current()

    def toggle_playback(self):
        if not self.playlist: return
        if not self.is_playing:
            self.is_playing = True
            self.play_current()
        else:
            if self.mw and hasattr(self.mw, 'player'):
                self.mw.player.toggle_pause()

    def play_current(self):
        if not self.playlist: return
        # Se siamo stati fermati nel frattempo, non suonare!
        if not self.is_playing: return 
        
        track = self.playlist[0]
        print(f"[RADIO] Riproduzione: {os.path.basename(track)}")
        
        if self.mw and hasattr(self.mw, 'player'):
            # Ora supporta start_time=0 grazie al nuovo player.py
            self.mw.player.load_media(track, is_radio=True, start_paused=False, start_time=0)

    def play_delayed(self, delay_ms=1000):
        # Cancelliamo timer precedenti per evitare sovrapposizioni
        if self._timer_id:
            try: self.mw.root.after_cancel(self._timer_id)
            except: pass
        if self.mw: 
            self._timer_id = self.mw.root.after(delay_ms, self.play_current)

    def reload_current(self):
        if not self.is_playing or not self.playlist: return
        track = self.playlist[0]
        curr_time = 0
        if self.mw and hasattr(self.mw, 'player'):
            curr_time = self.mw.player.get_time()
            self.mw.player.load_media(track, is_radio=True, start_paused=False, start_time=curr_time)

    def set_ducking(self, enabled, force=False):
        self.is_ducked = enabled
        target = 5 if enabled else self.base_volume
        if self.mw and hasattr(self.mw, 'player'):
             self.mw.player.set_volume(target)

    def next(self):
        if self.playlist and self.is_playing:
            track = self.playlist.pop(0)
            self.playlist.append(track)
            self.play_current()

    def stop(self):
        self.is_playing = False
        # Cancella eventuali ripartenze programmate
        if self._timer_id and self.mw:
            try: self.mw.root.after_cancel(self._timer_id)
            except: pass
        
        if self.mw and hasattr(self.mw, 'player'):
            self.mw.player.stop()

    def get_time_pos(self):
        if self.mw and hasattr(self.mw, 'player'): return self.mw.player.get_time()
        return 0

    def get_duration(self):
        if self.mw and hasattr(self.mw, 'player'): return self.mw.player.get_length()
        return 1

    def next_track(self):
        self.next()
