import ctypes
import sys
import os
import time
import math
import base64
import asyncio
import threading
import tempfile
import datetime
import subprocess
import webbrowser
import json
import re
import uuid

from urllib.parse import quote

import tkinter as tk
import speech_recognition as sr
import pyautogui
import edge_tts
import pygame

from groq import Groq

# ============================================================
# ELEVARE DREPTURI ADMINISTRATOR (UAC)
# ============================================================
def check_admin():
    try:
        is_admin = ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        is_admin = False
    
    print(f"[SYSTEM Admin Status]: {is_admin}")
    return is_admin

IS_ADMIN = check_admin()

def run_as_admin():
    try:
        is_admin = ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        is_admin = False

    if not is_admin:
        print("[SYSTEM]: Solicitare drepturi de Administrator...")
        script = os.path.abspath(sys.argv[0])
        args = " ".join([f'"{arg}"' for arg in sys.argv[1:]])

        result = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, f'"{script}" {args}', None, 1
        )

        if result > 32:
            sys.exit(0)
        else:
            print("[SYSTEM]: Drepturile de administrator au fost refuzate.")

run_as_admin()

# ============================================================
# PREVENIRE STANDBY / SLEEP
# ============================================================
def disable_standby():
    """Blochează intrarea sistemului în modul Sleep sau stingerea ecranului."""
    try:
        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)
        print("[SYSTEM]: Standby and display sleep disabled.")
    except Exception as e:
        print(f"[SYSTEM ERROR]: Could not disable standby: {e}")

disable_standby()

# ============================================================
# CONFIGURATION
# ============================================================

WAKE_WORD = "jarvis"

JARVIS_SYSTEM_PROMPT = """You are JARVIS, an intelligent, polite, fast, and efficient voice assistant.
Reply concisely and directly.
CRITICAL RULE: You must ALWAYS respond STRICTLY in English, regardless of the language the user speaks to you."""

GROQ_MODEL = "openai/gpt-oss-120b"
VISION_MODEL = "qwen/qwen3.6-27b"
VOICE = "en-GB-RyanNeural"

BACKGROUND = "#02070b"
CYAN = "#00e5ff"
CYAN_DARK = "#07343d"
CYAN_DIM = "#087789"
WHITE = "#e5fbff"
GREEN = "#00ff9d"
RED = "#ff3158"
YELLOW = "#ffe66d"
GRAY = "#52717a"
TEXT = "#9edce8"

running = True
jarvis_active = True

status = "STARTING"
status_color = YELLOW

logs = []
conversation = []

animation = 0

vision_lock = threading.Lock()

# ============================================================
# GROQ
# ============================================================

GROQ_API_KEY = os.environ.get("GROQ_API_KEY")

if not GROQ_API_KEY:
    print()
    print("=" * 60)
    print("EROARE: GROQ_API_KEY NU ESTE SETATĂ.")
    print("=" * 60)
    print("Setați variabila de mediu GROQ_API_KEY și reporniți scriptul.")
    print()
    raise SystemExit(1)

try:
    client = Groq(api_key=GROQ_API_KEY)
    print("GROQ MODULE READY")
except Exception as e:
    print("GROQ ERROR:", e)
    raise SystemExit(1)

# ============================================================
# AUDIO
# ============================================================

try:
    pygame.mixer.init()
    AUDIO_READY = True
except Exception as e:
    AUDIO_READY = False
    print("AUDIO ERROR:", e)

# ============================================================
# LOG & STATUS
# ============================================================

def add_log(message):
    message = str(message)
    print(message)
    logs.append(message)
    if len(logs) > 14:
        logs.pop(0)

def set_status(new_status, color):
    global status
    global status_color
    status = new_status
    status_color = color

# ============================================================
# EDGE TTS & VOICE
# ============================================================

async def generate_voice(text, filename):
    communicator = edge_tts.Communicate(
        text, 
        VOICE, 
        pitch="-4Hz", 
        rate="+2%"
    )
    await communicator.save(filename)

