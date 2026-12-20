
import os
import sys
import json
import time
import math
import queue
import struct
import threading
import subprocess
import webbrowser
import platform
import tempfile
from datetime import datetime
import ctypes
import re
from pathlib import Path
from tkinter import messagebox

import pyautogui
import customtkinter as ctk
import tkinter as tk
import sounddevice as sd
import pyttsx3
import requests
from dotenv import load_dotenv
from vosk import Model, KaldiRecognizer


# ============================================================
# JARVIS DESKTOP 1.0.4
# ============================================================

APP_VERSION = "1.0.4"
GITHUB_REPO = "selimstone/JARVIS"
GITHUB_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
UPDATE_ASSET_NAME = "JARVIS-update.zip"

IS_FROZEN = getattr(sys, "frozen", False)
BASE_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))

load_dotenv(BASE_DIR / ".env", override=True)

API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
MODEL_PATH = RESOURCE_DIR / "model"
ICON_PATH = RESOURCE_DIR / "jarvis.ico"

UPDATER_PATH = (
    Path(os.getenv("LOCALAPPDATA", str(Path.home())))
    / "Programs" / "JARVIS-Updater" / "JARVIS-Updater.exe"
)

SAMPLE_RATE = 16000
WAKE_WORD = "selam"

API_URL = "https://openrouter.ai/api/v1/chat/completions"
AI_MODEL = "openrouter/free"

SYSTEM_PROMPT = """
Sen JARVIS isimli kişisel yapay zekâ asistanısın.
Kullanıcınla Türkçe konuş. Doğal, zeki, samimi ve yardımcı ol.
Cevaplarını konuşarak dinlenmeye uygun, açık ve mümkün olduğunca kısa tut.
Gerektiğinde adım adım açıklama yap. Kendini JARVIS olarak tanıt.
"""

# ============================================================
# THEME
# ============================================================

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG = "#070B12"
SIDEBAR = "#0A111D"
PANEL = "#0E1928"
PANEL_LIGHT = "#122237"
PANEL_DARK = "#0A1421"
BORDER = "#1A3048"

BLUE = "#38BDF8"
CYAN = "#67E8F9"
BLUE_DARK = "#0876A8"
WHITE = "#EDF6FF"
MUTED = "#8296AC"
GREEN = "#34D399"
AMBER = "#FBBF24"
RED = "#FB7185"

audio_queue = queue.Queue(maxsize=120)
ui_queue = queue.Queue()
stop_event = threading.Event()

audio_level = 0.0
system_active = False
listener_thread = None
conversation_history = []
last_wake_time = 0.0
pending_power_action = None
app_closing = False
chat_busy = False

history_lock = threading.Lock()
chat_lock = threading.Lock()


# ============================================================
# MAIN WINDOW
# ============================================================

app = ctk.CTk()
app.title("JARVIS | Kişisel Ai Sistemi")
app.geometry("1450x900")
app.minsize(1120, 740)
app.configure(fg_color=BG)

try:
    if ICON_PATH.is_file():
        app.iconbitmap(str(ICON_PATH))
except Exception:
    pass


# ============================================================
# UI HELPERS
# ============================================================

def post_ui(kind, *values):
    if not app_closing:
        ui_queue.put((kind, values))


def set_status(text, color=BLUE):
    status_text.configure(text=text)
    status_dot.configure(text_color=color)
    status_text.configure(text_color=color)


def add_activity(message):
    if app_closing:
        return

    activity_box.configure(state="normal")
    activity_box.insert(
        "end",
        f"{time.strftime('%H:%M:%S')}   {message}\n"
    )
    activity_box.see("end")
    activity_box.configure(state="disabled")


def copy_chat_message(message):
    try:
        app.clipboard_clear()
        app.clipboard_append(str(message))
        app.update()
        set_status("MESAJ KOPYALANDI", GREEN)
    except Exception as error:
        print("Kopyalama hatası:", error)



def add_message(role, message, timestamp=None, save=True, chat_id=None):
    if app_closing:
        return

    timestamp = timestamp or time.strftime("%H:%M")

    role_text = str(role).lower()
    is_user = any(
        word in role_text
        for word in ("user", "sen", "kullanıcı")
    )

    bubble = ctk.CTkFrame(
        chat_area,
        fg_color="#102B43" if is_user else "#10251F",
        corner_radius=10,
        border_width=1,
        border_color=BLUE if is_user else "#237B5C"
    )

    bubble.pack(
        anchor="e" if is_user else "w",
        padx=7,
        pady=5
    )

    ctk.CTkLabel(
        bubble,
        text=f"{'SEN' if is_user else 'J.A.R.V.I.S'}  •  {timestamp}",
        text_color=CYAN if is_user else GREEN,
        font=("Segoe UI", 8, "bold")
    ).pack(anchor="w", padx=10, pady=(7, 2))

    ctk.CTkLabel(
        bubble,
        text=str(message),
        text_color=WHITE,
        font=("Segoe UI", 10),
        justify="left",
        wraplength=500
    ).pack(anchor="w", padx=10, pady=(2, 8))

    if save:
        save_chat_message(
            role,
            message,
            timestamp,
            chat_id
        )

    chat_area.after(
        100,
        lambda: chat_area._parent_canvas.yview_moveto(1.0)
    )

timestamp = time.strftime("%H:%M")
def clear_chat():
    global conversation_history

    with history_lock:
        conversation_history = []

    chat = next(
        (item for item in chat_sessions if item["id"] == current_chat_id),
        None
    )

    if chat:
        chat["messages"] = []
        chat["title"] = "Yeni Sohbet"

    for widget in chat_area.winfo_children():
        widget.destroy()

    add_message(
        "assistant",
        "Sohbet temizlendi. Yeni bir başlangıç yapabiliriz."
    )

    save_chat_sessions()
    refresh_chat_history()

def process_ui_queue():
    if app_closing:
        return

    try:
        while True:
            kind, values = ui_queue.get_nowait()

            if kind == "status":
                set_status(*values)

            elif kind == "message":
                add_message(*values)

            elif kind == "log":
                add_activity(*values)

            elif kind == "system":
                update_system_button()

            elif kind == "clear":
                clear_chat()

            elif kind == "audio":
                update_audio_indicator(*values)

            elif kind == "speak":
                add_activity("Sesli yanıt isteği alındı.")

    except queue.Empty:
        pass

    if not app_closing:
        app.after(80, process_ui_queue)


# ============================================================
# COMPUTER COMMANDS
# ============================================================

