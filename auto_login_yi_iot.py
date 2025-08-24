# -*- coding: utf-8 -*-
"""
Auto-Login для YI IOT на Windows 10.
Алгоритм:
1) Запустити (або під’єднатись до вже запущеного) YI IOT.
2) Дочекатися вікна логіну.
3) Спроба через UIA знайти два Edit-поля (email, password) і кнопку входу.
4) Якщо не вдалось — фолбек: фокус на вікні → вводимо email → TAB → пароль → ENTER.
"""

import os
import subprocess
import time
from typing import List
import ctypes
import ctypes.wintypes as wt

import psutil
import pyautogui
from pywinauto import Application, Desktop
from pywinauto.timings import TimeoutError as PwaTimeout
from dotenv import load_dotenv

# -------------------- НАЛАШТУВАННЯ --------------------
load_dotenv()
YI_EXE = r"C:\Program Files (x86)\YIIOTHomePCClientIntl\YIIOTHomePCClientIntl.exe"  # перевір шлях до .exe
EMAIL = os.getenv("YI_EMAIL", "Не знайдено")
PASSWORD = os.getenv("YI_PASSWORD", "Не знайдено")
APP_TITLE_RE = r".*\bYI\b.*\bIOT\b.*"  # гнучкий пошук заголовка
APP_PROCESS_NAME_CANDIDATES = ["YIIOT.exe", "YI IOT.exe", "YI_IOT.exe", "YIIOTHomePCClientIntl.exe"]

# Час очікування, сек
LAUNCH_TIMEOUT = 40
POST_LAUNCH_SETTLE = 3
UI_FIND_TIMEOUT = 20


# -------------------- УТИЛІТИ --------------------
def is_running(proc_names: List[str]) -> bool:
    names = set(n.lower() for n in proc_names)
    for p in psutil.process_iter(attrs=["name"]):
        try:
            if (p.info["name"] or "").lower() in names:
                return True
        except psutil.Error:
            continue
    return False


def start_or_attach(exe_path: str) -> Application:
    """Стартує застосунок або під’єднується, якщо вже запущений."""
    if is_running(APP_PROCESS_NAME_CANDIDATES):
        # Під’єднатись до існуючого процесу через Desktop
        # (конкретний PID не обов’язковий — працюватимемо по вікну)
        return Application(backend="uia")
    else:
        # Запустити
        subprocess.Popen(exe_path, shell=False)
        return Application(backend="uia")


def wait_for_main_window(title_re: str, timeout_s: int):
    """Чекає появи головного/логін-вікна YI IOT."""
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            win = Desktop(backend="uia").window(title_re=title_re)
            if win.exists() and win.is_visible():
                return win
        except Exception:
            pass
        time.sleep(0.5)
    raise PwaTimeout(f"Вікно з заголовком /{title_re}/ не з'явилось за {timeout_s} с.")


def bring_to_front(win):
    try:
        win.set_focus()
    except Exception:
        try:
            win.wrapper_object().set_focus()
        except Exception:
            pass


def try_uia_login(win, email: str, password: str) -> bool:
    """
    Спроба знайти через UIA поля Edit (email, password) і кнопку входу.
    Повертає True, якщо вдалося; False — якщо ні.
    """
    deadline = time.time() + UI_FIND_TIMEOUT
    while time.time() < deadline:
        try:
            bring_to_front(win)
            # Знайти усі Edit на формі
            edits = win.descendants(control_type="Edit")
            if len(edits) >= 2:
                # гіпотеза: перше поле — email, друге — пароль
                email_edit, pass_edit = edits[0], edits[1]
                try:
                    email_edit.set_edit_text("")  # очистити
                    email_edit.type_keys("^a{BACKSPACE}", set_foreground=True)
                except Exception:
                    pass
                email_edit.type_keys(email, with_spaces=True, set_foreground=True)

                try:
                    pass_edit.set_edit_text("")  # очистити
                    pass_edit.type_keys("^a{BACKSPACE}", set_foreground=True)
                except Exception:
                    pass
                # Паролі інколи не приймають paste — вводимо символьним набором
                pass_edit.type_keys(password, with_spaces=True, set_foreground=True)

                # Спробувати натиснути кнопку
                buttons = win.descendants(control_type="Button")
                login_labels = {"Sign in", "Sign In", "Log in", "Log In", "Login",
                                "Вхід", "Увійти", "Увійти/Вхід"}
                clicked = False
                for b in buttons:
                    try:
                        txt = (b.window_text() or "").strip()
                        if txt in login_labels:
                            b.click_input()
                            clicked = True
                            break
                    except Exception:
                        continue

                if not clicked:
                    # Якщо кнопка не знайдена — Enter
                    pass_edit.type_keys("{ENTER}", set_foreground=True)

                return True
        except Exception:
            # дати інтерфейсу стабілізуватись
            time.sleep(0.5)
    return False