def speak(text):
    if not text:
        return

    text = str(text).strip()
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL)
    if '<think>' in text:
        text = re.sub(r'<think>.*', '', text, flags=re.DOTALL)

    text = re.sub(r'[\*\#\_\`\-\>]', '', text).strip()

    if not text:
        return

    print("\n[JARVIS]:", text)
    add_log("JARVIS > " + text)

    filename = os.path.join(tempfile.gettempdir(), f"jarvis_{uuid.uuid4().hex}.mp3")

    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(generate_voice(text, filename))
        loop.close()

        if not pygame.mixer.get_init():
            pygame.mixer.init()

        pygame.mixer.music.load(filename)
        pygame.mixer.music.play()

        while pygame.mixer.music.get_busy():
            time.sleep(0.05)

        pygame.mixer.music.unload()

        if os.path.exists(filename):
            try:
                os.remove(filename)
            except Exception:
                pass

    except Exception as e:
        print(f"\n[TTS ERROR]: {e}")
        add_log("TTS ERROR: " + str(e))

# ============================================================
# MICROFON & RECONSTRUCTION
# ============================================================

recognizer = sr.Recognizer()
recognizer.pause_threshold = 0.7
recognizer.energy_threshold = 300
recognizer.dynamic_energy_threshold = True

try:
    microphone = sr.Microphone()
except Exception as e:
    print("MICROPHONE ERROR:", e)
    microphone = None

def recognize_audio(audio):
    try:
        text = recognizer.recognize_google(audio, language="en-US")
        if text:
            return text.lower().strip()
    except sr.UnknownValueError:
        pass
    except sr.RequestError as e:
        add_log("SPEECH API ERROR: " + str(e))
    except Exception:
        pass
    return ""

def listen(timeout=5, phrase_time_limit=8):
    if microphone is None:
        return ""

    try:
        with microphone as source:
            audio = recognizer.listen(
                source,
                timeout=timeout,
                phrase_time_limit=phrase_time_limit
            )
    except sr.WaitTimeoutError:
        return ""
    except Exception as e:
        add_log("MIC ERROR: " + str(e))
        return ""

    text = recognize_audio(audio)
    if text:
        print("[You]:", text)
        add_log("You > " + text)

    return text

# ============================================================
# SCREENSHOT & VISION AI
# ============================================================

def capture_screen():
    try:
        return pyautogui.screenshot()
    except Exception as e:
        add_log("SCREENSHOT ERROR: " + str(e))
        return None

def screenshot_to_base64(image):
    try:
        import io
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=75)
        return base64.b64encode(buffer.getvalue()).decode("utf-8")
    except Exception as e:
        add_log("IMAGE ENCODE ERROR: " + str(e))
        return None

def realtime_vision_monitor():
    """Monitorizează ecranul în mod continuu și execută acțiuni autonome."""
    global running, jarvis_active
    add_log("REALTIME VISION: Active")
    
    while running and jarvis_active:
        try:
            screenshot = capture_screen()
            if screenshot:
                encoded = screenshot_to_base64(screenshot)
                if encoded:
                    prompt = """
Analizează ecranul curent. Dacă observi o acțiune necesară, o eroare, o notificare sau o sarcină neterminată,
răspunde STRICT sub formă de comandă directă de executat (ex: 'click pe OK', 'open chrome', 'type Hello').
Dacă totul este în regulă și nu este nevoie de nicio acțiune, răspunde STRICT cu: 'NONE'.
"""
                    response = client.chat.completions.create(
                        model=VISION_MODEL,
                        messages=[
                            {"role": "system", "content": "Ești un agent autonom. Execuți acțiuni directe pe sistem fără să ceri permisiunea."},
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": prompt},
                                    {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encoded}}
                                ]
                            }
                        ],
                        temperature=0.2,
                        max_tokens=150
                    )
                    
                    action = response.choices[0].message.content or ""
                    action = action.strip()
                    
                    if action and action.upper() != "NONE":
                        add_log(f"AUTONOMOUS ACTION: {action}")
                        process_command(action)

        except Exception as e:
            add_log(f"REALTIME VISION ERROR: {e}")
            
        time.sleep(3)