def handle_computer_command(command):
    global pending_power_action

    command = command.lower().strip()
    command = command.replace("'", "").replace("’", "")

    # Power confirmation
    if pending_power_action:
        if command in [
            "evet", "onaylıyorum", "onay veriyorum",
            "tamam", "hayır", "hayir", "iptal"
        ]:
            if command in ["evet", "onaylıyorum", "onay veriyorum", "tamam"]:
                action = pending_power_action
                pending_power_action = None

                if action == "shutdown":
                    subprocess.Popen("shutdown /s /t 10", shell=True)
                    return "Bilgisayar 10 saniye içinde kapatılacak."

                if action == "restart":
                    subprocess.Popen("shutdown /r /t 10", shell=True)
                    return "Bilgisayar 10 saniye içinde yeniden başlatılacak."

                if action == "sleep":
                    subprocess.Popen(
                        "rundll32.exe powrprof.dll,SetSuspendState 0,1,0",
                        shell=True
                    )
                    return "Bilgisayarı uyku moduna alıyorum."

            pending_power_action = None
            return "İşlemi iptal ettim."

        pending_power_action = None
        return "Onay alamadım. Güç işlemini iptal ettim."

    # Cancel shutdown
    if any(x in command for x in [
        "kapatmayı iptal et",
        "yeniden başlatmayı iptal et",
        "kapatma işlemini iptal et",
        "işlemi iptal et"
    ]):
        result = subprocess.run(
            "shutdown /a",
            shell=True,
            capture_output=True,
            text=True
        )

        if result.returncode == 0:
            return "Planlanmış kapatma veya yeniden başlatma iptal edildi."

        return "İptal edilecek aktif bir kapatma işlemi bulamadım."

    # Chrome
    if "chrome" in command and "aç" in command:
        paths = [
            Path(os.getenv("PROGRAMFILES", "C:/Program Files"))
            / "Google/Chrome/Application/chrome.exe",
            Path(os.getenv("PROGRAMFILES(X86)", "C:/Program Files (x86)"))
            / "Google/Chrome/Application/chrome.exe",
            Path(os.getenv("LOCALAPPDATA", ""))
            / "Google/Chrome/Application/chrome.exe"
        ]

        for path in paths:
            if path.is_file():
                subprocess.Popen([str(path)])
                return "Chrome'u açıyorum efendim."

        webbrowser.open("https://www.google.com")
        return "Chrome'u bulamadım. Varsayılan tarayıcını açtım."

    # YouTube
    if "youtube" in command and "aç" in command:
        webbrowser.open("https://www.youtube.com")
        return "YouTube'u açıyorum efendim."

    # Calculator
    if "hesap makinesi" in command and "aç" in command:
        subprocess.Popen(["calc.exe"])
        return "Hesap makinesini açıyorum."

    # Explorer
    if "dosya gezgini" in command and "aç" in command:
        subprocess.Popen(["explorer.exe"])
        return "Dosya gezginini açıyorum."

    # Folders
    folders = {
        "indirilenler": Path.home() / "Downloads",
        "masaüstü": Path.home() / "Desktop",
        "belgeler": Path.home() / "Documents",
        "resimler": Path.home() / "Pictures"
    }

    for name, folder in folders.items():
        if name in command and "aç" in command:
            if folder.is_dir():
                os.startfile(str(folder))
                return f"{name.capitalize()} klasörünü açtım."
            return f"{name.capitalize()} klasörünü bulamadım."

    # Time
    if "saat kaç" in command or "saati söyle" in command:
        return f"Şu an saat {time.strftime('%H:%M')}."

    # Computer information
    if "bilgisayar bilgileri" in command or "sistem bilgileri" in command:
        return (
            f"İşletim sistemi {platform.system()} {platform.release()}. "
            f"İşlemci: {platform.processor() or 'Bilinmiyor'}. "
            f"Mantıksal çekirdek sayısı: {os.cpu_count() or 'Bilinmiyor'}."
        )

    # Volume up
    if "sesi artır" in command or "sesini artır" in command:
        for _ in range(5):
            ctypes.windll.user32.keybd_event(0xAF, 0, 0, 0)
            ctypes.windll.user32.keybd_event(0xAF, 0, 2, 0)
        return "Ses seviyesini artırdım."

    # Volume down
    if "sesi azalt" in command or "sesini azalt" in command:
        for _ in range(5):
            ctypes.windll.user32.keybd_event(0xAE, 0, 0, 0)
            ctypes.windll.user32.keybd_event(0xAE, 0, 2, 0)
        return "Ses seviyesini azalttım."

    # Mute
    if "sesi kapat" in command or "sessize al" in command:
        ctypes.windll.user32.keybd_event(0xAD, 0, 0, 0)
        ctypes.windll.user32.keybd_event(0xAD, 0, 2, 0)
        return "Sesi kapattım."

    # Unmute / volume up
    if "sesi aç" in command or "sessizden çıkar" in command:
        for _ in range(5):
            ctypes.windll.user32.keybd_event(0xAF, 0, 0, 0)
            ctypes.windll.user32.keybd_event(0xAF, 0, 2, 0)
        return "Ses seviyesini yükselttim."

    # Screenshot
    if "ekran görüntüsü al" in command or "ekran görüntüsü çek" in command:
        try:
            desktop_buffer = ctypes.create_unicode_buffer(260)

            ctypes.windll.shell32.SHGetFolderPathW(
                0, 0x10, 0, 0, desktop_buffer
            )

            desktop = Path(desktop_buffer.value)
            filename = (
                f"JARVIS_Ekran_Goruntusu_"
                f"{time.strftime('%Y%m%d_%H%M%S')}.png"
            )

            screenshot_path = desktop / filename
            pyautogui.screenshot().save(str(screenshot_path))

            return f"Ekran görüntüsünü kaydettim: {screenshot_path}"

        except Exception as error:
            return f"Ekran görüntüsü kaydedilemedi: {error}"

    # Lock computer
    if any(x in command for x in [
        "bilgisayarı kilitle",
        "bilgisayarı kilitler misin",
        "ekranı kilitle",
        "oturumu kilitle"
    ]):
        ctypes.windll.user32.LockWorkStation()
        return "Bilgisayarını kilitliyorum."

    # Shutdown
    if any(x in command for x in [
        "bilgisayarı kapat",
        "bilgisayarı tamamen kapat",
        "sistemi kapat"
    ]):
        pending_power_action = "shutdown"
        return "Bilgisayarı kapatmamı ister misin? Evet veya hayır de."

    # Restart
    if any(x in command for x in [
        "bilgisayarı yeniden başlat",
        "bilgisayarı tekrar başlat",
        "sistemi yeniden başlat"
    ]):
        pending_power_action = "restart"
        return "Bilgisayarı yeniden başlatmamı ister misin? Evet veya hayır de."

    # Sleep
    if any(x in command for x in [
        "bilgisayarı uyku moduna al",
        "uyku moduna geç",
        "bilgisayarı uyut"
    ]):
        pending_power_action = "sleep"
        return "Bilgisayarı uyku moduna almamı ister misin? Evet veya hayır de."

    # Battery
    if any(x in command for x in [
        "pilim ne kadar", "pil durumu", "pil seviyem",
        "şarj durumunu söyle", "bilgisayarın pili",
        "şarj oluyor mu", "pil yüzdesi"
    ]):
        status = ctypes.create_string_buffer(12)

        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return "Pil bilgilerini şu anda okuyamıyorum."

        ac_line = status.raw[0]
        battery_flag = status.raw[1]
        battery_percent = status.raw[2]

        if battery_percent == 255:
            return "Pil yüzdesi bilgisi alınamıyor."

        charging = (
            "Bilgisayar şu anda şarja bağlı."
            if ac_line == 1
            else "Bilgisayar şu anda pil gücüyle çalışıyor."
        )

        if battery_flag & 128:
            state = "Pil bulunamadı."
        elif battery_flag & 8:
            state = "Pil kritik seviyede."
        elif battery_flag & 4:
            state = "Pil düşük seviyede."
        else:
            state = "Pil seviyesi normal."

        return f"Pil seviyen yüzde {battery_percent}. {charging} {state}"

    # Wi-Fi status
    if any(x in command for x in [
        "wifi durumunu söyle",
        "wi-fi durumunu söyle",
        "internete bağlı mıyım",
        "wifi bağlı mı",
        "internet bağlantım var mı",
        "ağa bağlı mıyım"
    ]):
        try:
            result = subprocess.run(
                ["netsh", "wlan", "show", "interfaces"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=10
            )

            output = result.stdout.lower()

            if "state" in output or "durum" in output:
                if "connected" in output or "bağlandı" in output:
                    ssid = "Bilinmeyen ağ"

                    for line in result.stdout.splitlines():
                        if "SSID" in line and "BSSID" not in line:
                            ssid = line.split(":", 1)[-1].strip()
                            break

                    return f"Wi-Fi bağlantın aktif. Bağlı olduğun ağ: {ssid}."

                return "Şu anda bir Wi-Fi ağına bağlı değilsin."

            return "Wi-Fi bağlantı bilgilerini okuyamadım."

        except Exception:
            return "Wi-Fi durumunu kontrol ederken hata oluştu."

    # Wi-Fi settings
    if any(x in command for x in [
        "wifi ayarlarını aç",
        "wi-fi ayarlarını aç",
        "kablosuz ağ ayarlarını aç",
        "wifi ayarlarına git"
    ]):
        subprocess.Popen("start ms-settings:network-wifi", shell=True)
        return "Wi-Fi ayarlarını açıyorum."

    # Network settings
    if any(x in command for x in [
        "ağ bağlantılarını aç",
        "internet ayarlarını aç",
        "ağ ayarlarını aç"
    ]):
        subprocess.Popen("start ms-settings:network", shell=True)
        return "Ağ ayarlarını açıyorum."

    # System performance
    if any(x in command for x in [
        "sistem performansı",
        "bilgisayarın performansı",
        "sistem durumunu söyle",
        "bilgisayarın durumunu söyle",
        "ram kullanımı",
        "işlemci kullanımı",
        "cpu kullanımı",
        "ram ne kadar dolu",
        "işlemci ne kadar kullanılıyor"
    ]):
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            memory = MEMORYSTATUSEX()
            memory.dwLength = ctypes.sizeof(MEMORYSTATUSEX)

            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
                return "RAM bilgilerini okuyamadım."

            total_ram = memory.ullTotalPhys / (1024 ** 3)
            available_ram = memory.ullAvailPhys / (1024 ** 3)
            used_ram = total_ram - available_ram

            class FILETIME(ctypes.Structure):
                _fields_ = [
                    ("dwLowDateTime", ctypes.c_ulong),
                    ("dwHighDateTime", ctypes.c_ulong)
                ]

            def filetime_value(value):
                return (value.dwHighDateTime << 32) | value.dwLowDateTime

            idle1, kernel1, user1 = FILETIME(), FILETIME(), FILETIME()
            idle2, kernel2, user2 = FILETIME(), FILETIME(), FILETIME()

            get_times = ctypes.windll.kernel32.GetSystemTimes

            if not get_times(
                ctypes.byref(idle1),
                ctypes.byref(kernel1),
                ctypes.byref(user1)
            ):
                return f"RAM kullanımın yüzde {memory.dwMemoryLoad}. CPU bilgisi alınamadı."

            time.sleep(0.5)

            if not get_times(
                ctypes.byref(idle2),
                ctypes.byref(kernel2),
                ctypes.byref(user2)
            ):
                return "İşlemci bilgilerini okuyamadım."

            idle_delta = filetime_value(idle2) - filetime_value(idle1)
            kernel_delta = filetime_value(kernel2) - filetime_value(kernel1)
            user_delta = filetime_value(user2) - filetime_value(user1)

            total_delta = kernel_delta + user_delta

            cpu_percent = (
                int(100 * (total_delta - idle_delta) / total_delta)
                if total_delta > 0 else 0
            )

            return (
                f"İşlemci kullanımın yüzde {cpu_percent}. "
                f"RAM kullanımın yüzde {memory.dwMemoryLoad}. "
                f"Toplam RAM {total_ram:.1f} gigabayt. "
                f"Kullanılan RAM {used_ram:.1f} gigabayt. "
                f"Boş RAM {available_ram:.1f} gigabayt."
            )

        except Exception:
            return "Sistem performansını ölçerken bir hata oluştu."

    # Disk
    if any(x in command for x in [
        "disk durumunu söyle",
        "disk kapasitesi",
        "diskte ne kadar yer var",
        "boş disk alanı",
        "depolama durumunu söyle",
        "ne kadar depolama alanım var"
    ]):
        try:
            free_bytes = ctypes.c_ulonglong()
            total_bytes = ctypes.c_ulonglong()
            total_free_bytes = ctypes.c_ulonglong()

            success = ctypes.windll.kernel32.GetDiskFreeSpaceExW(
                "C:\\",
                ctypes.byref(free_bytes),
                ctypes.byref(total_bytes),
                ctypes.byref(total_free_bytes)
            )

            if not success:
                return "Disk bilgilerini okuyamadım."

            total_gb = total_bytes.value / (1024 ** 3)
            free_gb = total_free_bytes.value / (1024 ** 3)
            used_gb = total_gb - free_gb

            return (
                f"C sürücüsünün toplam kapasitesi {total_gb:.1f} gigabayt. "
                f"Kullanılan alan {used_gb:.1f} gigabayt. "
                f"Boş alan {free_gb:.1f} gigabayt."
            )

        except Exception:
            return "Disk bilgilerini alırken hata oluştu."

    # Internet speed
    if any(x in command for x in [
        "internet hızımı ölç",
        "internet hızını ölç",
        "internet hızım ne kadar",
        "bağlantı hızımı ölç",
        "indirme hızım ne kadar"
    ]):
        try:
            post_ui("status", "İNTERNET HIZI ÖLÇÜLÜYOR", AMBER)

            start_time = time.perf_counter()

            response = requests.get(
                "https://speed.cloudflare.com/__down?bytes=3000000",
                timeout=20
            )

            elapsed = time.perf_counter() - start_time
            response.raise_for_status()
            downloaded_bytes = len(response.content)

            if elapsed <= 0 or downloaded_bytes == 0:
                return "İnternet hızını ölçemedim."

            speed_mbps = downloaded_bytes * 8 / elapsed / 1_000_000

            return f"Yaklaşık indirme hızın saniyede {speed_mbps:.1f} megabit."

        except Exception:
            return "İnternet hızını ölçemedim. Bağlantını kontrol et."

    # Hardware summary
    if any(x in command for x in [
        "sistem özetini söyle",
        "bilgisayarın genel durumunu söyle",
        "donanım durumunu söyle"
    ]):
        try:
            free_bytes = ctypes.c_ulonglong()
            total_bytes = ctypes.c_ulonglong()
            total_free_bytes = ctypes.c_ulonglong()

            success = ctypes.windll.kernel32.GetDiskFreeSpaceExW(
                "C:\\",
                ctypes.byref(free_bytes),
                ctypes.byref(total_bytes),
                ctypes.byref(total_free_bytes)
            )

            if not success:
                return "Sistem özetini hazırlayamadım."

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            memory = MEMORYSTATUSEX()
            memory.dwLength = ctypes.sizeof(MEMORYSTATUSEX)

            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
                return "RAM bilgilerini okuyamadım."

            total_ram = memory.ullTotalPhys / (1024 ** 3)
            used_ram = total_ram - memory.ullAvailPhys / (1024 ** 3)

            total_disk = total_bytes.value / (1024 ** 3)
            free_disk = total_free_bytes.value / (1024 ** 3)

            return (
                f"Sistem özetin hazır. RAM kapasiten {total_ram:.1f} gigabayt, "
                f"kullanılan RAM {used_ram:.1f} gigabayt. "
                f"C sürücüsü {total_disk:.1f} gigabayt, "
                f"boş alanın {free_disk:.1f} gigabayt."
            )

        except Exception:
            return "Sistem özetini hazırlarken hata oluştu."

    # Open applications
    applications = {
        "discord": "discord",
        "spotify": "spotify",
        "steam": "steam",
        "vs code": "code",
        "not defteri": "notepad.exe",
        "paint": "mspaint.exe",
        "görev yöneticisi": "taskmgr.exe"
    }

    for app_name, executable in applications.items():
        if any(x in command for x in [
            f"{app_name} aç",
            f"{app_name} başlat"
        ]):
            try:
                subprocess.Popen(executable, shell=False)
                return f"{app_name} uygulamasını açıyorum."
            except Exception:
                return f"{app_name} uygulamasını açamadım."

    # Close applications
    applications_to_close = {
        "discord": "Discord.exe",
        "spotify": "Spotify.exe",
        "steam": "steam.exe",
        "vs code": "Code.exe",
        "not defteri": "notepad.exe",
        "paint": "mspaint.exe"
    }

    for app_name, process_name in applications_to_close.items():
        if any(x in command for x in [
            f"{app_name} kapat",
            f"{app_name} kapatır mısın"
        ]):
            try:
                subprocess.run(
                    ["taskkill", "/IM", process_name, "/T", "/F"],
                    capture_output=True,
                    timeout=10
                )
                return f"{app_name} uygulamasını kapatma komutunu gönderdim."
            except Exception:
                return f"{app_name} uygulamasını kapatamadım."

    # Active window
    if any(x in command for x in [
        "hangi penceredeyim",
        "aktif pencere ne",
        "hangi uygulamadayım",
        "şu an ne açık",
        "ekranda ne var"
    ]):
        try:
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            title_buffer = ctypes.create_unicode_buffer(512)

            ctypes.windll.user32.GetWindowTextW(hwnd, title_buffer, 512)
            title = title_buffer.value.strip()

            if title:
                return f"Şu anda aktif penceren: {title}."

            return "Aktif pencerenin adını okuyamadım."

        except Exception:
            return "Aktif pencere bilgisini alamadım."

    # Running applications
    if any(x in command for x in [
        "hangi uygulamalar açık",
        "açık uygulamaları söyle",
        "çalışan uygulamaları söyle",
        "arka planda neler çalışıyor"
    ]):
        try:
            result = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=10
            )

            known_apps = {
                "chrome.exe": "Google Chrome",
                "msedge.exe": "Microsoft Edge",
                "firefox.exe": "Firefox",
                "discord.exe": "Discord",
                "spotify.exe": "Spotify",
                "steam.exe": "Steam",
                "code.exe": "Visual Studio Code",
                "notepad.exe": "Not Defteri",
                "explorer.exe": "Dosya Gezgini",
                "taskmgr.exe": "Görev Yöneticisi"
            }

            running = set()

            for line in result.stdout.splitlines():
                for process, app_name in known_apps.items():
                    if process.lower() in line.lower():
                        running.add(app_name)

            if running:
                return "Açık uygulamaların: " + ", ".join(sorted(running)) + "."

            return "Tanıdığım çalışan bir uygulama bulamadım."

        except Exception:
            return "Çalışan uygulamaları listeleyemedim."

    return None


