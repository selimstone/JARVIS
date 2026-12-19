import os
import sys
import json
import time
import math
import queue
import struct
import threading
from pathlib import Path

import customtkinter as ctk
import tkinter as tk
import sounddevice as sd
import pyttsx3
import requests
from dotenv import load_dotenv
from vosk import Model, KaldiRecognizer

# ============================================================
# JARVIS DESKTOP - SETTINGS
# ============================================================
# Kaynaklar PyInstaller _internal dizininde; .env ise EXE yaninda.
IS_FROZEN = getattr(sys, 'frozen', False)
BASE_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent
RESOURCE_DIR = Path(getattr(sys, '_MEIPASS', BASE_DIR))
load_dotenv(BASE_DIR / '.env', override=True)

API_KEY = os.getenv('OPENROUTER_API_KEY', '').strip()
MODEL_PATH = RESOURCE_DIR / 'model'
ICON_PATH = RESOURCE_DIR / 'jarvis.ico'
SAMPLE_RATE = 16000
WAKE_WORD = 'selam'
API_URL = 'https://openrouter.ai/api/v1/chat/completions'
AI_MODEL = 'openrouter/free'

SYSTEM_PROMPT = '''
Sen JARVIS isimli kişisel yapay zekâ asistanısın.
Kullanıcınla Türkçe konuş. Doğal, zeki, samimi ve yardımcı ol.
Cevaplarını konuşarak dinlenmeye uygun, açık ve mümkün olduğunca kısa tut.
Gerektiğinde adım adım açıklama yap. Kendini JARVIS olarak tanıt.
'''

ctk.set_appearance_mode('dark')
ctk.set_default_color_theme('blue')

BG = '#080D16'
SIDEBAR = '#0D1522'
PANEL = '#111C2B'
PANEL_ALT = '#0B1421'
BORDER = '#1D3045'
BLUE = '#38BDF8'
BLUE_DARK = '#0C4A6E'
CYAN = '#67E8F9'
WHITE = '#E5EEF8'
MUTED = '#8293A8'
GREEN = '#34D399'
AMBER = '#FBBF24'
RED = '#FB7185'

audio_queue = queue.Queue(maxsize=120)
ui_queue = queue.Queue()
stop_event = threading.Event()
audio_level = 0.0
system_active = False
listener_thread = None
conversation_history = []
chat_messages = []
last_wake_time = 0.0
app_closing = False

# ============================================================
# WINDOW
# ============================================================
app = ctk.CTk()
app.title('JARVIS')
app.geometry('1240x790')
app.minsize(1020, 680)
app.configure(fg_color=BG)
try:
    if ICON_PATH.is_file():
        app.iconbitmap(str(ICON_PATH))
except (OSError, tk.TclError):
    pass

# ============================================================
# HELPERS
# ============================================================
def post_ui(kind, *values):
    ui_queue.put((kind, values))


def set_status(text, color=BLUE):
    status_text.configure(text=text)
    status_dot.configure(text_color=color)
    status_text.configure(text_color=color)


def add_message(role, message, timestamp=None):
    timestamp = timestamp or time.strftime('%H:%M')
    is_user = role == 'user'
    outer = ctk.CTkFrame(chat_area, fg_color='transparent')
    outer.pack(fill='x', padx=14, pady=7)
    if is_user:
        row = ctk.CTkFrame(outer, fg_color='transparent')
        row.pack(anchor='e')
        bubble_color = '#12324A'
        title = 'SEN'
        title_color = CYAN
        anchor = 'e'
    else:
        row = ctk.CTkFrame(outer, fg_color='transparent')
        row.pack(anchor='w')
        bubble_color = '#172536'
        title = 'JARVIS'
        title_color = BLUE
        anchor = 'w'
    bubble = ctk.CTkFrame(row, fg_color=bubble_color, corner_radius=15,
                          border_width=1, border_color=BORDER)
    bubble.pack(anchor=anchor)
    ctk.CTkLabel(bubble, text=f'{title} · {timestamp}',
                 font=('Segoe UI', 10, 'bold'), text_color=title_color).pack(
                     anchor='w', padx=14, pady=(10, 2))
    ctk.CTkLabel(bubble, text=message, font=('Segoe UI', 13),
                 text_color=WHITE, justify='left', wraplength=570).pack(
                     anchor='w', padx=14, pady=(2, 11))
    chat_area.after(20, lambda: chat_area._parent_canvas.yview_moveto(1.0))