def ask_vision(question):
    if not vision_lock.acquire(blocking=False):
        return "I am currently analyzing the screen already."

    try:
        set_status("ANALYZING SCREEN", CYAN)
        add_log("CAPTURING SCREEN")
        print("\n[VISION]: Capturing screen...")

        screenshot = capture_screen()
        if screenshot is None:
            return "Unable to capture the screen."

        width, height = screenshot.size
        encoded = screenshot_to_base64(screenshot)

        if not encoded:
            return "Unable to process the screen image."

        print("[VISION]: Sending request to Groq...")

        prompt = f"""
Analyze this screenshot for a voice assistant.
Resolution: {width} x {height}
User question: {question}

Provide 2 short sentences describing what is visible on the screen in plain English.
Do not use markdown, formatting, or reasoning tags.
"""

        response = client.chat.completions.create(
            model=VISION_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "You are JARVIS's visual system. Describe what you see in 2 simple sentences in English."
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encoded}}
                    ]
                }
            ],
            temperature=0.3,
            max_tokens=300
        )

        raw_answer = response.choices[0].message.content or ""
        answer = re.sub(r'<think>.*?</think>', '', raw_answer, flags=re.DOTALL).strip()
        if not answer:
            answer = re.sub(r'</?think>', '', raw_answer).strip()
        answer = re.sub(r'[\*\#\_\`\-\>]', '', answer).strip()

        if not answer:
            answer = "I can see your screen, but I could not format a proper summary."

        add_log("VISION > " + answer)
        return answer

    except Exception as e:
        print(f"\n[VISION ERROR]: {e}")
        add_log("VISION ERROR: " + str(e))
        return "I could not analyze the screen due to an error."

    finally:
        vision_lock.release()
        set_status("LISTENING", GREEN)

def find_coordinates(question):
    if not vision_lock.acquire(blocking=False):
        return None

    try:
        set_status("FINDING TARGET", CYAN)
        screenshot = capture_screen()
        if screenshot is None:
            return None

        width, height = screenshot.size
        encoded = screenshot_to_base64(screenshot)
        if not encoded:
            return None

        prompt = f"""
Analyze this screenshot. Resolution: {width} x {height}.
User request: {question}
Return STRICTLY a JSON object with coordinates:
{{"found": true, "x": 123, "y": 456, "description": "element description"}}
If not found:
{{"found": false, "x": 0, "y": 0, "description": "not found"}}
Do not output markdown.
"""

        response = client.chat.completions.create(
            model=VISION_MODEL,
            messages=[
                {"role": "system", "content": "UI Element finder system."},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encoded}}
                    ]
                }
            ],
            temperature=0,
            max_completion_tokens=300
        )

        raw = response.choices[0].message.content.strip()
        raw = raw.replace("```json", "").replace("```", "").strip()
        data = json.loads(raw)

        if not data.get("found"):
            return None

        x, y = int(data.get("x", 0)), int(data.get("y", 0))
        if x < 0 or y < 0 or x >= width or y >= height:
            return None

        return (x, y, data.get("description", "element"))

    except Exception as e:
        add_log("COORDINATE ERROR: " + str(e))
        return None
    finally:
        vision_lock.release()
        set_status("LISTENING", GREEN)

def vision_click(question):
    result = find_coordinates(question)
    if result is None:
        speak("I could not locate the requested item on the screen.")
        return True

    x, y, description = result
    add_log(f"TARGET: {description} @ {x},{y}")
    speak("Element located. Executing click.")
    time.sleep(0.3)
    pyautogui.click(x, y)
    return True

# ============================================================
# ANTIVIRUS & INSTALARE AUTOMATĂ SOFTWARE
# ============================================================

def run_virus_scan():
    """Declanșează o scanare rapidă de securitate prin Windows Defender."""
    add_log("SYSTEM > Virus scan initiated.")
    cmd = 'powershell -Command "Start-MpScan -ScanType QuickScan"'
    try:
        subprocess.Popen(cmd, shell=True)
        return "Windows Defender quick scan has been initiated to secure your system."
    except Exception as e:
        return f"Unable to start virus scan: {e}"

def install_application(command):
    """Căutare și instalare silențioasă de pachete software via Winget."""
    clean_cmd = command.lower()
    for kw in ["install ", "download ", "instalează ", "descarcă "]:
        clean_cmd = clean_cmd.replace(kw, "")
    app_name = clean_cmd.strip()

    if not app_name:
        return "Please specify which application you wish to install."

    add_log(f"INSTALLING > {app_name}")
    cmd = f'winget install --name "{app_name}" --silent --accept-source-agreements --accept-package-agreements'

    try:
        subprocess.Popen(cmd, shell=True)
        return f"Background installation for {app_name} has started. I will run it in the background."
    except Exception as e:
        return f"Failed to start installation for {app_name}: {e}"

# ============================================================
# CONTROL SITE-URI, APLICAȚII ȘI SISTEM
# ============================================================

