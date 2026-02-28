import os
import json
import yt_dlp

# --- FUNZIONE PER LEGGERE I SETTAGGI DAL MENU ---
def get_settings():
    """Carica i settaggi utente o usa i default se non esistono."""
    default = {
        "audio": {"bitrate": "192", "rate": "44100"},
        "video": {"res": "720"}
    }
    try:
        path = os.path.expanduser("~/karaoke_clean/settings.json")
        if os.path.exists(path):
            with open(path, 'r') as f:
                saved = json.load(f)
                # Unisce i salvati con i default per evitare errori
                if "audio" in saved: default["audio"].update(saved["audio"])
                if "video" in saved: default["video"].update(saved["video"])
    except: pass
    return default

# --- RICERCA ROBUSTA (Preservata dal tuo file originale) ---
def search_youtube(query, max_results=6):
    """
    Cerca su YouTube e restituisce una LISTA di risultati puliti.
    Corregge il problema dei link 'sporchi' usando l'ID del video.
    """
    print(f"[YOUTUBE BROWSER] Ricerca approfondita per: '{query}'...")
    
    ydl_opts = {
        'format': 'bestaudio/best',
        'noplaylist': True,
        'quiet': True,
        'no_warnings': True,
        'extract_flat': False, # Serve False per avere le thumbnails
        'default_search': f'ytsearch{max_results}',
        'http_headers': {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/91.0.4472.124 Safari/537.36',
            'Accept-Language': 'en-US,en;q=0.9',
        }
    }

    results = []

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(query, download=False)
            
            if 'entries' in info:
                entries = info['entries']
            elif 'id' in info:
                entries = [info]
            else:
                entries = []

            for entry in entries:
                if not entry: continue

                # FIX CRUCIALE PER IL LINK
                video_id = entry.get('id')
                if video_id:
                    clean_url = f"https://www.youtube.com/watch?v={video_id}"
                else:
                    clean_url = entry.get('webpage_url', entry.get('url', ''))

                # Recupera thumbnail
                thumb = entry.get('thumbnail', '')
                
                results.append({
                    "title": entry.get('title', 'Titolo Sconosciuto'),
                    "url": clean_url, 
                    "thumb": thumb,
                    "duration": entry.get('duration', 0)
                })
            
            print(f"[YOUTUBE BROWSER] Trovati {len(results)} risultati.")
            return results

    except Exception as e:
        print(f"[ERRORE RICERCA] {e}")
        return []

# --- NUOVA FUNZIONE DI DOWNLOAD (Usa i settaggi del Menu) ---
def download_video(url, output_path, update_callback=None):
    """
    Scarica applicando la risoluzione e il bitrate scelti nel Menu.
    """
    settings = get_settings()
    
    # Parametri Audio
    audio_br = settings["audio"]["bitrate"]
    audio_hz = settings["audio"]["rate"]
    
    # Parametri Video
    res_key = settings["video"]["res"]
    
    print(f"[DOWNLOADER] Configurazione: Video={res_key} | Audio={audio_br}k @ {audio_hz}Hz")

    # Configurazione base
    ydl_opts = {
        'outtmpl': output_path,
        'noplaylist': True,
        'quiet': True,
        'no_warnings': True,
        # Callback per la barra di avanzamento
        'progress_hooks': [lambda d: update_callback(d) if update_callback else None],
    }

    # LOGICA DI FORMATO AVANZATA
    if res_key == "audio_only":
        # Modalità SOLO AUDIO (MP3)
        ydl_opts.update({
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': audio_br,
            }],
            'postprocessor_args': ['-ar', audio_hz],
        })
    else:
        # Modalità VIDEO + AUDIO MIGLIORATO
        # Scarica il miglior video entro la risoluzione scelta + miglior audio
        ydl_opts.update({
            'format': f'bestvideo[height<={res_key}]+bestaudio/best[height<={res_key}]',
            'merge_output_format': 'mp4',
            # Forziamo la qualità audio anche nel video (ricodifica se necessario)
            'postprocessor_args': ['-ar', audio_hz, '-b:a', f'{audio_br}k'],
        })

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
        return True
    except Exception as e:
        print(f"[DOWNLOAD ERROR] {e}")
        return False