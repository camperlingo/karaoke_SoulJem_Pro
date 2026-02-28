import os
import tkinter as tk

class LocalScanner:
    def __init__(self, listbox, status_label):
        self.lsb = listbox
        self.lbl = status_label
        self.current_path = os.path.expanduser("~/karaoke_clean/Basi_karaoke")
        self.all_files = []

    def scan(self, folder_path=None):
        if folder_path: self.current_path = folder_path
        
        self.lsb.delete(0, tk.END)
        self.all_files = []
        
        if not os.path.exists(self.current_path):
            os.makedirs(self.current_path, exist_ok=True)

        try:
            for f in sorted(os.listdir(self.current_path)):
                if f.lower().endswith(('.mid', '.kar', '.mp4', '.mp3', '.avi', '.mkv', '.cdg')):
                    self.all_files.append(f)
                    self.lsb.insert(tk.END, f)
            
            self.lbl.config(text=f"File Caricati: {len(self.all_files)}")
        except Exception as e:
            print(f"[SCANNER ERROR] {e}")

    def update_list(self, search_text):
        self.lsb.delete(0, tk.END)
        search_text = search_text.lower()
        for f in self.all_files:
            if search_text in f.lower():
                self.lsb.insert(tk.END, f)
            
    def start(self):
        self.scan()