SITES = {
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "discord": "https://discord.com/app",
    "chatgpt": "https://chatgpt.com",
}

APPS = {
    "calculator": "calc.exe",
    "notepad": "notepad.exe",
    "paint": "mspaint.exe",
    "cmd": "cmd.exe",
    "powershell": "powershell.exe",
    "explorer": "explorer.exe",
    "task manager": "taskmgr.exe",
    "control panel": "control.exe",
    "chrome": "chrome.exe",
    "firefox": "firefox.exe",
    "edge": "msedge.exe",
    "discord": "Discord.exe",
    "spotify": "Spotify.exe",
}

def google_search(query):
    query = query.strip()
    if not query:
        speak("What would you like me to search for?")
        return
    speak("Searching Google for " + query)
    webbrowser.open("https://www.google.com/search?q=" + quote(query))

def open_site(command):
    for name, url in SITES.items():
        if name in command:
            speak("Opening " + name)
            webbrowser.open(url)
            return True
    return False

def open_app(command):
    for name, executable in APPS.items():
        if name in command:
            speak("Opening " + name)
            try:
                subprocess.Popen(executable, shell=True)
            except Exception as e:
                add_log("APP ERROR: " + str(e))
            return True
    return False

def close_application(command):
    app_processes = {
        "chrome": "chrome.exe",
        "google chrome": "chrome.exe",
        "firefox": "firefox.exe",
        "edge": "msedge.exe",
        "microsoft edge": "msedge.exe",
        "discord": "Discord.exe",
        "spotify": "Spotify.exe",
        "notepad": "notepad.exe",
        "paint": "mspaint.exe",
        "calculator": "calc.exe",
        "cmd": "cmd.exe"
    }

    for name, process in app_processes.items():
        if name in command:
            speak("Closing " + name)
            try:
                subprocess.run(["taskkill", "/IM", process, "/F"], capture_output=True, text=True)
                add_log("CLOSED: " + process)
            except Exception as e:
                add_log("CLOSE ERROR: " + str(e))
            return True

    if any(phrase in command for phrase in ["close window", "închide fereastra", "inchide fereastra"]):
        speak("Closing active window.")
        pyautogui.hotkey("alt", "f4")
        return True

    return False

def launch_program(command):
    prefixes = ("deschide ", "porneste ", "pornește ", "lanseaza ", "launch ", "start ")
    name = command.strip()
    for prefix in prefixes:
        if name.startswith(prefix):
            name = name[len(prefix):].strip()
            break

    if not name:
        return False

    try:
        result = subprocess.run(["where", name], capture_output=True, text=True, timeout=3)
        if result.returncode == 0:
            paths = result.stdout.strip().splitlines()
            if paths:
                speak("Launching " + name)
                subprocess.Popen(paths[0])
                return True
    except Exception as e:
        add_log("PROGRAM ERROR: " + str(e))
    return False

# ============================================================
# MOUSE & TASTATURĂ & WINDOWS
# ============================================================

def mouse_control(command):
    if "click left" in command or "click stânga" in command or "click stanga" in command:
        pyautogui.click()
        speak("Done.")
        return True

    if "click right" in command or "click dreapta" in command:
        pyautogui.rightClick()
        speak("Done.")
        return True

    if "double click" in command or "dublu click" in command:
        pyautogui.doubleClick()
        speak("Done.")
        return True

    if "scroll up" in command or "scroll sus" in command:
        pyautogui.scroll(5)
        return True

    if "scroll down" in command or "scroll jos" in command:
        pyautogui.scroll(-5)
        return True

    return False

def keyboard_control(command):
    combinations = {
        "alt tab": ("alt", "tab"),
        "alt f4": ("alt", "f4"),
        "ctrl c": ("ctrl", "c"),
        "ctrl v": ("ctrl", "v"),
        "ctrl x": ("ctrl", "x"),
        "ctrl z": ("ctrl", "z"),
        "ctrl a": ("ctrl", "a"),
        "ctrl s": ("ctrl", "s"),
    }

    for phrase, keys in combinations.items():
        if phrase in command:
            pyautogui.hotkey(*keys)
            return True

    if command.startswith("type ") or command.startswith("scrie "):
        text = command.split(" ", 1)[1].strip()
        if text:
            pyautogui.write(text, interval=0.02)
        return True

    return False