def clear_chat():
    global conversation_history
    conversation_history = []
    for widget in chat_area.winfo_children():
        widget.destroy()
    add_message('assistant', 'Konuşma geçmişini temizledim. Yeni bir sohbete başlayabiliriz.')


def process_ui_queue():
    if app_closing:
        return
    try:
        while True:
            kind, values = ui_queue.get_nowait()
            if kind == 'status':
                set_status(*values)
            elif kind == 'message':
                add_message(*values)
            elif kind == 'log':
                add_activity(*values)
            elif kind == 'system':
                update_system_button()
            elif kind == 'clear':
                clear_chat()
    except queue.Empty:
        pass
    app.after(80, process_ui_queue)


def add_activity(message):
    clock = time.strftime('%H:%M:%S')
    activity_box.configure(state='normal')
    activity_box.insert('end', f'{clock} {message}\n')
    activity_box.see('end')
    activity_box.configure(state='disabled')

# ============================================================
# AI
# ============================================================
def ask_ai(question):
    global conversation_history
    if not API_KEY:
        return 'OpenRouter API anahtarını bulamadım. EXE yanındaki .env dosyasını kontrol et.'
    conversation_history.append({'role': 'user', 'content': question})
    conversation_history = conversation_history[-10:]
    payload = {
        'model': AI_MODEL,
        'messages': [{'role': 'system', 'content': SYSTEM_PROMPT}] + conversation_history,
    }
    try:
        response = requests.post(
            API_URL,
            headers={
                'Authorization': f'Bearer {API_KEY}',
                'Content-Type': 'application/json',
                'HTTP-Referer': 'http://localhost',
                'X-Title': 'JARVIS Desktop',
            },
            json=payload,
            timeout=60,
        )
        if response.status_code != 200:
            print('OpenRouter API hatası:', response.status_code, response.text[:500])
            return 'Yapay zekâ servisine şu anda ulaşamıyorum. Biraz sonra tekrar deneyebiliriz.'
        data = response.json()
        answer = data['choices'][0]['message']['content']
        if not isinstance(answer, str):
            answer = str(answer)
        answer = answer.strip()
        conversation_history.append({'role': 'assistant', 'content': answer})
        conversation_history = conversation_history[-10:]
        return answer or 'Şu anda verecek bir yanıt bulamadım.'
    except Exception as error:
        print('Bağlantı hatası:', error)
        return 'Şu anda sana cevap veremiyorum. İnternet bağlantısını kontrol etmeliyiz.'

