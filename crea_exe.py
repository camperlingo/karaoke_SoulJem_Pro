import PyInstaller.__main__
import os
import shutil

# Nome del tuo programma
APP_NAME = "Karaoke_Soul_Jem_Pro"

# Percorso della cartella assets
ASSETS_DIR = "assets" 
# Percorso del pacchetto sorgente (o cartelle codice)
SOURCE_PKG = "karaoke_b3"

def build():
    print("🔥 INIZIO LA COTTURA DELL'EXE CON PATCH AUDIO...")
    
    # Comandi per PyInstaller
    args = [
        'main.py',                       # Il file principale
        f'--name={APP_NAME}',            # Nome dell'exe
        '--console',                     # Debug Mode: VEDIAMO GLI ERRORI (importante ora!)
        '--onefile',                     # Unico file .exe
        '--clean',                       # Pulisci cache prima di iniziare
        
        # --- INCLUSIONE CARTELLE ---
        f'--add-data={ASSETS_DIR}{os.pathsep}{ASSETS_DIR}',  # Include la cartella assets
        f'--add-data={SOURCE_PKG}{os.pathsep}{SOURCE_PKG}',  # Include il codice sorgente
        
        # --- IMPORT NASCOSTI (PATCH CRITICA) ---
        '--hidden-import=PIL',
        '--hidden-import=PIL._tkinter_finder',
        '--hidden-import=yt_dlp',
        '--hidden-import=tkinter',
        '--hidden-import=fluidsynth',
        
        # --- AGGIUNTA FONDAMENTALE PER MIDI ---
        '--hidden-import=rtmidi',                      # <--- NUOVO
        '--hidden-import=mido.backends.rtmidi',        # <--- NUOVO
        '--hidden-import=mido.backends.rtmidi_python', # <--- NUOVO (Sicurezza)
        '--hidden-import=plyer.platforms.win.notification',
        
        # --- ICONA ---
        '--icon=assets/icona_karaoke.ico', 
    ]

    # Lancia PyInstaller
    PyInstaller.__main__.run(args)
    
    print("\n✅ COTTURA COMPLETATA!")
    print(f"👉 Trovi il file in: dist/{APP_NAME}.exe")
    print("⚠️ IMPORTANTE: Copia FluidR3_GM.sf2 e TUTTE le DLL in dist!")

if __name__ == "__main__":
    build()