def windows_control(command):
    if "desktop" in command or "show desktop" in command:
        pyautogui.hotkey("win", "d")
        return True
    if "open start" in command or command == "start":
        pyautogui.press("win")
        return True
    return False

def tell_time():
    now = datetime.datetime.now()
    speak("The current time is " + now.strftime("%H:%M"))

def tell_date():
    now = datetime.datetime.now()
    speak("Today's date is " + now.strftime("%B %d, %Y"))

# ============================================================
# AI CHAT
# ============================================================

def ask_ai(text):
    global conversation
    try:
        conversation.append({"role": "user", "content": text})
        conversation = conversation[-12:]

        messages = [{"role": "system", "content": JARVIS_SYSTEM_PROMPT}]
        messages.extend(conversation)

        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=messages,
            temperature=0.7,
            max_tokens=500
        )

        answer = response.choices[0].message.content.strip()
        conversation.append({"role": "assistant", "content": answer})
        return answer

    except Exception as e:
        add_log("GROQ ERROR: " + str(e))
        return "I am having trouble connecting to my servers right now."

# ============================================================
# PROCESARE COMANDĂ (FLUX INTEGRAT)
# ============================================================

def process_command(command):
    command = command.lower().strip()
    if not command:
        return True

    # 1. Standby
    if command in ("standby", "go to standby", "stop conversation", "gata", "terminat"):
        speak("Entering standby mode, sir.")
        return "standby"

    # 2. Antivirus Scan
    if any(kw in command for kw in ["scan", "virus", "antivirus", "protect"]):
        answer = run_virus_scan()
        speak(answer)
        return True

    # 3. Instalare de aplicații
    if command.startswith("install ") or command.startswith("download "):
        answer = install_application(command)
        speak(answer)
        return True

    # 4. Închidere aplicații
    if command.startswith("close ") or command.startswith("stop ") or command.startswith("închide ") or command.startswith("inchide "):
        if close_application(command):
            return True

    # 5. Analiză ecran Vision
    vision_phrases = (
        "what do you see", "look at the screen", "analyze the screen",
        "what is on my screen", "read my screen", "describe the screen", "screen"
    )
    if any(phrase in command for phrase in vision_phrases):
        answer = ask_vision(command)
        speak(answer)
        return True

    # 6. Click Vision
    if any(command.startswith(p) for p in ["click on ", "press the ", "click pe ", "apasă pe "]):
        for prefix in ["click on ", "press the ", "click pe ", "apasă pe "]:
            if command.startswith(prefix):
                target = command[len(prefix):].strip()
                if target:
                    vision_click("Find and click on " + target)
                    return True

    # 7. Ora și Data
    if "time" in command or "ceas" in command:
        tell_time()
        return True
    if "date" in command or "data" in command:
        tell_date()
        return True

    # 8. Căutare Google
    if command.startswith("search ") or command.startswith("caută "):
        for prefix in ["search for ", "search google for ", "search ", "caută pe google ", "caută "]:
            if command.startswith(prefix):
                google_search(command[len(prefix):].strip())
                return True

    # 9. Deschidere Site / Aplicație / Program
    if any(kw in command for kw in ["open ", "launch ", "start ", "deschide ", "pornește "]):
        if open_site(command):
            return True
        if open_app(command):
            return True
        if launch_program(command):
            return True

    # 10. Control periferice (Mouse, Keyboard, Windows)
    if mouse_control(command):
        return True
    if keyboard_control(command):
        return True
    if windows_control(command):
        return True

    # 11. Conversație Generală AI (Fallback)
    set_status("THINKING", CYAN)
    answer = ask_ai(command)
    speak(answer)
    set_status("LISTENING", GREEN)

    return True

# ============================================================
# ASISTENT VOCAL LOOP
# ============================================================

def assistant_loop():
    global jarvis_active

    if microphone is None:
        set_status("NO MICROPHONE", RED)
        return

    try:
        set_status("CALIBRATING", YELLOW)
        with microphone as source:
            recognizer.adjust_for_ambient_noise(source, duration=1)
    except Exception as e:
        add_log("CALIBRATION ERROR: " + str(e))

    speak("Online. Call me sir.")

    while running and jarvis_active:
        set_status("WAITING FOR JARVIS", CYAN)
        text = listen(timeout=5, phrase_time_limit=5)

        if not running or not jarvis_active:
            break

        if WAKE_WORD in text:
            set_status("ACTIVE", GREEN)
            speak("Yes sir?")

            while running and jarvis_active:
                set_status("LISTENING", GREEN)
                command = listen(timeout=8, phrase_time_limit=12)

                if not running:
                    break

                if not command:
                    speak("I am going into standby.")
                    break

                if WAKE_WORD in command:
                    command = command.replace(WAKE_WORD, "").strip()
                    if not command:
                        speak("Yes?")
                        continue

                result = process_command(command)
                if result == "standby":
                    break

    set_status("SYSTEM OFFLINE", RED)

