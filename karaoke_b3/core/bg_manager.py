import os
import random

class BackgroundManager:
    def __init__(self, main_window=None):
        self.mw = main_window 
        self.player = None 
        self.playlist = []
        self.current_track = None 
        self.is_playing = False
        self.random_mode = True
        self.base_volume = 50 
        self.is_ducked = False 

    def set_volume(self, value):
        """Imposta il volume e DISATTIVA IL DUCKING se attivo."""
        try:
            val = int(float(value))
            self.base_volume = val
            
            # Se l'utente tocca il volume, disattiviamo il "Sottofondo automatico"
            if self.is_ducked:
                print("[RADIO] Ducking disattivato manualmente.")
                self.is_ducked = False

            target = val 
            if self.mw and hasattr(self.mw, 'player'):
                # Protezione caricamento
                if getattr(self.mw.player, '_is_loading', False): return
                self.mw.player.set_volume(target)
        except Exception as e:
            print(f"[RADIO VOL ERROR] {e}")

    def load_path(self, path):
        """Carica directory o file e prepara la playlist."""
        if not path: return
        new_playlist = []
        target_file = None 
        
        # Normalizzazione percorsi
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
                            full_path = os.path.join(root, f).replace("\\", "/")
                            new_playlist.append(full_path)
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
        """Pausa/Play manuale."""
        if not self.playlist: return

        if not self.is_playing:
            self.is_playing = True
            self.play_current()
        else:
            if self.mw and hasattr(self.mw, 'player'):
                self.mw.player.toggle_pause()
            # NOTA: Non mettiamo is_playing a False qui per non rompere la logica UI

    def play_current(self):
        """Riproduce il brano corrente."""
        if not self.playlist: return
        track = self.playlist[0]
        self.current_track = track
        self.is_playing = True 
        
        print(f"[RADIO] Riproduzione: {os.path.basename(track)}")
        if self.mw and hasattr(self.mw, 'player'):
            # start_paused=False è vitale
            self.mw.player.load_media(track, is_radio=True, start_paused=False, start_time=0)

    def play_delayed(self, delay_ms=1000):
        if self.mw: self.mw.root.after(delay_ms, self.play_current)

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
        """Passa al prossimo brano (Auto-DJ)."""
        if self.playlist:
            # Rotazione: prendi il primo e mettilo in fondo
            track = self.playlist.pop(0)
            self.playlist.append(track)
            self.play_current()
            self.is_playing = True

    def stop(self):
        self.is_playing = False
        if self.mw and hasattr(self.mw, 'player'):
            self.mw.player.stop()

    # ============================================================
    # LE FUNZIONI MANCANTI CHE CAUSAVANO IL BLOCCO DELLO SLIDER!
    # ============================================================
    
    def get_time_pos(self):
        """Restituisce il tempo attuale dal player principale."""
        if self.mw and hasattr(self.mw, 'player'):
            return self.mw.player.get_time()
        return 0

    def get_duration(self):
        """Restituisce la durata totale dal player principale."""
        if self.mw and hasattr(self.mw, 'player'):
            return self.mw.player.get_length()
        return 1

    def next_track(self):
        """Alias per next() richiesto da main_window.py"""
        self.next()