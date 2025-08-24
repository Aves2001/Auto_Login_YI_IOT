# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import messagebox
import os
from dotenv import load_dotenv
import subprocess
import sys

ENV_FILE = ".env"
SCRIPT_TO_RUN = "auto_login_yi_iot.py"

# ------------------ функції ------------------
def save_env(email, password):
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        f.write(f"YI_EMAIL={email}\n")
        f.write(f"YI_PASSWORD={password}\n")

def run_script():
    try:
        subprocess.Popen(f'uv run "{SCRIPT_TO_RUN}"', shell=True)
    except Exception as e:
        messagebox.showerror("Помилка", f"Не вдалося запустити скрипт:\n{e}")

def on_login():
    email = entry_email.get().strip()
    password = entry_password.get().strip()
    if not email or not password:
        messagebox.showwarning("Помилка", "Будь ласка, заповніть обидва поля")
        return
    save_env(email, password)
    run_script()
    root.destroy()

# ------------------ перевірка .env ------------------
if os.path.exists(ENV_FILE):
    load_dotenv(ENV_FILE)
    email = os.getenv("YI_EMAIL")
    password = os.getenv("YI_PASSWORD")
    if email and password:
        run_script()
        sys.exit(0)

# ------------------ GUI ------------------
root = tk.Tk()
root.title("YI IOT Login")
root.geometry("360x220")
root.resizable(False, False)
root.configure(bg="#2b2b2b")

# --- Заголовок ---
lbl_title = tk.Label(root, text="Вхід в YI IOT", font=("Arial", 18, "bold"), bg="#2b2b2b", fg="white")
lbl_title.pack(pady=(15, 10))

# --- Email ---
lbl_email = tk.Label(root, text="Email:", bg="#2b2b2b", fg="white", font=("Arial", 10))
lbl_email.pack(pady=(5, 0))
entry_email = tk.Entry(root, width=35, bg="#3c3f41", fg="white", insertbackground="white")
entry_email.pack(pady=(0, 10))
entry_email.focus()

# --- Password ---
lbl_pass = tk.Label(root, text="Password:", bg="#2b2b2b", fg="white", font=("Arial", 10))
lbl_pass.pack(pady=(5, 0))
entry_password = tk.Entry(root, width=35, show="*", bg="#3c3f41", fg="white", insertbackground="white")
entry_password.pack(pady=(0, 20))

# --- Контекстне меню для вставки ---
def create_context_menu(entry):
    menu = tk.Menu(root, tearoff=0)
    menu.add_command(label="Вставити", command=lambda: entry.event_generate("<<Paste>>"))
    def show_menu(event):
        menu.tk_popup(event.x_root, event.y_root)
    entry.bind("<Button-3>", show_menu)

create_context_menu(entry_email)
create_context_menu(entry_password)

# --- Кнопка Login ---
btn_login = tk.Button(root, text="Login", width=15, command=on_login, bg="#4b6eaf", fg="white", font=("Arial", 10))
btn_login.pack(pady=(0, 10))

root.mainloop()
