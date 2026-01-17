import os
import threading
import time

class PlaylistLogic:
    """
    Gestione logica playlist + diario (history)
    Versione BLINDATA per compatibilità Browser/Thread
    """

    def __init__(self, main_window):
        self.mw = main_window
        if not hasattr(self.mw, "play_history"):
            self.mw.play_history = []

    # ==========================================================
    # ADD TO PLAYLIST (CON THREAD SAFETY)
    # ==========================================================
    def add_to_playlist(self, name, song, source, pitch):
        """
        Punto di ingresso. Se chiamato da un thread esterno (es. Browser),
        si auto-schedula sul main thread per evitare crash o blocchi.
        """
        # Se non siamo nel thread principale, ci spostiamo lì
        if threading.current_thread() is not threading.main_thread():
            print(f"[PLAYLIST] Rilevata chiamata da thread esterno -> Scheduling su Main Thread")
            self.mw.root.after(0, lambda: self.add_to_playlist(name, song, source, pitch))
            return

        print(f"[PLAYLIST] Aggiunta richiesta: {song} (Source: {source[:30]}...)")

        try:
            pitch = int(pitch)
        except Exception:
            pitch = 0

        source = str(source).strip()

        item = {
            "id": os.urandom(6).hex(),
            "name": name,
            "song": song,
            "source": source,
            "pitch": pitch,
            "path": None,
            "phase": "IDLE",
            "progress": 0,
        }

        self.mw.playlist_data.append(item)
        self.mw.refresh_tree()

        # --- [PATCH MIDI] IL MIDI NON DEVE ESSERE PROCESSATO DA FFMPEG ---
        # Il MIDI è sempre pronto subito. Il pitch lo gestisce FluidSynth live.
        if source.lower().endswith(('.mid', '.midi', '.kar')):
            print(f"[PLAYLIST] MIDI Pronto (Skip FFmpeg): {source}")
            item["path"] = source  # Il path finale è il file stesso
            item["phase"] = "DONE"
            item["progress"] = 100
            self.mw.refresh_tree()
            return  # <--- STOP QUI! Non avviare _start_processing
        # -----------------------------------------------------------------

        # SE È FILE LOCALE E PITCH 0 -> PRONTO SUBITO (Per MP3/Video)
        if int(pitch) == 0 and not source.startswith("http"):
            if os.path.exists(source):
                print(f"[PLAYLIST] File locale standard rilevato: {source}")
                item["path"] = source
                item["phase"] = "DONE"
                item["progress"] = 100
                self.mw.refresh_tree()
                return

        # AVVIO DOWNLOAD ROBUSTO (Solo per MP3/Video non pronti)
        self._start_processing(item)

    # ==========================================================
    # UPDATE / EDIT
    # ==========================================================
    def update_singer(self, index, name, song, source, pitch):
        if index >= len(self.mw.playlist_data):
            return

        item = self.mw.playlist_data[index]

        try:
            pitch = int(pitch)
        except: pitch = 0
        source = str(source).strip()

        needs_processing = (source != item.get("source") or pitch != item.get("pitch"))

        item["name"] = name
        item["song"] = song
        item["source"] = source
        item["pitch"] = pitch
        
        # --- [PATCH MIDI EDIT] SE MODIFICHI UN MIDI, NON RIPROCESSARE ---
        if source.lower().endswith(('.mid', '.midi', '.kar')):
            # Aggiorniamo solo i metadati, il file resta lo stesso
            item["path"] = source
            item["phase"] = "DONE" 
            item["progress"] = 100
            self.mw.refresh_tree()
            return
        # ---------------------------------------------------------------

        if not needs_processing:
            self.mw.refresh_tree()
            return

        item["path"] = None
        item["phase"] = "IDLE"
        item["progress"] = 0
        self.mw.refresh_tree()
        self._start_processing(item)

    # ==========================================================
    # PROCESS (TIMER PERSISTENTE E LOG ESTESI)
    # ==========================================================
    def _start_processing(self, item):
        """
        Avvia il download usando un Timer persistente salvato nell'item.
        Questo impedisce che il timer venga cancellato dalla memoria.
        """
        print(f"[PLAYLIST DEBUG] Avvio Timer per: {item['song']}")
        
        def run_thread_safe():
            # Questo codice gira in un thread separato dopo 2.0 secondi
            print(f"[PLAYLIST DEBUG] Timer SCATTATO per: {item['song']}")
            # Richiediamo l'esecuzione al Main Thread
            self.mw.root.after(0, lambda: self._execute_download(item))

        # SALVIAMO IL TIMER NELL'ITEM PER EVITARE GARBAGE COLLECTION
        # Aumentiamo a 2.0 secondi per sicurezza massima col browser
        t = threading.Timer(2.0, run_thread_safe)
        t.daemon = True 
        item['_process_timer'] = t 
        t.start()

    def _execute_download(self, item):
        """Esegue il download effettivo (sul Main Thread)"""
        print(f"[PLAYLIST DEBUG] _execute_download chiamato per: {item['song']}")
        try:
            # Verifica esistenza item
            if item in self.mw.playlist_data:
                idx = self.mw.playlist_data.index(item)
                clean_source = str(item["source"]).strip()
                
                # ULTIMA SICUREZZA: Se per caso un MIDI finisce qui, fermiamolo
                if clean_source.lower().endswith(('.mid', '.midi', '.kar')):
                    print(f"[PLAYLIST] MIDI Intercettato in download -> Forzo DONE")
                    item["phase"] = "DONE"
                    item["path"] = clean_source
                    self.mw.refresh_tree()
                    return

                print(f"[PLAYLIST] Lancio MediaLogic per idx {idx} -> {clean_source[:40]}...")
                self.mw.media_logic.start_direct_process(clean_source, item["pitch"], index=idx)
            else:
                print(f"[PLAYLIST WARN] Item non più in lista: {item['song']}")
                
        except Exception as e:
            print(f"[PLAYLIST ERROR] Errore critico in download: {e}")
            item["phase"] = "ERROR"
            self.mw.refresh_tree()

    # ==========================================================
    # HISTORY & RECENT
    # ==========================================================
    def add_recent(self, file_path):
        """Aggiunge un file alla cronologia recente (play_history)"""
        # Creiamo un item al volo se non esiste
        import os
        item = {
            "name": "Diretto", # O potremmo passare il nome se lo avessimo
            "song": os.path.basename(file_path),
            "source": file_path,
            "pitch": 0,
            "timestamp": time.time()
        }
        self.mw.play_history.append(item)
        # Limita la storia a 50 elementi
        if len(self.mw.play_history) > 50:
            self.mw.play_history.pop(0)

    # ==========================================================
    # ALTRE FUNZIONI (MOVE, MARK AS PLAYING)
    # ==========================================================
    def move_item(self, direction):
        tree = self.mw.tree
        sel = tree.selection()
        if not sel: return
        idx = tree.index(sel[0])
        new_idx = idx + direction
        if not (0 <= new_idx < len(self.mw.playlist_data)): return
        self.mw.playlist_data[idx], self.mw.playlist_data[new_idx] = (
            self.mw.playlist_data[new_idx], self.mw.playlist_data[idx]
        )
        self.mw.refresh_tree()
        children = tree.get_children()
        tree.selection_set(children[new_idx])
        tree.see(children[new_idx])

    def mark_as_playing(self, index):
        if index >= len(self.mw.playlist_data): return
        item = self.mw.playlist_data[index]
        self.mw.play_history.append(item.copy())
        del self.mw.playlist_data[index]
        self.mw.refresh_tree()