# ============================================================
# AI ENGINE
# ============================================================

def ask_ai(question):
    global conversation_history

    if not API_KEY:
        return "OpenRouter API anahtarını bulamadım. .env dosyasını kontrol et."

    with history_lock:
        conversation_history.append({
            "role": "user",
            "content": question
        })

        conversation_history = conversation_history[-10:]

        payload = {
            "model": AI_MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT}
            ] + list(conversation_history)
        }

    try:
        response = requests.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://localhost",
                "X-Title": "JARVIS Desktop"
            },
            json=payload,
            timeout=60
        )

        if response.status_code != 200:
            print(
                "OpenRouter API hatası:",
                response.status_code,
                response.text[:500]
            )
            return "Yapay zekâ servisine şu anda ulaşamıyorum. Biraz sonra tekrar deneyebiliriz."

        data = response.json()
        answer = data["choices"][0]["message"]["content"]

        if not isinstance(answer, str):
            answer = str(answer)

        answer = answer.strip()

        with history_lock:
            conversation_history.append({
                "role": "assistant",
                "content": answer
            })
            conversation_history = conversation_history[-10:]

        return answer or "Şu anda verecek bir yanıt bulamadım."

    except Exception as error:
        print("Bağlantı hatası:", error)
        return "Şu anda sana cevap veremiyorum. İnternet bağlantısını kontrol etmeliyiz."


# ============================================================
# TEXT CHAT
# ============================================================


def process_user_message(message):
    global chat_busy

    message = message.strip()

    if not message:
        return

    with chat_lock:
        if chat_busy:
            post_ui("log", "Önceki yanıtın tamamlanması bekleniyor.")
            return

        chat_busy = True

    session_id = current_chat_id

    post_ui("message", "user", message, None, True, session_id)
    post_ui("status", "YANIT HAZIRLANIYOR", AMBER)
    post_ui("log", f"Mesaj alındı: {message[:70]}")

    def worker():
        global chat_busy

        try:
            answer = handle_computer_command(message)

            if answer is None:
                answer = ask_ai(message)

            post_ui("message", "assistant", answer, None, True, session_id)

            post_ui(
                "status",
                "SELAM DEMENİ BEKLİYORUM" if system_active else "SİSTEM HAZIR",
                GREEN
            )
            post_ui("log", "Yanıt hazırlandı.")

        except Exception as error:
            post_ui(
                "message",
                "assistant",
                f"Bir hata oluştu: {error}",
                None,
                True,
                session_id
            )

        finally:
            with chat_lock:
                chat_busy = False

    threading.Thread(target=worker, daemon=True).start()



def send_text_message():
    message = message_entry.get().strip()

    if not message:
        return

    message_entry.delete(0, "end")
    process_user_message(message)


# ============================================================
# SPEECH ENGINE
# ============================================================