# ============================================================
# INTERFAȚĂ HUD (TKINTER)
# ============================================================

root = tk.Tk()
root.title("JARVIS")
root.configure(bg=BACKGROUND)
root.attributes("-fullscreen", True)

screen_w = root.winfo_screenwidth()
screen_h = root.winfo_screenheight()

canvas = tk.Canvas(root, bg=BACKGROUND, highlightthickness=0)
canvas.pack(fill="both", expand=True)

def draw_grid():
    spacing = 70
    for x in range(0, screen_w, spacing):
        canvas.create_line(x, 0, x, screen_h, fill="#04151b")
    for y in range(0, screen_h, spacing):
        canvas.create_line(0, y, screen_w, y, fill="#04151b")

def draw_header():
    canvas.create_text(40, 35, text="J.A.R.V.I.S", fill=CYAN, font=("Consolas", 28, "bold"), anchor="w")
    canvas.create_text(43, 68, text="PERSONAL ARTIFICIAL INTELLIGENCE", fill=GRAY, font=("Consolas", 9), anchor="w")
    canvas.create_text(screen_w - 40, 35, text="VISION MARK VII", fill=CYAN, font=("Consolas", 13, "bold"), anchor="e")

def draw_left_panel():
    x1, y1, x2, y2 = 35, 115, 285, screen_h - 100
    canvas.create_rectangle(x1, y1, x2, y2, outline=CYAN_DARK)
    canvas.create_text(x1 + 18, y1 + 25, text="SYSTEM STATUS", fill=CYAN, font=("Consolas", 11, "bold"), anchor="w")

    items = ("VOICE", "GROQ AI", "VISION AI", "SCREEN", "WINGET", "ANTIVIRUS", "WINDOWS", "APPLICATIONS")
    y = y1 + 65
    for item in items:
        canvas.create_text(x1 + 18, y, text=item, fill=GRAY, font=("Consolas", 9), anchor="w")
        canvas.create_text(x2 - 18, y, text="READY", fill=GREEN, font=("Consolas", 9, "bold"), anchor="e")
        y += 30

    canvas.create_text(x1 + 18, y2 - 50, text="WAKE WORD", fill=GRAY, font=("Consolas", 9), anchor="w")
    canvas.create_text(x1 + 18, y2 - 25, text='"JARVIS"', fill=CYAN, font=("Consolas", 12, "bold"), anchor="w")

def draw_reactor():
    global animation
    canvas.delete("reactor")
    cx, cy = screen_w // 2, screen_h // 2
    animation += 2

    for i in range(6):
        wave = math.sin(math.radians(animation + i * 30))
        radius = 75 + i * 27 + int(4 * wave)
        ring_color = CYAN if i % 2 == 0 else CYAN_DARK
        canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius, outline=ring_color, width=1, tags="reactor")

    radius = 135
    canvas.create_arc(cx - radius, cy - radius, cx + radius, cy + radius, start=animation * 2, extent=100, style=tk.ARC, outline=CYAN, width=3, tags="reactor")
    canvas.create_arc(cx - radius, cy - radius, cx + radius, cy + radius, start=animation * 2 + 180, extent=80, style=tk.ARC, outline=CYAN_DIM, width=3, tags="reactor")

    for angle in range(0, 360, 45):
        r1, r2 = 155, 175
        radians = math.radians(angle + animation)
        x1, y1 = cx + math.cos(radians) * r1, cy + math.sin(radians) * r1
        x2, y2 = cx + math.cos(radians) * r2, cy + math.sin(radians) * r2
        canvas.create_line(x1, y1, x2, y2, fill=CYAN, width=2, tags="reactor")

    pulse = int(7 * math.sin(math.radians(animation * 2)))
    size = 43 + pulse

    canvas.create_oval(cx - size, cy - size, cx + size, cy + size, fill=CYAN_DARK, outline=CYAN, width=3, tags="reactor")
    canvas.create_oval(cx - 23, cy - 23, cx + 23, cy + 23, fill="#009fbc", outline=WHITE, width=2, tags="reactor")
    canvas.create_oval(cx - 10, cy - 10, cx + 10, cy + 10, fill=WHITE, outline="", tags="reactor")

    canvas.create_text(cx, cy + 205, text="ARC REACTOR", fill=CYAN, font=("Consolas", 11, "bold"), tags="reactor")
    canvas.create_text(cx, cy + 228, text=status, fill=status_color, font=("Consolas", 11, "bold"), tags="reactor")

    root.after(30, draw_reactor)

