import obsws_python as obs
import time
import threading

class OBSAutomation:
    def __init__(self, host='localhost', port=4455, password=''):
        self.host = host
        self.port = port
        self.password = password
        self.client = None
        self.is_connected = False
        
        # --- MAPPA SCENE AGGIORNATA ---
        # Usiamo SCENA_KARAOKE per l'IDLE perché contiene già il logo/visualizer
        self.SCENE_IDLE = "SCENA_KARAOKE"       
        
        # Scena per il testo del MIDI
        self.SCENE_MIDI = "SCENA_MIDI"       
        
        # Scena per i Video MP4 (stessa del logo)
        self.SCENE_VIDEO = "SCENA_KARAOKE"   
        
        # Scena per la ricerca (Attenzione alle maiuscole!)
        self.SCENE_YOUTUBE = "SCENA_YouTube" 

        # Connessione automatica
        self.connect()

    def connect(self):
        try:
            self.client = obs.ReqClient(host=self.host, port=self.port, password=self.password)
            self.is_connected = True
            print("[OBS] ✅ Connesso a OBS Studio!")
            ver = self.client.get_version()
            print(f"[OBS] Versione OBS: {ver.obs_version}")
        except Exception as e:
            print(f"[OBS] ❌ Impossibile connettersi a OBS: {e}")
            self.is_connected = False

    def switch_scene(self, scene_name):
        """Cambia scena in OBS in modo sicuro"""
        if not self.is_connected: self.connect()
        
        if self.is_connected:
            try:
                self.client.set_current_program_scene(scene_name)
                print(f"[OBS] 🎬 Cambio Scena -> {scene_name}")
            except Exception as e:
                print(f"[OBS] Errore cambio scena ({scene_name}): {e}")

    # --- AZIONI DI REGIA ---
    def go_to_idle(self):
        self.switch_scene(self.SCENE_IDLE)

    def go_to_midi(self):
        self.switch_scene(self.SCENE_MIDI)

    def go_to_video(self):
        self.switch_scene(self.SCENE_VIDEO)
        
    def go_to_youtube(self):
        self.switch_scene(self.SCENE_YOUTUBE)