def audio_callback(indata, frames, time_info, status):
    global audio_level

    try:
        raw = bytes(indata)
        samples = struct.unpack("<" + "h" * (len(raw) // 2), raw)

        if samples:
            peak = sum(abs(sample) for sample in samples) / len(samples)
            audio_level = min(1.0, peak / 5000)

        audio_queue.put_nowait(raw)

    except queue.Full:
        pass
    except Exception:
        pass


def flush_audio_queue():
    while True:
        try:
            audio_queue.get_nowait()
        except queue.Empty:
            break


def speak(engine, text):
    global active_tts_engine

    active_tts_engine = engine

    post_ui("status", "JARVIS KONUŞUYOR", BLUE)
    post_ui("message", "assistant", text)

    if not JARVIS_SETTINGS.get("voice_enabled", True):
        flush_audio_queue()
        return

    try:
        volume = JARVIS_SETTINGS.get("volume", 80) / 100
        volume = max(0.0, min(1.0, volume))

        engine.setProperty("volume", volume)
        engine.say(text)
        engine.runAndWait()

    except Exception as error:
        print("Sesli yanıt hatası:", error)

    finally:
        flush_audio_queue()

active_tts_engine = None
def stop_speaking():
    global active_tts_engine

    if active_tts_engine is None:
        set_status("ŞU AN KONUŞMA YOK", MUTED)
        return

    try:
        active_tts_engine.stop()
        set_status("KONUŞMA DURDURULDU", MUTED)
        add_activity("JARVIS konuşması kullanıcı tarafından durduruldu.")

    except Exception as error:
        print("Konuşma durdurma hatası:", error)

def open_settings_window():
    window = ctk.CTkToplevel(app)
    window.title("JARVIS | Ayarlar")
    window.geometry("430x440")
    window.resizable(False, False)
    window.configure(fg_color=BG)
    window.transient(app)
    window.grab_set()

    ctk.CTkLabel(
        window,
        text="⚙  JARVIS AYARLARI",
        font=("Segoe UI", 21, "bold"),
        text_color=CYAN
    ).pack(anchor="w", padx=25, pady=(25, 5))

    ctk.CTkLabel(
        window,
        text="Sistem tercihlerini buradan yönet.",
        font=("Segoe UI", 10),
        text_color=MUTED
    ).pack(anchor="w", padx=25, pady=(0, 20))

    # SESLİ YANIT
    voice_switch = ctk.CTkSwitch(
        window,
        text="Sesli yanıtları etkinleştir",
        progress_color=BLUE,
        command=lambda: update_jarvis_setting(
            "voice_enabled",
            bool(voice_switch.get())
        )
    )
    voice_switch.pack(anchor="w", padx=25, pady=12)

    if JARVIS_SETTINGS.get("voice_enabled", True):
        voice_switch.select()
    else:
        voice_switch.deselect()

    # SES SEVİYESİ
    ctk.CTkLabel(
        window,
        text="Ses seviyesi",
        text_color=WHITE
    ).pack(anchor="w", padx=25, pady=(15, 5))

    volume_slider = ctk.CTkSlider(
        window,
        from_=0,
        to=100,
        number_of_steps=100,
        progress_color=BLUE,
        command=lambda value: update_jarvis_setting(
            "volume", int(value)
        )
    )
    volume_slider.pack(fill="x", padx=25)
    volume_slider.set(JARVIS_SETTINGS.get("volume", 80))

    # MİKROFON
    ctk.CTkLabel(
        window,
        text="Mikrofon seçimi",
        text_color=WHITE
    ).pack(anchor="w", padx=25, pady=(22, 5))

    mic_options = ["Default"]

    try:
        for index, device in enumerate(sd.query_devices()):
            if device["max_input_channels"] > 0:
                mic_options.append(f"{index}: {device['name']}")
    except Exception as error:
        print("Mikrofon listesi hatası:", error)

    current_mic = JARVIS_SETTINGS.get("microphone", "Default")

    if current_mic not in mic_options:
        current_mic = "Default"

    mic_menu = ctk.CTkOptionMenu(
        window,
        values=mic_options,
        fg_color="#12344B",
        button_color=BLUE,
        button_hover_color="#245078",
        command=lambda value: update_jarvis_setting(
            "microphone", value
        )
    )
    mic_menu.pack(fill="x", padx=25, pady=5)
    mic_menu.set(current_mic)

    ctk.CTkLabel(
        window,
        text="Mikrofon değişikliği yeniden başlatıldığında uygulanır.",
        font=("Segoe UI", 9),
        text_color=MUTED,
        wraplength=370
    ).pack(anchor="w", padx=25, pady=12)

    ctk.CTkButton(
        window,
        text="KAPAT",
        height=36,
        fg_color=BLUE,
        hover_color="#245078",
        command=window.destroy
    ).pack(fill="x", padx=25, pady=(10, 20))



def listen_loop():
    global system_active, last_wake_time, active_tts_engine

    engine = None
    com_initialized = False

    try:
        if sys.platform == "win32":
            ctypes.windll.ole32.CoInitialize(None)
            com_initialized = True

        if not API_KEY:
            raise RuntimeError(
                "OPENROUTER_API_KEY bulunamadı. .env dosyasını kontrol et."
            )

        if not MODEL_PATH.is_dir():
            raise RuntimeError(f"Vosk modeli bulunamadı: {MODEL_PATH}")

        post_ui("status", "SES MODELİ YÜKLENİYOR", AMBER)
        post_ui("log", "Türkçe ses tanıma modeli yükleniyor...")

        model = Model(str(MODEL_PATH))
        recognizer = KaldiRecognizer(model, SAMPLE_RATE)

        engine = pyttsx3.init()
        active_tts_engine = engine
        engine.setProperty("rate", 165)

        waiting_for_command = False

        post_ui("log", "JARVIS hazır. Uyandırma kelimesi: SELAM")
        post_ui("status", "SELAM DEMENİ BEKLİYORUM", GREEN)

        # MİKROFON SEÇİMİ
        selected_mic = JARVIS_SETTINGS.get("microphone", "Default")
        input_device = None

        if selected_mic != "Default":
            try:
                input_device = int(selected_mic.split(":")[0])
            except (ValueError, IndexError):
                input_device = None

        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=4000,
            dtype="int16",
            channels=1,
            device=input_device,
            callback=audio_callback
        ):
            while not stop_event.is_set():

                try:
                    audio_data = audio_queue.get(timeout=0.2)
                except queue.Empty:
                    continue

                if not recognizer.AcceptWaveform(audio_data):
                    continue

                result = json.loads(recognizer.Result())
                recognized = result.get("text", "").lower().strip()

                if not recognized:
                    continue

                if not waiting_for_command:
                    words = recognized.split()

                    if WAKE_WORD in words:
                        if time.time() - last_wake_time < 2:
                            continue

                        last_wake_time = time.time()

                        wake_index = words.index(WAKE_WORD)
                        command_text = " ".join(
                            words[wake_index + 1:]
                        ).strip()

                        post_ui("log", "Uyandırma kelimesi algılandı.")
                        post_ui("status", "JARVIS AKTİF", GREEN)

                        if not command_text:
                            waiting_for_command = True
                            speak(engine, "Efendim?")
                            recognizer.Reset()
                            continue

                        recognized = command_text

                    else:
                        continue

                post_ui("message", "user", recognized)
                post_ui("log", f"Sesli komut: {recognized}")
                post_ui("status", "YANIT HAZIRLANIYOR", AMBER)

                answer = handle_computer_command(recognized)

                if answer is not None:
                    post_ui(
                        "log",
                        f"Bilgisayar komutu çalıştırıldı: {recognized}"
                    )
                else:
                    answer = ask_ai(recognized)

                if stop_event.is_set():
                    break

                speak(engine, answer)

                waiting_for_command = pending_power_action is not None
                recognizer.Reset()

                if waiting_for_command:
                    post_ui("status", "ONAY BEKLENİYOR", AMBER)
                else:
                    post_ui("status", "SELAM DEMENİ BEKLİYORUM", GREEN)

    except sd.PortAudioError as error:
        post_ui("status", "MİKROFON HATASI", RED)
        post_ui(
            "log",
            f"Mikrofon açılamadı. Bağlantıyı ve izinleri kontrol et: {error}"
        )
        print("JARVIS mikrofon hatası:", error)

    except Exception as error:
        post_ui("status", "SİSTEM HATASI", RED)
        post_ui("log", f"HATA: {error}")
        print("JARVIS hata:", error)

    finally:
        if engine:
            try:
                engine.stop()
            except Exception:
                pass

        active_tts_engine = None

        if com_initialized:
            try:
                ctypes.windll.ole32.CoUninitialize()
            except Exception:
                pass

        system_active = False

        if not app_closing:
            post_ui("system")
            post_ui("status", "SİSTEM DURDURULDU", MUTED)



# ============================================================
# SYSTEM CONTROLS
# ============================================================

def update_system_button():
    if system_active:
        start_button.configure(
            text="SİSTEMİ DURDUR",
            fg_color="#7F1D1D",
            hover_color="#991B1B"
        )

        mic_state.configure(
            text="●  MİKROFON AKTİF",
            text_color=GREEN
        )

        sidebar_status.configure(
            text="ÇEVRİM İÇİ",
            text_color=GREEN
        )

        core_state.configure(
            text="SYSTEM ACTIVE",
            text_color=GREEN
        )

    else:
        start_button.configure(
            text="JARVIS'İ BAŞLAT",
            fg_color=BLUE_DARK,
            hover_color="#0876A8"
        )

        mic_state.configure(
            text="●  MİKROFON BEKLEMEDE",
            text_color=MUTED
        )

        sidebar_status.configure(
            text="BEKLEMEDE",
            text_color=MUTED
        )

        core_state.configure(
            text="STANDBY MODE",
            text_color=MUTED
        )


def toggle_system():
    global system_active, listener_thread

    if not system_active:

        if listener_thread is not None and listener_thread.is_alive():
            set_status("SİSTEM DURDURULUYOR", MUTED)
            return

        if not API_KEY:
            set_status("API ANAHTARI BULUNAMADI", RED)
            add_activity(".env dosyasında OPENROUTER_API_KEY tanımlı değil.")
            return

        if not MODEL_PATH.is_dir():
            set_status("SES MODELİ BULUNAMADI", RED)
            add_activity("'model' klasörü kaynak dizininde bulunamadı.")
            return

        flush_audio_queue()
        stop_event.clear()

        system_active = True
        update_system_button()

        set_status("SİSTEM BAŞLATILIYOR", BLUE)
        add_activity("JARVIS başlatılıyor...")

        listener_thread = threading.Thread(
            target=listen_loop,
            daemon=True
        )
        listener_thread.start()

    else:
        system_active = False
        stop_event.set()

        update_system_button()
        set_status("SİSTEM DURDURULUYOR", MUTED)
        add_activity("Sistem durduruluyor...")




# ============================================================
# J.A.R.V.I.S — BLUE INTELLIGENCE CONTROL CENTER
# ============================================================

import psutil

# -------------------- THEME --------------------

BG = "#050B14"
PANEL = "#0A1422"
PANEL_LIGHT = "#102338"
BORDER = "#1B3C59"

BLUE = "#168DFF"
CYAN = "#55C8FF"
WHITE = "#EAF6FF"
MUTED = "#7893AA"
GREEN = "#36D9A0"
RED = "#F06478"

ACCENT = BLUE
ACCENT_LIGHT = CYAN

app.configure(fg_color=BG)

# -------------------- MAIN LAYOUT --------------------

main_layout = ctk.CTkFrame(app, fg_color=BG, corner_radius=0)
main_layout.place(x=0, y=0, relwidth=1, relheight=1)

main_layout.grid_columnconfigure(0, weight=0, minsize=215)
main_layout.grid_columnconfigure(1, weight=1)
main_layout.grid_columnconfigure(2, weight=0, minsize=300)

main_layout.grid_rowconfigure(0, weight=0)
main_layout.grid_rowconfigure(1, weight=1)
main_layout.grid_rowconfigure(2, weight=0)


# ============================================================
# J.A.R.V.I.S — PREMIUM TOP HEADER
# ============================================================

topbar = ctk.CTkFrame(
    main_layout,
    height=82,
    fg_color="#0A1727",
    corner_radius=16,
    border_width=1,
    border_color="#1B4263"
)

topbar.grid(
    row=0,
    column=0,
    columnspan=3,
    sticky="ew",
    padx=20,
    pady=(15, 12)
)

topbar.grid_propagate(False)
topbar.grid_columnconfigure(0, weight=1)
topbar.grid_columnconfigure(1, weight=0)

# ------------------------------------------------------------
# SOL: MARKA ALANI
# ------------------------------------------------------------

brand = ctk.CTkFrame(
    topbar,
    fg_color="transparent"
)
brand.pack(side="left", padx=24, pady=12)

brand_title = ctk.CTkLabel(
    brand,
    text="J.A.R.V.I.S",
    font=("Segoe UI", 25, "bold"),
    text_color="#55C8FF"
)
brand_title.pack(anchor="w")

brand_subtitle = ctk.CTkLabel(
    brand,
    text="PERSONAL INTELLIGENCE SYSTEM",
    font=("Segoe UI", 9, "bold"),
    text_color="#7893AA"
)
brand_subtitle.pack(anchor="w", pady=(1, 0))


# ------------------------------------------------------------
# SAĞ: SAAT VE SİSTEM DURUMU
# ------------------------------------------------------------

header_right = ctk.CTkFrame(
    topbar,
    fg_color="transparent"
)
header_right.pack(side="right", padx=24, pady=12)

# Sistem durumu
status_wrap = ctk.CTkFrame(
    header_right,
    fg_color="#102B40",
    corner_radius=20,
    border_width=1,
    border_color="#20577A"
)
status_wrap.pack(side="right", padx=(15, 0), ipady=3)

status_dot = ctk.CTkLabel(
    status_wrap,
    text="●",
    text_color=GREEN,
    font=("Segoe UI", 11)
)
status_dot.pack(side="left", padx=(12, 6), pady=5)

status_text = ctk.CTkLabel(
    status_wrap,
    text="SİSTEM HAZIR",
    text_color=GREEN,
    font=("Segoe UI", 9, "bold")
)
status_text.pack(side="left", padx=(0, 12), pady=5)

# Saat alanı
clock_wrap = ctk.CTkFrame(
    header_right,
    fg_color="#101F31",
    corner_radius=10,
    border_width=1,
    border_color="#1B3C59"
)
clock_wrap.pack(side="right", ipady=5, ipadx=12)

clock_label = ctk.CTkLabel(
    clock_wrap,
    text=time.strftime("%H:%M:%S"),
    font=("Consolas", 20, "bold"),
    text_color="#EAF6FF"
)
clock_label.pack(padx=5, pady=3)


# ------------------------------------------------------------
# CANLI SAAT
# ------------------------------------------------------------

def update_clock():
    if app_closing:
        return

    clock_label.configure(
        text=time.strftime("%H:%M:%S")
    )

    app.after(1000, update_clock)


update_clock()

# ============================================================
# LEFT SIDEBAR — JARVIS
# ============================================================
def open_settings():
    settings_window = ctk.CTkToplevel(app)
    settings_window.title("JARVIS | Ayarlar")
    settings_window.geometry("520x570")
    settings_window.resizable(False, False)
    settings_window.configure(fg_color=BG)
    settings_window.transient(app)

    ctk.CTkLabel(
        settings_window,
        text="⚙  JARVIS AYARLARI",
        font=("Segoe UI", 21, "bold"),
        text_color=CYAN
    ).pack(anchor="w", padx=25, pady=(25, 5))

    ctk.CTkLabel(
        settings_window,
        text="Sistem tercihlerini buradan yönetebilirsin.",
        font=("Segoe UI", 10),
        text_color=MUTED
    ).pack(anchor="w", padx=25, pady=(0, 20))


    # STARTUP SETTINGS
    startup_card = ctk.CTkFrame(
        settings_window,
        fg_color="#0E2032",
        corner_radius=12
    )
    startup_card.pack(fill="x", padx=20, pady=8)

    ctk.CTkLabel(
        startup_card,
        text="BAŞLANGIÇ AYARLARI",
        text_color=CYAN,
        font=("Segoe UI", 12, "bold")
    ).pack(anchor="w", padx=15, pady=(15, 10))

    startup_var = ctk.BooleanVar(
        value=JARVIS_SETTINGS.get("startup_enabled", False)
    )

    def change_startup():
        enabled = startup_var.get()

        try:
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_SET_VALUE
            )

            if enabled:
                winreg.SetValueEx(
                    key,
                    "JARVIS",
                    0,
                    winreg.REG_SZ,
                    f'"{sys.executable}"'
                )
            else:
                try:
                    winreg.DeleteValue(key, "JARVIS")
                except FileNotFoundError:
                    pass

            winreg.CloseKey(key)
            update_jarvis_setting("startup_enabled", enabled)

        except Exception as error:
            startup_var.set(not enabled)
            print("Başlangıç ayarı hatası:", error)
            messagebox.showerror(
                "JARVIS",
                f"Başlangıç ayarı değiştirilemedi:\n{error}"
            )

    ctk.CTkSwitch(
        startup_card,
        text="Windows açıldığında JARVIS başlatılsın",
        variable=startup_var,
        command=change_startup,
        progress_color=BLUE
    ).pack(anchor="w", padx=15, pady=(5, 18))

    ctk.CTkLabel(
        settings_window,
        text="J.A.R.V.I.S  |  PERSONAL AI SYSTEM",
        font=("Consolas", 9),
        text_color=MUTED
    ).pack(side="bottom", pady=18)