# ============================================================
# SPEECH + MICROPHONE
# ============================================================
def audio_callback(indata, frames, time_info, status):
    global audio_level
    try:
        raw = bytes(indata)
        samples = struct.unpack('<' + 'h' * (len(raw) // 2), raw)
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
    post_ui('status', 'JARVIS KONUŞUYOR', BLUE)
    post_ui('message', 'assistant', text)
    engine.say(text)
    engine.runAndWait()
    flush_audio_queue()


def listen_loop():
    global system_active, last_wake_time
    engine = None
    try:
        if not API_KEY:
            raise RuntimeError('OPENROUTER_API_KEY bulunamadı. .env dosyasını kontrol et.')
        if not MODEL_PATH.is_dir():
            raise RuntimeError(f'Vosk modeli bulunamadı: {MODEL_PATH}')
        post_ui('status', 'SES MODELİ YÜKLENİYOR', AMBER)
        post_ui('log', 'Türkçe ses tanıma modeli yükleniyor...')
        model = Model(str(MODEL_PATH))
        recognizer = KaldiRecognizer(model, SAMPLE_RATE)
        engine = pyttsx3.init()
        engine.setProperty('rate', 165)
        engine.setProperty('volume', 1.0)
        waiting_for_command = False
        post_ui('log', 'JARVIS hazır. Uyandırma kelimesi: SELAM')
        post_ui('status', 'SELAM DEMENİ BEKLİYORUM', GREEN)
        with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=4000,
                               dtype='int16', channels=1, callback=audio_callback):
            while not stop_event.is_set():
                try:
                    audio_data = audio_queue.get(timeout=0.2)
                except queue.Empty:
                    continue
                if not recognizer.AcceptWaveform(audio_data):
                    continue
                result = json.loads(recognizer.Result())
                recognized = result.get('text', '').lower().strip()
                if not recognized:
                    continue
                if not waiting_for_command:
                    if WAKE_WORD in recognized.split():
                        if time.time() - last_wake_time < 2:
                            continue
                        last_wake_time = time.time()
                        waiting_for_command = True
                        post_ui('log', 'Uyandırma kelimesi algılandı.')
                        post_ui('status', 'JARVIS AKTİF', GREEN)
                        speak(engine, 'Efendim?')
                        recognizer.Reset()
                    continue
                post_ui('message', 'user', recognized)
                post_ui('status', 'YANIT HAZIRLANIYOR', AMBER)
                answer = ask_ai(recognized)
                if stop_event.is_set():
                    break
                speak(engine, answer)
                waiting_for_command = False
                recognizer.Reset()
                post_ui('status', 'SELAM DEMENİ BEKLİYORUM', GREEN)
    except Exception as error:
        post_ui('status', 'SİSTEM HATASI', RED)
        post_ui('log', f'HATA: {error}')
        print('JARVIS hata:', error)
    finally:
        if engine:
            try:
                engine.stop()
            except Exception:
                pass
        system_active = False
        if not app_closing:
            post_ui('system')
            post_ui('status', 'SİSTEM DURDURULDU', MUTED)

# ============================================================
# SYSTEM CONTROLS
# ============================================================
def update_system_button():
    if system_active:
        start_button.configure(text='SİSTEMİ DURDUR', fg_color='#7F1D1D', hover_color='#991B1B')
        mic_state.configure(text='MİKROFON AKTİF', text_color=GREEN)
    else:
        start_button.configure(text="JARVIS'İ BAŞLAT", fg_color=BLUE_DARK, hover_color='#075985')
        mic_state.configure(text='MİKROFON BEKLEMEDE', text_color=MUTED)


def toggle_system():
    global system_active, listener_thread
    if not system_active:
        if listener_thread is not None and listener_thread.is_alive():
            set_status('SİSTEM DURDURULUYOR', MUTED)
            return
        if not API_KEY:
            set_status('API ANAHTARI BULUNAMADI', RED)
            add_activity('.env dosyasında OPENROUTER_API_KEY tanımlı değil.')
            return
        if not MODEL_PATH.is_dir():
            set_status('SES MODELİ BULUNAMADI', RED)
            add_activity("'model' klasörü kaynak dizininde bulunamadı.")
            return
        flush_audio_queue()
        stop_event.clear()
        system_active = True
        update_system_button()
        set_status('SİSTEM BAŞLATILIYOR', BLUE)
        add_activity('JARVIS başlatılıyor...')
        listener_thread = threading.Thread(target=listen_loop, daemon=True)
        listener_thread.start()
    else:
        system_active = False
        stop_event.set()
        update_system_button()
        set_status('SİSTEM DURDURULUYOR', MUTED)
        add_activity('Sistem durduruluyor...')

# ============================================================
# UI LAYOUT - original design
# ============================================================
sidebar = ctk.CTkFrame(app, width=218, fg_color=SIDEBAR, corner_radius=0)
sidebar.pack(side='left', fill='y')
sidebar.pack_propagate(False)
brand = ctk.CTkFrame(sidebar, fg_color='transparent')
brand.pack(fill='x', padx=22, pady=(25, 30))
brand_icon = ctk.CTkFrame(brand, width=42, height=42, corner_radius=14,
                          fg_color='#102B40', border_width=1, border_color='#155E85')
brand_icon.pack(side='left')
brand_icon.pack_propagate(False)
ctk.CTkLabel(brand_icon, text='J', font=('Segoe UI', 25, 'bold'),
             text_color=CYAN).place(relx=0.5, rely=0.48, anchor='center')
brand_text = ctk.CTkFrame(brand, fg_color='transparent')
brand_text.pack(side='left', padx=11)
ctk.CTkLabel(brand_text, text='J.A.R.V.I.S', font=('Segoe UI', 18, 'bold'),
             text_color=WHITE).pack(anchor='w')
ctk.CTkLabel(brand_text, text='PERSONAL AI', font=('Segoe UI', 9, 'bold'),
             text_color=MUTED).pack(anchor='w', pady=(1, 0))
ctk.CTkLabel(sidebar, text='ÇALIŞMA ALANI', font=('Segoe UI', 9, 'bold'),
             text_color='#60758D').pack(anchor='w', padx=23, pady=(0, 10))
nav_chat = ctk.CTkButton(sidebar, text=' ◈ Sohbet', anchor='w', height=42,
                         fg_color='#142B40', hover_color='#193B55', text_color=CYAN,
                         font=('Segoe UI', 12, 'bold'), corner_radius=10)
nav_chat.pack(fill='x', padx=13, pady=3)
nav_voice = ctk.CTkButton(sidebar, text=' ◉ Sesli Asistan', anchor='w', height=42,
                          fg_color='transparent', hover_color='#162638', text_color=WHITE,
                          font=('Segoe UI', 12), corner_radius=10, command=toggle_system)
nav_voice.pack(fill='x', padx=13, pady=3)
ctk.CTkLabel(sidebar, text='SİSTEM', font=('Segoe UI', 9, 'bold'),
             text_color='#60758D').pack(anchor='w', padx=23, pady=(28, 10))
system_card = ctk.CTkFrame(sidebar, fg_color='#101D2B', corner_radius=12,
                           border_width=1, border_color=BORDER)
system_card.pack(fill='x', padx=13, pady=3)
ctk.CTkLabel(system_card, text='YAPAY ZEKÂ', font=('Segoe UI', 9, 'bold'),
             text_color=MUTED).pack(anchor='w', padx=12, pady=(12, 2))
ctk.CTkLabel(system_card, text='OpenRouter', font=('Segoe UI', 12, 'bold'),
             text_color=WHITE).pack(anchor='w', padx=12, pady=(0, 10))
ctk.CTkLabel(system_card, text='SES TANIMA', font=('Segoe UI', 9, 'bold'),
             text_color=MUTED).pack(anchor='w', padx=12, pady=(0, 2))
ctk.CTkLabel(system_card, text='Vosk · Türkçe', font=('Segoe UI', 12, 'bold'),
             text_color=WHITE).pack(anchor='w', padx=12, pady=(0, 12))
sidebar_bottom = ctk.CTkFrame(sidebar, fg_color='transparent')
sidebar_bottom.pack(side='bottom', fill='x', padx=18, pady=20)
ctk.CTkLabel(sidebar_bottom, text='JARVIS DESKTOP', font=('Segoe UI', 10, 'bold'),
             text_color=MUTED).pack(anchor='w')
ctk.CTkLabel(sidebar_bottom, text='Version 4.0 • Local Interface',
             font=('Segoe UI', 9), text_color='#52647A').pack(anchor='w', pady=(4, 0))

content = ctk.CTkFrame(app, fg_color=BG, corner_radius=0)
content.pack(side='left', fill='both', expand=True)
topbar = ctk.CTkFrame(content, fg_color='transparent', height=74)
topbar.pack(fill='x', padx=28, pady=(18, 8))
topbar.pack_propagate(False)
top_title = ctk.CTkFrame(topbar, fg_color='transparent')
top_title.pack(side='left', anchor='center')
ctk.CTkLabel(top_title, text='Kontrol Merkezi', font=('Segoe UI', 23, 'bold'),
             text_color=WHITE).pack(anchor='w')
ctk.CTkLabel(top_title, text='Kişisel yapay zekâ asistanınla konuş.',
             font=('Segoe UI', 11), text_color=MUTED).pack(anchor='w', pady=(2, 0))
status_wrap = ctk.CTkFrame(topbar, fg_color=PANEL, corner_radius=20,
                           border_width=1, border_color=BORDER)
status_wrap.pack(side='right', anchor='center')
status_dot = ctk.CTkLabel(status_wrap, text='●', text_color=BLUE,
                          font=('Segoe UI', 12))
status_dot.pack(side='left', padx=(12, 6), pady=8)
status_text = ctk.CTkLabel(status_wrap, text='SİSTEM HAZIR', text_color=BLUE,
                           font=('Segoe UI', 9, 'bold'))
status_text.pack(side='left', padx=(0, 13), pady=8)
body = ctk.CTkFrame(content, fg_color='transparent')
body.pack(fill='both', expand=True, padx=28, pady=(8, 22))
body.grid_columnconfigure(0, weight=7)
body.grid_columnconfigure(1, weight=4)
body.grid_rowconfigure(0, weight=1)
chat_panel = ctk.CTkFrame(body, fg_color=PANEL, corner_radius=18,
                          border_width=1, border_color=BORDER)
chat_panel.grid(row=0, column=0, sticky='nsew', padx=(0, 10))
chat_panel.grid_rowconfigure(1, weight=1)
chat_panel.grid_columnconfigure(0, weight=1)
chat_header = ctk.CTkFrame(chat_panel, fg_color='transparent')
chat_header.grid(row=0, column=0, sticky='ew', padx=19, pady=(16, 10))
ctk.CTkLabel(chat_header, text='SOHBET', font=('Segoe UI', 11, 'bold'),
             text_color=WHITE).pack(side='left')
ctk.CTkButton(chat_header, text='Temizle', width=66, height=27, corner_radius=8,
              fg_color='#1B2B3D', hover_color='#263D55', text_color=MUTED,
              font=('Segoe UI', 10), command=lambda: post_ui('clear')).pack(side='right')
chat_area = ctk.CTkScrollableFrame(chat_panel, fg_color=PANEL_ALT, corner_radius=12,
                                   scrollbar_button_color='#29435B',
                                   scrollbar_button_hover_color='#3A607F')
chat_area.grid(row=1, column=0, sticky='nsew', padx=13, pady=(0, 12))
chat_footer = ctk.CTkFrame(chat_panel, fg_color='transparent')
chat_footer.grid(row=2, column=0, sticky='ew', padx=15, pady=(0, 15))
ctk.CTkLabel(chat_footer, text='Sesli sohbet için JARVIS\'i başlat ve “Selam” de.',
             font=('Segoe UI', 10), text_color=MUTED).pack(anchor='w')
right_panel = ctk.CTkFrame(body, fg_color='transparent', corner_radius=0)
right_panel.grid(row=0, column=1, sticky='nsew', padx=(10, 0))
right_panel.grid_columnconfigure(0, weight=1)
right_panel.grid_rowconfigure(0, weight=3)
right_panel.grid_rowconfigure(1, weight=2)
core_card = ctk.CTkFrame(right_panel, fg_color=PANEL, corner_radius=18,
                         border_width=1, border_color=BORDER)
core_card.grid(row=0, column=0, sticky='nsew', pady=(0, 10))
core_card.grid_columnconfigure(0, weight=1)
ctk.CTkLabel(core_card, text='JARVIS CORE', font=('Segoe UI', 10, 'bold'),
             text_color=MUTED).pack(anchor='w', padx=18, pady=(16, 0))
core_canvas = tk.Canvas(core_card, width=260, height=245, bg=PANEL, highlightthickness=0)
core_canvas.pack(fill='both', expand=True, padx=8, pady=(2, 0))
mic_state = ctk.CTkLabel(core_card, text='MİKROFON BEKLEMEDE',
                         font=('Segoe UI', 10, 'bold'), text_color=MUTED)
mic_state.pack(pady=(0, 7))
start_button = ctk.CTkButton(core_card, text="JARVIS'İ BAŞLAT", height=43,
                             corner_radius=11, fg_color=BLUE_DARK,
                             hover_color='#075985', text_color=WHITE,
                             font=('Segoe UI', 12, 'bold'), command=toggle_system)
start_button.pack(fill='x', padx=18, pady=(0, 17))
activity_panel = ctk.CTkFrame(right_panel, fg_color=PANEL, corner_radius=18,
                              border_width=1, border_color=BORDER)
activity_panel.grid(row=1, column=0, sticky='nsew', pady=(10, 0))
activity_panel.grid_rowconfigure(1, weight=1)
activity_panel.grid_columnconfigure(0, weight=1)
ctk.CTkLabel(activity_panel, text='SİSTEM AKIŞI', font=('Segoe UI', 10, 'bold'),
             text_color=WHITE).grid(row=0, column=0, sticky='w', padx=16, pady=(14, 8))
activity_box = ctk.CTkTextbox(activity_panel, fg_color=PANEL_ALT,
                              text_color='#A9B9CC', font=('Consolas', 9),
                              corner_radius=10, wrap='word', scrollbar_button_color='#29435B')
activity_box.grid(row=1, column=0, sticky='nsew', padx=12, pady=(0, 12))
activity_box.configure(state='disabled')

# ============================================================
# ANIMATIONS
# ============================================================
def animate_core():
    if app_closing:
        return
    core_canvas.delete('all')
    w = max(core_canvas.winfo_width(), 240)
    h = max(core_canvas.winfo_height(), 220)
    cx, cy = w / 2, h / 2
    pulse = (math.sin(time.time() * 2.4) + 1) / 2
    active = system_active
    glow = BLUE if active else '#28749A'
    radius = 62 + pulse * (8 if active else 3)
    for r, color, width in [
        (radius + 23, '#12334A', 2),
        (radius + 13, '#155477', 2),
        (radius, glow, 3),
        (radius - 12, '#1B4D6A', 1),
    ]:
        core_canvas.create_oval(cx-r, cy-r, cx+r, cy+r, outline=color, width=width)
    for i in range(24):
        angle = (i * 15 + time.time() * (28 if active else 8)) * math.pi / 180
        r1, r2 = radius + 29, radius + 36
        x1, y1 = cx + math.cos(angle) * r1, cy + math.sin(angle) * r1
        x2, y2 = cx + math.cos(angle) * r2, cy + math.sin(angle) * r2
        core_canvas.create_line(x1, y1, x2, y2,
                                fill=CYAN if active else '#31536B', width=2)
    core_canvas.create_oval(cx-43, cy-43, cx+43, cy+43,
                            fill='#102B40', outline='#2B91BD', width=2)
    core_canvas.create_text(cx, cy-2, text='J', fill=CYAN,
                            font=('Segoe UI', 54, 'bold'))
    bar_total = 25
    base_y = cy + 94
    available = min(w - 45, 220)
    gap = available / bar_total
    for i in range(bar_total):
        wave = abs(math.sin(i * 0.55 + time.time() * 3))
        level = audio_level if active else 0.04
        bar_h = 3 + wave * (7 + level * 24)
        x = cx - available / 2 + i * gap
        core_canvas.create_line(x, base_y - bar_h/2, x, base_y + bar_h/2,
                                fill=BLUE if active else '#29465D',
                                width=2, capstyle=tk.ROUND)
    app.after(45, animate_core)

# ============================================================
# STARTUP / CLOSE
# ============================================================
add_message('assistant', 'Merhaba. Ben JARVIS. Sesli asistanı başlatmak için sağdaki düğmeye bas, ardından “Selam” diyerek bana seslen.')
add_activity('JARVIS Desktop arayüzü hazır.')
add_activity('Yapay zekâ: OpenRouter')
add_activity('Ses tanıma: Vosk Türkçe')
add_activity('Uyandırma kelimesi: SELAM')
animate_core()
process_ui_queue()


def close_app():
    global system_active, app_closing
    app_closing = True
    system_active = False
    stop_event.set()
    try:
        app.destroy()
    except Exception:
        pass


app.protocol('WM_DELETE_WINDOW', close_app)
app.mainloop()