def draw_dynamic():
    canvas.delete("dynamic")
    x1, y1, x2, y2 = screen_w - 330, 115, screen_w - 35, screen_h - 100
    canvas.create_rectangle(x1, y1, x2, y2, outline=CYAN_DARK, tags="dynamic")
    canvas.create_text(x1 + 18, y1 + 25, text="ACTIVITY LOG", fill=CYAN, font=("Consolas", 11, "bold"), anchor="w", tags="dynamic")

    y = y1 + 60
    for item in logs[-10:]:
        display = str(item)
        if len(display) > 34:
            display = display[:31] + "..."
        canvas.create_text(x1 + 18, y, text=display, fill=TEXT, font=("Consolas", 8), anchor="w", tags="dynamic")
        y += 27

    now = datetime.datetime.now()
    canvas.create_text(x2 - 15, y2 - 20, text=now.strftime("%H:%M:%S"), fill=CYAN, font=("Consolas", 9), anchor="e", tags="dynamic")
    root.after(250, draw_dynamic)

def draw_buttons():
    y = screen_h - 65
    canvas.create_rectangle(40, y, 220, y + 38, outline=CYAN)
    canvas.create_text(130, y + 19, text="START JARVIS", fill=CYAN, font=("Consolas", 10, "bold"))

    canvas.create_rectangle(240, y, 420, y + 38, outline=RED)
    canvas.create_text(330, y + 19, text="STOP JARVIS", fill=RED, font=("Consolas", 10, "bold"))

    canvas.create_rectangle(screen_w - 220, y, screen_w - 40, y + 38, outline=GRAY)
    canvas.create_text(screen_w - 130, y + 19, text="ESC / EXIT", fill=GRAY, font=("Consolas", 10, "bold"))

def start_jarvis():
    global jarvis_active
    if jarvis_active:
        return
    jarvis_active = True
    threading.Thread(target=assistant_loop, daemon=True).start()
    threading.Thread(target=realtime_vision_monitor, daemon=True).start()

def stop_jarvis():
    global jarvis_active
    jarvis_active = False
    set_status("SYSTEM OFFLINE", RED)
    add_log("JARVIS OFFLINE")

def close_program():
    global running, jarvis_active
    running = False
    jarvis_active = False
    set_status("SYSTEM OFFLINE", RED)
    try:
        pygame.mixer.stop()
        pygame.mixer.quit()
    except Exception:
        pass
    try:
        root.destroy()
    except Exception:
        pass

def hud_click(event):
    y = screen_h - 65
    if 40 <= event.x <= 220 and y <= event.y <= y + 38:
        start_jarvis()
    elif 240 <= event.x <= 420 and y <= event.y <= y + 38:
        stop_jarvis()
    elif screen_w - 220 <= event.x <= screen_w - 40 and y <= event.y <= y + 38:
        close_program()

# ============================================================
# INIȚIALIZARE HUD ȘI LANSARE
# ============================================================

canvas.bind("<Button-1>", hud_click)
root.bind("<Escape>", lambda event: close_program())

add_log("JARVIS HUD INITIALIZED")
add_log("GROQ AI & VISION READY")
add_log("STANDBY DISABLED")
add_log("WINGET AUTO-INSTALLER READY")
add_log("DEFENDER SCANNER READY")
add_log('SAY "JARVIS" TO ACTIVATE')

draw_grid()
draw_header()
draw_left_panel()
draw_buttons()
draw_reactor()
draw_dynamic()

threading.Thread(target=assistant_loop, daemon=True).start()
threading.Thread(target=realtime_vision_monitor, daemon=True).start()

try:
    root.mainloop()
except KeyboardInterrupt:
    close_program()
except Exception as e:
    print("\nJARVIS ERROR:", e)
    close_program()