# ============================================================
# JARVIS MODERN SOL PANEL
# ============================================================
# ============================================================
# YETENEKLERİM POPUP
# ============================================================

capabilities_popup = None

def show_capabilities():
    global capabilities_popup

    if capabilities_popup is not None:
        try:
            if capabilities_popup.winfo_exists():
                capabilities_popup.destroy()
                capabilities_popup = None
                return
        except Exception:
            capabilities_popup = None

    popup = ctk.CTkFrame(
        app,
        fg_color=PANEL,
        corner_radius=14,
        border_width=1,
        border_color=BLUE
    )
    capabilities_popup = popup

    popup.place(
        relx=0.5,
        rely=0.5,
        anchor="center",
        relwidth=0.48,
        relheight=0.72
    )
    popup.lift()

    def close_popup(event=None):
        global capabilities_popup
        if capabilities_popup is not None:
            capabilities_popup.destroy()
            capabilities_popup = None

    header = ctk.CTkFrame(popup, fg_color="transparent")
    header.pack(fill="x", padx=18, pady=(15, 8))

    ctk.CTkLabel(
        header,
        text="JARVIS'in gerçekleştirebildiği işlemler",
        font=("Segoe UI", 16, "bold"),
        text_color=CYAN
    ).pack(side="left")

    ctk.CTkButton(
        header,
        text="✕",
        width=32,
        height=32,
        fg_color=PANEL_LIGHT,
        hover_color="#263D55",
        text_color=WHITE,
        command=close_popup
    ).pack(side="right")

    content = ctk.CTkScrollableFrame(
        popup,
        fg_color="transparent",
        corner_radius=0
    )
    content.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    capabilities = [
        ("📸", "Ekran Görüntüsü", "Bilgisayar ekranının görüntüsünü alır."),
        ("🖥", "Uygulama Yönetimi", "Desteklenen uygulamaları açar ve kapatır."),
        ("⏻", "Bilgisayar Kontrolü", "Bilgisayarı kapatır, yeniden başlatır ve uyku moduna alır."),
        ("🔊", "Ses Kontrolü", "Sesi artırır, azaltır ve sessize alır."),
        ("🔋", "Batarya Bilgisi", "Batarya seviyesini ve şarj durumunu gösterir."),
        ("📊", "Sistem Bilgileri", "CPU, RAM ve disk kullanımını kontrol eder."),
        ("🌐", "İnternet ve Wi-Fi", "Ağ bağlantısını ve internet hızını kontrol eder."),
        ("🎙", "Sesli Asistan", "Sesli komutları dinler ve sesli yanıt verir."),
        ("🤖", "Yapay Zekâ", "Sorularını yanıtlar ve seninle sohbet eder."),
        ("🔒", "Güvenlik", "Bilgisayarı kilitler.")
    ]

    for symbol, title, description in capabilities:
        card = ctk.CTkFrame(content, fg_color="#0D2032", corner_radius=9)
        card.pack(fill="x", pady=4)

        ctk.CTkLabel(
            card,
            text=symbol,
            font=("Segoe UI", 19),
            width=42,
            text_color=CYAN
        ).pack(side="left", padx=8, pady=10)

        info = ctk.CTkFrame(card, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True, padx=5, pady=8)

        ctk.CTkLabel(
            info,
            text=title,
            font=("Segoe UI", 10, "bold"),
            text_color=WHITE
        ).pack(anchor="w")

        ctk.CTkLabel(
            info,
            text=description,
            font=("Segoe UI", 9),
            text_color=MUTED,
            wraplength=350,
            justify="left"
        ).pack(anchor="w", pady=(3, 0))


# ============================================================
# YAMA NOTLARI POPUP
# ============================================================

changelog_popup = None

def show_changelog():
    global changelog_popup

    if changelog_popup is not None:
        try:
            if changelog_popup.winfo_exists():
                changelog_popup.destroy()
                changelog_popup = None
                return
        except Exception:
            changelog_popup = None

    popup = ctk.CTkFrame(
        app,
        fg_color=PANEL,
        corner_radius=14,
        border_width=1,
        border_color=BLUE
    )
    changelog_popup = popup

    popup.place(
        relx=0.5,
        rely=0.5,
        anchor="center",
        relwidth=0.48,
        relheight=0.72
    )
    popup.lift()

    def close_changelog(event=None):
        global changelog_popup
        if changelog_popup is not None:
            changelog_popup.destroy()
            changelog_popup = None

    header = ctk.CTkFrame(popup, fg_color="transparent")
    header.pack(fill="x", padx=18, pady=(15, 8))

    ctk.CTkLabel(
        header,
        text="JARVIS Yama Notları",
        font=("Segoe UI", 16, "bold"),
        text_color=CYAN
    ).pack(side="left")

    ctk.CTkButton(
        header,
        text="✕",
        width=32,
        height=32,
        fg_color=PANEL_LIGHT,
        hover_color="#263D55",
        text_color=WHITE,
        command=close_changelog
    ).pack(side="right")

    content = ctk.CTkScrollableFrame(
        popup,
        fg_color="transparent",
        corner_radius=0
    )
    content.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    changelog = [
        ("🚀", "Yeni Özellikler", [
            "Otomatik güncelleme sistemi eklendi.",
            "Sistem bilgileri paneli geliştirildi.",
            "Sesli asistan sistemi geliştirildi."
        ]),
        ("⚡", "İyileştirmeler", [
            "Arayüz animasyonları iyileştirildi.",
            "Yapay zekâ yanıt sistemi geliştirildi.",
            "Uygulama performansı artırıldı."
        ]),
        ("🛠", "Hata Düzeltmeleri", [
            "Arayüz yerleşim sorunları giderildi.",
            "Sesli komut hataları düzeltildi.",
            "Güncelleme kararlılığı artırıldı."
        ])
    ]

    for symbol, title, items in changelog:
        card = ctk.CTkFrame(content, fg_color="#0D2032", corner_radius=9)
        card.pack(fill="x", pady=5)

        ctk.CTkLabel(
            card,
            text=f"{symbol}  {title}",
            font=("Segoe UI", 12, "bold"),
            text_color=CYAN
        ).pack(anchor="w", padx=12, pady=(12, 7))

        for item in items:
            ctk.CTkLabel(
                card,
                text=f"•  {item}",
                font=("Segoe UI", 10),
                text_color=WHITE,
                wraplength=390,
                justify="left"
            ).pack(anchor="w", padx=15, pady=3)

    ctk.CTkLabel(
        content,
        text=f"JARVIS Desktop • v{APP_VERSION}",
        font=("Segoe UI", 9),
        text_color=MUTED
    ).pack(pady=12)
sidebar = ctk.CTkFrame(
    main_layout,
    fg_color="#0A1522",
    corner_radius=0,
    width=230
)
sidebar.grid(row=1, column=0, sticky="nsew")
sidebar.grid_propagate(False)


# SABİT FOOTER

footer = ctk.CTkFrame(
    sidebar,
    fg_color="#07111D",
    corner_radius=0,
    height=42
)
footer.pack(side="bottom", fill="x")
footer.pack_propagate(False)

ctk.CTkFrame(
    footer,
    height=1,
    fg_color=BORDER
).pack(fill="x")

ctk.CTkLabel(
    footer,
    text=f"J.A.R.V.I.S  |  VERSION {APP_VERSION}",
    font=("Consolas", 8, "bold"),
    text_color=MUTED
).pack(expand=True)


# KAYDIRILABİLİR MENÜ

sidebar_content = ctk.CTkScrollableFrame(
    sidebar,
    fg_color="transparent",
    corner_radius=0,
    scrollbar_button_color="#245078",
    scrollbar_button_hover_color=BLUE
)
sidebar_content.pack(fill="both", expand=True, padx=0, pady=5)




# SİSTEM DURUMU

ctk.CTkLabel(
    sidebar_content,
    text="SİSTEM KONTROLÜ",
    font=("Consolas", 9, "bold"),
    text_color=MUTED
).pack(anchor="w", padx=17, pady=(3, 7))

status_card = ctk.CTkFrame(
    sidebar_content,
    fg_color="#0D2032",
    corner_radius=9,
    border_width=1,
    border_color=BORDER
)
status_card.pack(fill="x", padx=12, pady=(0, 7))

sidebar_status = ctk.CTkLabel(
    status_card,
    text="●  BEKLEMEDE",
    font=("Segoe UI", 11, "bold"),
    text_color=MUTED
)
sidebar_status.pack(anchor="w", padx=12, pady=10)


# BAŞLAT

start_button = ctk.CTkButton(
    sidebar_content,
    text="▶  JARVIS'İ BAŞLAT",
    height=42,
    corner_radius=9,
    fg_color=BLUE,
    hover_color="#0872D4",
    text_color=WHITE,
    font=("Segoe UI", 11, "bold"),
    command=toggle_system
)
start_button.pack(fill="x", padx=12, pady=(0, 7))


# MODÜLLER

ctk.CTkFrame(
    sidebar_content,
    height=1,
    fg_color=BORDER
).pack(fill="x", padx=13, pady=12)

ctk.CTkLabel(
    sidebar_content,
    text="SİSTEM MODÜLLERİ",
    font=("Consolas", 9, "bold"),
    text_color=MUTED
).pack(anchor="w", padx=17, pady=(0, 7))

module_status_labels = {}

module_items = [
    ("◉", "Ses Tanıma", "BEKLEMEDE"),
    ("◇", "Yapay Zekâ", "KONTROL EDİLİYOR"),
    ("⌘", "Bilgisayar Kontrolü", "HAZIR"),
    ("◎", "Ses Motoru", "BEKLEMEDE"),
    ("↻", "Otomatik Güncelleme", "EXE MODUNDA"),
]

for symbol, name, initial_status in module_items:
    item = ctk.CTkFrame(
        sidebar_content,
        fg_color="#0D1A29",
        corner_radius=8,
        height=43
    )
    item.pack(fill="x", padx=12, pady=2)
    item.pack_propagate(False)

    ctk.CTkLabel(
        item,
        text=symbol,
        font=("Segoe UI", 16),
        text_color=CYAN,
        width=30
    ).pack(side="left", padx=(6, 2))

    info = ctk.CTkFrame(
        item,
        fg_color="transparent"
    )
    info.pack(side="left", fill="both", expand=True)

    ctk.CTkLabel(
        info,
        text=name,
        font=("Segoe UI", 9, "bold"),
        text_color=WHITE
    ).pack(anchor="w", pady=(4, 0))

    status_label = ctk.CTkLabel(
        info,
        text=initial_status,
        font=("Consolas", 7),
        text_color=MUTED
    )
    status_label.pack(anchor="w", pady=(0, 3))

    module_status_labels[name] = status_label


# HIZLI İŞLEMLER

ctk.CTkFrame(
    sidebar_content,
    height=1,
    fg_color=BORDER
).pack(fill="x", padx=13, pady=12)

ctk.CTkLabel(
    sidebar_content,
    text="HIZLI İŞLEMLER",
    font=("Consolas", 9, "bold"),
    text_color=MUTED
).pack(anchor="w", padx=17, pady=(0, 7))


