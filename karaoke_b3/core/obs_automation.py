import time

class OBSAutomation:
    def __init__(self):
        self.connected = False
        print("[OBS] Modulo Automation inizializzato (Modalità Safe)")

    def connect(self):
        print("[OBS] Tentativo connessione simulato...")
        return False

    def set_scene(self, scene_name):
        print(f"[OBS] Richiesto cambio scena: {scene_name} (OBS Disconnesso)")

    def set_stato_karaoke(self):
        self.set_scene("SCENA_KARAOKE")

    def go_to_idle(self):
        self.set_scene("SCENA_IDLE")
        
    def go_to_karaoke(self):
        self.set_scene("SCENA_KARAOKE")