def fallback_keyboard(win, email: str, password: str):
    """
    Фолбек: наводимо фокус на центр вікна імітуємо:
    email → TAB → password → ENTER
    """
    try:
        rect = win.rectangle()
        cx = int((rect.left + rect.right) / 2)
        cy = int((rect.top + rect.bottom) / 2)
        bring_to_front(win)
        time.sleep(0.3)
        pyautogui.moveTo(cx, cy, duration=0.2)
        pyautogui.click()  # фокус на формі

        # Email
        pyautogui.hotkey("ctrl", "a")
        pyautogui.press("backspace")
        pyautogui.typewrite(email, interval=0.02)

        # До пароля
        pyautogui.press("tab")
        time.sleep(0.1)

        # Password
        pyautogui.hotkey("ctrl", "a")
        pyautogui.press("backspace")
        pyautogui.typewrite(password, interval=0.02)

        # Вхід
        pyautogui.press("enter")
    except Exception:
        # останній шанс — просто Enter
        pyautogui.press("enter")


def maximize_window(win):
    """
    Windows 10: розгорнути вікно без win.set_focus()/win.maximize().
    Працює через WinAPI: ShowWindowAsync(SW_MAXIMIZE) + WM_SYSCOMMAND(SC_MAXIMIZE).
    Додатковий фолбек — SetWindowPos до робочої області (без перекриття панеллю задач).
    """
    # 1) Отримати HWND
    try:
        try:
            hwnd = int(win.handle)
        except Exception:
            hwnd = int(win.wrapper_object().handle)
    except Exception:
        return  # не вдалося отримати хендл

    user32 = ctypes.windll.user32

    # 2) Спроба через ShowWindowAsync
    SW_RESTORE = 9
    SW_MAXIMIZE = 3
    try:
        user32.ShowWindow(hwnd, SW_RESTORE)  # на всяк випадок
        user32.ShowWindowAsync(hwnd, SW_MAXIMIZE)  # не чіпає фокус напряму
    except Exception:
        pass

    # 3) Підштовхнути системною командою (деякі вікна ігнорують ShowWindow)
    WM_SYSCOMMAND = 0x0112
    SC_MAXIMIZE = 0xF030
    try:
        user32.PostMessageW(hwnd, WM_SYSCOMMAND, SC_MAXIMIZE, 0)
    except Exception:
        pass

    # 4) Фолбек: розтягнути до робочої області (без справжнього "Maximize")
    #    Якщо попередні кроки не спрацювали, це дасть вікно на весь робочий стіл
    SPI_GETWORKAREA = 0x0030
    rect = wt.RECT()
    if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
        SWP_NOZORDER = 0x0004
        SWP_SHOWWINDOW = 0x0040
        try:
            user32.SetWindowPos(
                hwnd,
                None,
                rect.left,
                rect.top,
                rect.right - rect.left,
                rect.bottom - rect.top,
                SWP_NOZORDER | SWP_SHOWWINDOW
            )
        except Exception:
            pass


# -------------------- ГОЛОВНИЙ ПОТІК --------------------
def main():
    if not os.path.exists(YI_EXE) and not is_running(APP_PROCESS_NAME_CANDIDATES):
        raise FileNotFoundError(f"Не знайдено YI IOT: {YI_EXE}")

    app = start_or_attach(YI_EXE)

    # Дати застосунку підняти головне вікно
    time.sleep(POST_LAUNCH_SETTLE)

    # Дочекатися вікна
    win = wait_for_main_window(APP_TITLE_RE, LAUNCH_TIMEOUT)

    # Спроба через UIA
    ok = try_uia_login(win, EMAIL, PASSWORD)
    if not ok:
        # Фолбек-клавіатура
        fallback_keyboard(win, EMAIL, PASSWORD)
    # >>> Розгорнути вікно на весь екран <<<
    maximize_window(win)


if __name__ == "__main__":
    # Невеликі затримки, щоб уникати колізій зі стартом системи/мережі
    time.sleep(2)
    main()