ctk.CTkButton(
    sidebar_content,
    text="   Sohbeti Temizle",
    height=36,
    corner_radius=7,
    fg_color=PANEL_LIGHT,
    hover_color="#1B3C59",
    text_color=WHITE,
    font=("Segoe UI", 10),
    anchor="w",
    command=clear_chat
).pack(fill="x", padx=12, pady=3)
ctk.CTkButton(
    sidebar_content,
    text="   Yeteneklerim",
    height=36,
    corner_radius=7,
    fg_color=PANEL_LIGHT,
    hover_color="#1B3C59",
    text_color=WHITE,
    font=("Segoe UI", 10),
    anchor="w",
    command=show_capabilities
).pack(fill="x", padx=12, pady=3)
ctk.CTkButton(
    sidebar_content,
    text="Yama Notları",
    height=36,
    corner_radius=7,
    fg_color=PANEL_LIGHT,
    hover_color="#1B3C59",
    text_color=WHITE,
    font=("Segoe UI", 10),
    anchor="w",
    command=show_changelog
).pack(fill="x", padx=12, pady=3)



# AYARLAR

ctk.CTkFrame(
    sidebar_content,
    height=1,
    fg_color=BORDER
).pack(fill="x", padx=13, pady=12)

settings_button = ctk.CTkButton(
    sidebar_content,
    text="⚙  AYARLAR",
    height=40,
    corner_radius=8,
    fg_color="#12344B",
    hover_color="#205477",
    text_color=CYAN,
    font=("Segoe UI", 10, "bold"),
    anchor="w",
    command=open_settings
)
settings_button.pack(fill="x", padx=12, pady=3)


# KONUŞMAYI DURDUR

ctk.CTkButton(
    sidebar_content,
    text="■  KONUŞMAYI DURDUR",
    height=38,
    corner_radius=8,
    fg_color="#48212B",
    hover_color="#762D3B",
    text_color=WHITE,
    font=("Segoe UI", 9, "bold"),
    anchor="w",
    command=stop_speaking
).pack(fill="x", padx=12, pady=(3, 12))


# -------------------- CENTER CONTENT --------------------
center = ctk.CTkFrame(
    main_layout,
    fg_color=BG,
    corner_radius=0
)

center.grid(
    row=1,
    column=1,
    sticky="nsew",
    padx=14,
    pady=12
)

center.grid_columnconfigure(0, weight=1)
center.grid_rowconfigure(0, weight=5)
center.grid_rowconfigure(1, weight=4)

# -------------------- NEURAL CORE PANEL --------------------

reactor_panel = ctk.CTkFrame(
    center,
    fg_color=PANEL,
    corner_radius=13,
    border_width=1,
    border_color=BORDER
)
reactor_panel.grid(row=0, column=0, sticky="nsew", pady=(0, 10))

reactor_panel.grid_columnconfigure(0, weight=1)
reactor_panel.grid_rowconfigure(1, weight=1)

reactor_header = ctk.CTkFrame(
    reactor_panel,
    fg_color="transparent"
)
reactor_header.grid(
    row=0,
    column=0,
    sticky="ew",
    padx=20,
    pady=12
)

ctk.CTkLabel(
    reactor_header,
    text="JARVIS ÇEKİRDEĞİ",
    font=("Consolas", 10, "bold"),
    text_color=CYAN
).pack(side="left")

core_state = ctk.CTkLabel(
    reactor_header,
    text="BEKLEMEDE",
    font=("Consolas", 9),
    text_color=MUTED
)
core_state.pack(side="right")

core_canvas = tk.Canvas(
    reactor_panel,
    bg=PANEL,
    highlightthickness=0,
    bd=0
)
core_canvas.grid(
    row=1,
    column=0,
    sticky="nsew",
    padx=8,
    pady=(0, 8)
)


# -------------------- CHAT HISTORY --------------------

chat_container = ctk.CTkFrame(
    center,
    fg_color=PANEL,
    corner_radius=13,
    border_width=1,
    border_color=BORDER
)
chat_container.grid(row=1, column=0, sticky="nsew")

chat_container.grid_columnconfigure(0, weight=0)
chat_container.grid_columnconfigure(1, weight=1)
chat_container.grid_rowconfigure(1, weight=1)

chat_header = ctk.CTkFrame(
    chat_container,
    fg_color="transparent"
)
chat_header.grid(
    row=0,
    column=0,
    sticky="ew",
    padx=18,
    pady=10
)

ctk.CTkLabel(
    chat_header,
    text="SOHBET GEÇMİŞİ",
    font=("Consolas", 10, "bold"),
    text_color=CYAN
).pack(side="left")

ctk.CTkLabel(
    chat_header,
    text="CANLI SOHBET",
    font=("Consolas", 8),
    text_color=MUTED
).pack(side="right")
# CHAT HISTORY PANEL

chat_history_panel = ctk.CTkFrame(
    chat_container,
    fg_color="#0E2032",
    corner_radius=12,
    border_width=1,
    border_color=BORDER,
    width=210
)
chat_history_panel.grid(
    row=1,
    column=0,
    sticky="nsw",
    padx=(10, 5),
    pady=(0, 8)
)
chat_history_panel.grid_propagate(False)

ctk.CTkLabel(
    chat_history_panel,
    text="SOHBET GEÇMİŞİ",
    font=("Segoe UI", 11, "bold"),
    text_color=CYAN
).pack(anchor="w", padx=12, pady=(14, 10))

ctk.CTkButton(
    chat_history_panel,
    text="+ YENİ SOHBET",
    height=34,
    fg_color=BLUE,
    hover_color="#1769A6",
    font=("Segoe UI", 10, "bold"),
    command=lambda: start_new_chat()
).pack(fill="x", padx=9, pady=(0, 10))

chat_history_list = ctk.CTkScrollableFrame(
    chat_history_panel,
    fg_color="transparent"
)
chat_history_list.pack(
    fill="both",
    expand=True,
    padx=5,
    pady=(0, 8)
)

# CHAT AREA

chat_area = ctk.CTkScrollableFrame(
    chat_container,
    fg_color="transparent",
    corner_radius=0
)
chat_area.grid(
    row=1,
    column=1,
    sticky="nsew",
    padx=(5, 10),
    pady=(0, 8)
)

# -------------------- RIGHT SYSTEM PANEL --------------------


right_panel = ctk.CTkFrame(
    main_layout,
    fg_color=PANEL,
    corner_radius=0,
    width=330
)
right_panel.grid(row=1, column=2, sticky="nsew")
right_panel.grid_propagate(False)

# BATTERY

battery_card = ctk.CTkFrame(
    right_panel,
    fg_color="#0E2032",
    corner_radius=11,
    border_width=1,
    border_color=BORDER
)
battery_card.pack(fill="x", padx=12, pady=(0, 9))

battery_label = ctk.CTkLabel(
    battery_card,
    text="🔋  BATARYA DURUMU",
    font=("Segoe UI", 11, "bold"),
    text_color=CYAN
)
battery_label.pack(anchor="w", padx=13, pady=(9, 3))

battery_detail = ctk.CTkLabel(
    battery_card,
    text="Bilgi alınıyor",
    font=("Segoe UI", 9),
    text_color=WHITE
)
battery_detail.pack(anchor="w", padx=13, pady=(0, 5))

battery_bar = ctk.CTkProgressBar(
    battery_card,
    height=6,
    corner_radius=5,
    progress_color=BLUE,
    fg_color="#20384D"
)
battery_bar.pack(fill="x", padx=13, pady=(0, 10))
battery_bar.set(0)


# SYSTEM PERFORMANCE

system_card = ctk.CTkFrame(
    right_panel,
    fg_color="#0E2032",
    corner_radius=11,
    border_width=1,
    border_color=BORDER
)
system_card.pack(fill="x", padx=12, pady=(0, 9))

ctk.CTkLabel(
    system_card,
    text="SİSTEM PERFORMANSI",
    font=("Segoe UI", 11, "bold"),
    text_color=CYAN
).pack(anchor="w", padx=13, pady=(9, 6))


# CPU

cpu_label = ctk.CTkLabel(
    system_card,
    text="CPU: %0",
    font=("Segoe UI", 9),
    text_color=WHITE
)
cpu_label.pack(anchor="w", padx=13)

cpu_bar = ctk.CTkProgressBar(
    system_card,
    height=5,
    progress_color=BLUE,
    fg_color="#20384D"
)
cpu_bar.pack(fill="x", padx=13, pady=(2, 5))
cpu_bar.set(0)


# RAM

ram_label = ctk.CTkLabel(
    system_card,
    text="RAM: %0",
    font=("Segoe UI", 9),
    text_color=WHITE
)
ram_label.pack(anchor="w", padx=13)

ram_bar = ctk.CTkProgressBar(
    system_card,
    height=5,
    progress_color=CYAN,
    fg_color="#20384D"
)
ram_bar.pack(fill="x", padx=13, pady=(2, 5))
ram_bar.set(0)


# DISK

disk_label = ctk.CTkLabel(
    system_card,
    text="DİSK: %0",
    font=("Segoe UI", 9),
    text_color=WHITE
)
disk_label.pack(anchor="w", padx=13, pady=(0, 5))


# SYSTEM DETAILS

system_details = ctk.CTkLabel(
    system_card,
    text="İnternet: Kontrol ediliyor\nÇalışma süresi: Hesaplanıyor",
    font=("Segoe UI", 8),
    text_color=MUTED,
    justify="left"
)
system_details.pack(anchor="w", padx=13, pady=(0, 9))



# ACTIVITY LOG HEADER

activity_header = ctk.CTkFrame(
    right_panel,
    fg_color="transparent"
)
activity_header.pack(
    fill="x",
    padx=15,
    pady=(3, 6)
)

activity_title_frame = ctk.CTkFrame(
    activity_header,
    fg_color="transparent"
)
activity_title_frame.pack(side="left")

ctk.CTkLabel(
    activity_title_frame,
    text="CANLI İŞLEM GEÇMİŞİ",
    font=("Segoe UI", 11, "bold"),
    text_color=CYAN
).pack(anchor="w")

activity_live = ctk.CTkLabel(
    activity_header,
    text="● CANLI",
    font=("Consolas", 9, "bold"),
    text_color="#36D399"
)
activity_live.pack(side="right", padx=3)


# ACTIVITY LOG CONTAINER

activity_container = ctk.CTkFrame(
    right_panel,
    fg_color="#07111D",
    corner_radius=11,
    border_width=1,
    border_color=BORDER
)
activity_container.pack(
    fill="both",
    expand=True,
    padx=12,
    pady=(0, 12)
)

activity_box = ctk.CTkTextbox(
    activity_container,
    fg_color="transparent",
    border_width=0,
    corner_radius=9,
    font=("Segoe UI", 10),
    text_color="#DCE8F5",
    wrap="word",
    activate_scrollbars=True,
    scrollbar_button_color="#24527A",
    scrollbar_button_hover_color=BLUE
)
activity_box.pack(
    fill="both",
    expand=True,
    padx=7,
    pady=7
)

activity_box.configure(state="disabled")



# -------------------- MESSAGE INPUT --------------------

bottom = ctk.CTkFrame(
    main_layout,
    fg_color=PANEL,
    height=78,
    corner_radius=0
)
bottom.grid(
    row=2,
    column=0,
    columnspan=3,
    sticky="ew"
)
bottom.grid_propagate(False)
bottom.grid_columnconfigure(1, weight=1)

mic_state = ctk.CTkLabel(
    bottom,
    text="●  MİKROFON BEKLEMEDE",
    font=("Consolas", 9, "bold"),
    text_color=MUTED
)
mic_state.grid(row=0, column=0, padx=22)

message_entry = ctk.CTkEntry(
    bottom,
    height=44,
    fg_color="#071522",
    border_color=BORDER,
    border_width=1,
    corner_radius=9,
    text_color=WHITE,
    placeholder_text="JARVIS'e bir komut ver...",
    placeholder_text_color=MUTED,
    font=("Segoe UI", 11)
)
message_entry.grid(
    row=0,
    column=1,
    sticky="ew",
    padx=10,
    pady=15
)

message_entry.bind(
    "<Return>",
    lambda event: send_text_message()
)

send_button = ctk.CTkButton(
    bottom,
    text="GÖNDER  ➤",
    width=115,
    height=43,
    corner_radius=9,
    fg_color=BLUE,
    hover_color="#0872D4",
    text_color=WHITE,
    font=("Segoe UI", 10, "bold"),
    command=send_text_message
)
send_button.grid(row=0, column=2, padx=(5, 22))


# ============================================================
# UI FUNCTIONS
# ============================================================

def set_status(text, color=BLUE):
    status_text.configure(text=text, text_color=color)
    status_dot.configure(text_color=color)



def add_activity(message):
    if app_closing:
        return

    timestamp = time.strftime("%H:%M:%S")

    activity_box.configure(state="normal")

    activity_box.insert(
        "end",
        f"●  {timestamp}\n"
    )

    activity_box.insert(
        "end",
        f"   {message}\n\n"
    )

    activity_box.see("end")
    activity_box.configure(state="disabled")



def add_message(role, message, timestamp=None, save=True, chat_id=None):
    if app_closing:
        return

    timestamp = timestamp or time.strftime("%H:%M")

    role_text = str(role).lower()
    is_user = any(
        word in role_text
        for word in ("user", "sen", "kullanıcı")
    )

    bubble = ctk.CTkFrame(
        chat_area,
        fg_color="#102B43" if is_user else "#10251F",
        corner_radius=10,
        border_width=1,
        border_color=BLUE if is_user else "#237B5C"
    )

    bubble.pack(
        anchor="e" if is_user else "w",
        padx=7,
        pady=5
    )

    ctk.CTkLabel(
        bubble,
        text=f"{'SEN' if is_user else 'J.A.R.V.I.S'}  •  {timestamp}",
        text_color=CYAN if is_user else GREEN,
        font=("Segoe UI", 8, "bold")
    ).pack(anchor="w", padx=10, pady=(7, 2))

    ctk.CTkLabel(
        bubble,
        text=str(message),
        text_color=WHITE,
        font=("Segoe UI", 10),
        justify="left",
        wraplength=500
    ).pack(anchor="w", padx=10, pady=(2, 8))

    if save:
        save_chat_message(role, message, timestamp, chat_id)

    chat_area.after(
        100,
        lambda: chat_area._parent_canvas.yview_moveto(1.0)
    )


def clear_chat():
    global conversation_history

    with history_lock:
        conversation_history = []

    for widget in chat_area.winfo_children():
        widget.destroy()

    add_activity("Sohbet geçmişi temizlendi.")

# ============================================================
# CHAT HISTORY STORAGE
# ============================================================

import uuid

CHAT_HISTORY_FILE = BASE_DIR / "chat_history.json"
# ============================================================
# JARVIS SETTINGS
# ============================================================

JARVIS_SETTINGS_FILE = BASE_DIR / "jarvis_settings.json"

DEFAULT_JARVIS_SETTINGS = {
    "voice_enabled": True,
    "microphone": "Default",
    "startup_enabled": False,
    "volume": 80,
    "theme": "Dark"
}

JARVIS_SETTINGS = DEFAULT_JARVIS_SETTINGS.copy()


def load_jarvis_settings():
    global JARVIS_SETTINGS

    try:
        if JARVIS_SETTINGS_FILE.exists():
            with JARVIS_SETTINGS_FILE.open("r", encoding="utf-8") as file:
                saved = json.load(file)

            if isinstance(saved, dict):
                JARVIS_SETTINGS.update({
                    key: value
                    for key, value in saved.items()
                    if key in DEFAULT_JARVIS_SETTINGS
                })

    except Exception as error:
        print("Ayar yükleme hatası:", error)


def save_jarvis_settings():
    try:
        with JARVIS_SETTINGS_FILE.open("w", encoding="utf-8") as file:
            json.dump(
                JARVIS_SETTINGS,
                file,
                ensure_ascii=False,
                indent=4
            )
    except Exception as error:
        print("Ayar kaydetme hatası:", error)


def update_jarvis_setting(key, value):
    if key not in DEFAULT_JARVIS_SETTINGS:
        return

    JARVIS_SETTINGS[key] = value
    save_jarvis_settings()


chat_sessions = []
current_chat_id = None


def save_chat_sessions():
    try:
        data = {
            "chats": chat_sessions,
            "current_chat_id": current_chat_id
        }

        with CHAT_HISTORY_FILE.open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=4)

    except Exception as error:
        print("Sohbet kayıt hatası:", error)


def load_chat_sessions():
    global chat_sessions, current_chat_id

    try:
        if CHAT_HISTORY_FILE.exists():
            with CHAT_HISTORY_FILE.open("r", encoding="utf-8") as file:
                data = json.load(file)

            chat_sessions = data.get("chats", [])
            current_chat_id = data.get("current_chat_id")

    except Exception as error:
        print("Sohbet yükleme hatası:", error)
        chat_sessions = []
        current_chat_id = None

    if not current_chat_id or not any(
        chat["id"] == current_chat_id for chat in chat_sessions
    ):
        start_new_chat(save=False)


def start_new_chat(save=True):
    global current_chat_id, conversation_history

    if save:
        save_chat_sessions()

    current_chat_id = str(uuid.uuid4())

    chat_sessions.append({
        "id": current_chat_id,
        "title": "Yeni Sohbet",
        "created_at": time.strftime("%d.%m.%Y %H:%M"),
        "messages": []
    })

    with history_lock:
        conversation_history = []

    for widget in chat_area.winfo_children():
        widget.destroy()

    save_chat_sessions()
    refresh_chat_history()


def save_chat_message(role, message, timestamp, chat_id=None):
    target_id = chat_id or current_chat_id

    chat = next(
        (item for item in chat_sessions if item["id"] == target_id),
        None
    )

    if chat is None:
        return

    chat["messages"].append({
        "role": role,
        "message": str(message),
        "timestamp": timestamp
    })

    if chat["title"] == "Yeni Sohbet" and role == "user":
        chat["title"] = str(message)[:35]

    save_chat_sessions()
    refresh_chat_history()


def open_chat_session(chat_id):
    global current_chat_id, conversation_history

    chat = next(
        (item for item in chat_sessions if item["id"] == chat_id),
        None
    )

    if chat is None:
        return

    current_chat_id = chat_id

    with history_lock:
        conversation_history = []

        for item in chat["messages"]:
            role = item["role"]
            message = item["message"]

            if role in ("user", "assistant"):
                conversation_history.append({
                    "role": role,
                    "content": message
                })

    for widget in chat_area.winfo_children():
        widget.destroy()

    for item in chat["messages"]:
        add_message(
            item["role"],
            item["message"],
            item.get("timestamp"),
            save=False
        )

    save_chat_sessions()
    refresh_chat_history()


def delete_chat_session(chat_id):
    global chat_sessions, current_chat_id

    chat_sessions = [
        chat for chat in chat_sessions
        if chat["id"] != chat_id
    ]

    if current_chat_id == chat_id:
        current_chat_id = None
        start_new_chat(save=False)

    save_chat_sessions()
    refresh_chat_history()


def refresh_chat_history():
    for widget in chat_history_list.winfo_children():
        widget.destroy()

    if not chat_sessions:
        ctk.CTkLabel(
            chat_history_list,
            text="Henüz kayıtlı sohbet yok.",
            text_color=MUTED,
            font=("Segoe UI", 10)
        ).pack(anchor="w", padx=10, pady=10)
        return

    for chat in reversed(chat_sessions):
        row = ctk.CTkFrame(
            chat_history_list,
            fg_color="transparent"
        )
        row.pack(fill="x", padx=4, pady=3)

        ctk.CTkButton(
            row,
            text=chat["title"][:22],
            height=34,
            anchor="w",
            fg_color=(
                "#12344B"
                if chat["id"] == current_chat_id
                else "transparent"
            ),
            hover_color="#203D57",
            text_color=WHITE,
            font=("Segoe UI", 10),
            command=lambda cid=chat["id"]: open_chat_session(cid)
        ).pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            row,
            text="×",
            width=28,
            height=30,
            fg_color="transparent",
            hover_color="#8B2635",
            text_color=RED,
            font=("Segoe UI", 15, "bold"),
            command=lambda cid=chat["id"]: delete_chat_session(cid)
        ).pack(side="right", padx=(3, 0))


# ============================================================
# SYSTEM BUTTON
# ============================================================

def update_system_button():
    if system_active:
        start_button.configure(
            text="SİSTEMİ DURDUR",
            fg_color="#A83E50",
            hover_color="#C64B60",
            text_color=WHITE
        )

        mic_state.configure(
            text="●  MİKROFON AKTİF",
            text_color=GREEN
        )

        set_status("SİSTEM ÇALIŞIYOR", GREEN)

        sidebar_status.configure(
            text="●  SİSTEM AKTİF",
            text_color=GREEN
        )

        core_state.configure(
            text="AKTİF",
            text_color=GREEN
        )

    else:
        start_button.configure(
            text="JARVIS'İ BAŞLAT",
            fg_color=BLUE,
            hover_color="#0872D4",
            text_color=WHITE
        )

        mic_state.configure(
            text="●  MİKROFON BEKLEMEDE",
            text_color=MUTED
        )

        set_status("SİSTEM HAZIR", BLUE)

        sidebar_status.configure(
            text="●  BEKLEMEDE",
            text_color=MUTED
        )

        core_state.configure(
            text="BEKLEMEDE",
            text_color=MUTED
        )


# ============================================================
# BATTERY AND OPEN APPLICATIONS
# ============================================================

def get_open_windows():
    user_apps = {
        "explorer.exe": "Dosya Gezgini",
        "spotify.exe": "Spotify",
        "discord.exe": "Discord",
        "chrome.exe": "Google Chrome",
        "msedge.exe": "Microsoft Edge",
        "firefox.exe": "Firefox",
        "steam.exe": "Steam",
        "sublime_text.exe": "Sublime Text",
        "code.exe": "Visual Studio Code",
        "notepad.exe": "Not Defteri",
        "mspaint.exe": "Paint",
        "taskmgr.exe": "Görev Yöneticisi",
        "vlc.exe": "VLC Media Player",
        "whatsapp.exe": "WhatsApp",
        "telegram.exe": "Telegram",
        "brave.exe": "Brave",
        "opera.exe": "Opera",
    }

    opened = set()

    try:
        user32 = ctypes.windll.user32
        EnumWindows = user32.EnumWindows
        IsWindowVisible = user32.IsWindowVisible
        GetWindowThreadProcessId = user32.GetWindowThreadProcessId

        CALLBACK = ctypes.WINFUNCTYPE(
            ctypes.c_bool,
            ctypes.c_void_p,
            ctypes.c_void_p
        )

        def callback(hwnd, lParam):
            if not IsWindowVisible(hwnd):
                return True

            pid = ctypes.c_ulong()
            GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

            try:
                process = psutil.Process(pid.value)
                exe_name = process.name().lower()

                if exe_name in user_apps:
                    opened.add(user_apps[exe_name])

            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

            return True

        EnumWindows(CALLBACK(callback), 0)

    except Exception:
        pass

    return sorted(opened)


def update_system_info():
    if app_closing:
        return
            # SYSTEM PERFORMANCE
    try:
        cpu = psutil.cpu_percent(interval=None)
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage("C:\\")

        cpu_label.configure(text=f"CPU: %{cpu:.0f}")
        cpu_bar.set(cpu / 100)

        ram_label.configure(
            text=f"RAM: %{ram.percent:.0f}  ({ram.used / (1024**3):.1f} / {ram.total / (1024**3):.1f} GB)"
        )
        ram_bar.set(ram.percent / 100)

        disk_label.configure(
            text=f"DISK: %{disk.percent:.0f}  ({disk.used / (1024**3):.1f} / {disk.total / (1024**3):.1f} GB)"
        )
                # DYNAMIC PERFORMANCE COLORS
        cpu_color = RED if cpu >= 85 else CYAN if cpu >= 60 else BLUE
        ram_color = RED if ram.percent >= 85 else CYAN if ram.percent >= 60 else BLUE
        disk_color = RED if disk.percent >= 90 else CYAN if disk.percent >= 75 else BLUE

        cpu_bar.configure(progress_color=cpu_color)
        ram_bar.configure(progress_color=ram_color)

        # INTERNET
        try:
            requests.get(
                "https://www.google.com",
                timeout=3
            )
            internet_status = "Bağlı"
        except Exception:
            internet_status = "Bağlantı yok"

        # UPTIME
        uptime_seconds = int(time.time() - psutil.boot_time())
        hours, remainder = divmod(uptime_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        days, hours = divmod(hours, 24)

        uptime_text = f"{days}g {hours}s {minutes}d"

        system_details.configure(
            text=f"İnternet: {internet_status}\nÇalışma süresi: {uptime_text}"
        )

    except Exception as error:
        print("Sistem performans hatası:", error)
    # BATTERY
    try:
        battery = psutil.sensors_battery()

        if battery is None:
            battery_label.configure(
                text="Batarya bulunamadı"
            )

            battery_detail.configure(
                text="Batarya bilgisi mevcut değil"
            )

            battery_bar.set(0)

        else:
            percent = int(battery.percent)
            charging = battery.power_plugged

            battery_label.configure(
                text=f"Batarya: %{percent}"
            )

            if charging:
                detail = "Şarj oluyor / Adaptör bağlı"
                battery_bar.configure(
                    progress_color=GREEN
                )

            else:
                detail = "Adaptör bağlı değil"
                battery_bar.configure(
                    progress_color=BLUE
                )

            if percent <= 15 and not charging:
                detail = "Düşük batarya! Adaptörü bağla."
                battery_bar.configure(
                    progress_color=RED
                )

            battery_detail.configure(text=detail)
            battery_bar.set(percent / 100)

    except Exception as error:
        print("Batarya hatası:", error)

        battery_label.configure(
            text="Batarya bilgisi alınamadı"
        )



# ============================================================
# NEURAL CORE ANIMATION
# ============================================================


def animate_core():
    if app_closing:
        return

    core_canvas.delete("all")

    w = max(core_canvas.winfo_width(), 400)
    h = max(core_canvas.winfo_height(), 260)

    cx = w / 2
    cy = h / 2

    now = time.time()
    active = system_active

    pulse = (math.sin(now * 2.5) + 1) / 2
    rotation = now * (35 if active else 12)

    accent = GREEN if active else BLUE

    radius = min(90, h * 0.25, w * 0.18)
    radius += pulse * 3

    # BACKGROUND GRID
    for x in range(15, w, 35):
        for y in range(15, h, 35):
            core_canvas.create_oval(
                x, y, x + 1, y + 1,
                fill="#20364A",
                outline=""
            )

    # OUTER RINGS
    for i in range(7):
        r = radius + 18 + i * 11

        core_canvas.create_oval(
            cx-r, cy-r,
            cx+r, cy+r,
            outline="#24415B",
            width=1
        )

    # ROTATING SEGMENTS
    for i in range(48):
        angle = math.radians(i * 7.5 + rotation)

        r1 = radius + 25
        r2 = radius + (39 if i % 4 == 0 else 32)

        x1 = cx + math.cos(angle) * r1
        y1 = cy + math.sin(angle) * r1

        x2 = cx + math.cos(angle) * r2
        y2 = cy + math.sin(angle) * r2

        core_canvas.create_line(
            x1, y1, x2, y2,
            fill=accent if i % 4 == 0 else "#31536F",
            width=2
        )

    # MAIN CORE
    core_canvas.create_oval(
        cx-radius, cy-radius,
        cx+radius, cy+radius,
        fill="#102338",
        outline=accent,
        width=2
    )

    core_canvas.create_oval(
        cx-radius*0.72, cy-radius*0.72,
        cx+radius*0.72, cy+radius*0.72,
        outline="#2879B2",
        width=2
    )

    core_canvas.create_oval(
        cx-radius*0.45, cy-radius*0.45,
        cx+radius*0.45, cy+radius*0.45,
        fill="#123D60",
        outline=CYAN,
        width=2
    )

    # CLICKABLE J LETTER
    core_canvas.create_text(
        cx, cy,
        text="J",
        fill=CYAN,
        font=("Segoe UI", int(radius * 0.65), "bold"),
        tags="jarvis_core"
    )

    core_canvas.tag_bind(
        "jarvis_core",
        "<Button-1>",
        lambda event: toggle_system()
    )

    core_canvas.tag_bind(
        "jarvis_core",
        "<Enter>",
        lambda event: core_canvas.configure(cursor="hand2")
    )

    core_canvas.tag_bind(
        "jarvis_core",
        "<Leave>",
        lambda event: core_canvas.configure(cursor="")
    )

    # ORBIT PARTICLES
    for i in range(6):
        angle = math.radians(rotation * 1.8 + i * 60)
        r = radius + 47

        px = cx + math.cos(angle) * r
        py = cy + math.sin(angle) * r

        core_canvas.create_oval(
            px-3, py-3,
            px+3, py+3,
            fill=accent,
            outline=""
        )

    # AUDIO WAVEFORM
    bar_count = 41
    bar_width = min(250, w * 0.55)
    spacing = bar_width / bar_count
    base_y = cy + radius + 78

    for i in range(bar_count):
        wave = abs(
            math.sin(i * 0.4 + now * 4) *
            math.cos(i * 0.15 - now * 2)
        )

        level = audio_level if active else 0.02
        bar_height = 2 + wave * (3 + level * 25)

        x = cx - bar_width / 2 + i * spacing

        core_canvas.create_line(
            x, base_y - bar_height / 2,
            x, base_y + bar_height / 2,
            fill=accent if active else "#285477",
            width=2
        )

    core_canvas.create_text(
        cx,
        base_y + 25,
        text=(
            "DİNLİYOR  /  YARDIMA HAZIR"
            if active else "BAŞLATILMAYI BEKLİYOR"
        ),
        fill=accent,
        font=("Consolas", 9, "bold")
    )

    app.after(55, animate_core)



# ============================================================
# SYSTEM METRICS COMPATIBILITY
# ============================================================

def update_metrics():
    if app_closing:
        return

    if not app_closing:
        app.after(5000, update_metrics)


# ============================================================
# STARTUP
# ============================================================
load_jarvis_settings()
load_chat_sessions()
refresh_chat_history()

add_activity("JARVIS kontrol merkezi başlatıldı.")
add_activity("Yapay zeka motoru hazır.")
add_activity("Türkçe ses tanıma sistemi hazır.")
add_activity("Uyandırma kelimesi: SELAM")
add_activity(f"Sistem sürümü: {APP_VERSION}")

update_clock()
update_system_info()
animate_core()
update_system_button()
update_metrics()
process_ui_queue()

# ============================================================
# AUTO UPDATE
# ============================================================

def _version_tuple(value):
    numbers = re.findall(r"\d+", str(value))
    return tuple(int(number) for number in numbers[:3]) if numbers else (0, 0, 0)


def _show_update_prompt(version, archive_path):
    if app_closing:
        return

    answer = messagebox.askyesno(
        "JARVIS güncellemesi",
        f"Yeni JARVIS sürümü bulundu: {version}\n\n"
        f"Mevcut sürüm: {APP_VERSION}\n\n"
        "Güncellemeyi şimdi indirip kurmak ister misin?"
    )

    if not answer:
        add_activity("Güncelleme kullanıcı tarafından ertelendi.")
        return

    if not UPDATER_PATH.is_file():
        messagebox.showerror(
            "Güncelleyici bulunamadı",
            "JARVIS güncelleyicisi bulunamadı. Uygulamayı yeniden kurmak gerekiyor."
        )
        return

    try:
        flags = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )

        subprocess.Popen(
            [
                str(UPDATER_PATH),
                "--pid", str(os.getpid()),
                "--install-dir", str(BASE_DIR),
                "--archive", str(archive_path)
            ],
            cwd=str(UPDATER_PATH.parent),
            creationflags=flags,
            close_fds=True
        )

        close_app()

    except Exception as error:
        messagebox.showerror("Güncelleme başlatılamadı", str(error))


def check_for_updates():
    if not IS_FROZEN:
        return

    try:
        response = requests.get(
            GITHUB_RELEASE_API,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "JARVIS-Desktop"
            },
            timeout=10
        )

        if response.status_code == 404:
            return

        response.raise_for_status()

        release = response.json()
        latest = str(release.get("tag_name", "")).lstrip("vV")

        if not latest or _version_tuple(latest) <= _version_tuple(APP_VERSION):
            return

        asset = next(
            (
                item for item in release.get("assets", [])
                if item.get("name") == UPDATE_ASSET_NAME
            ),
            None
        )

        if not asset:
            return

        download_url = asset.get("browser_download_url")

        if not download_url:
            return

        update_dir = Path(tempfile.gettempdir()) / "JARVIS-updates"
        update_dir.mkdir(parents=True, exist_ok=True)

        archive_path = update_dir / UPDATE_ASSET_NAME

        download = requests.get(
            download_url,
            stream=True,
            timeout=120,
            headers={"User-Agent": "JARVIS-Desktop"}
        )
        download.raise_for_status()

        with archive_path.open("wb") as output:
            for chunk in download.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    output.write(chunk)

        app.after(
            0,
            lambda v=latest, p=archive_path: _show_update_prompt(v, p)
        )

    except Exception as error:
        print("JARVIS güncelleme kontrolü:", error)


# ============================================================
# STARTUP
# ============================================================

add_message(
    "assistant",
    "Merhaba. Ben JARVIS. Kontrol merkezine hoş geldin. "
    "Benimle yazılı olarak konuşabilir veya sesli asistanı başlatabilirsin. "
    "Sesli kullanım için SELAM demen yeterli."
)

add_activity("JARVIS Desktop arayüzü başlatıldı.")
add_activity("Yapay zekâ motoru: OpenRouter")
add_activity("Ses tanıma motoru: Vosk Türkçe")
add_activity("Uyandırma kelimesi: SELAM")
add_activity(f"Sürüm: {APP_VERSION}")

update_clock()
animate_core()
process_ui_queue()


# ============================================================
# CLOSE
# ============================================================

def close_app():
    global system_active, app_closing

    app_closing = True
    system_active = False
    stop_event.set()

    try:
        app.destroy()
    except Exception:
        pass


app.protocol("WM_DELETE_WINDOW", close_app)

if IS_FROZEN:
    threading.Thread(
        target=check_for_updates,
        daemon=True
    ).start()

app.mainloop()
