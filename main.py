
import json
import queue
import sounddevice as sd
import pyttsx3
from vosk import Model, KaldiRecognizer

MODEL_PATH = "model"
SAMPLE_RATE = 16000
WAKE_WORD = "selam"

audio_queue = queue.Queue()

print("JARVIS yukleniyor...")

model = Model(MODEL_PATH)
recognizer = KaldiRecognizer(model, SAMPLE_RATE)

speaker = pyttsx3.init()
speaker.setProperty("rate", 165)

def speak(text):
    print("JARVIS:", text)
    speaker.say(text)
    speaker.runAndWait()

def audio_callback(indata, frames, time, status):
    audio_queue.put(bytes(indata))

speak("Jarvis hazir.")

print("\nJARVIS aktif. Selam demeni bekliyorum...\n")

with sd.RawInputStream(
    samplerate=SAMPLE_RATE,
    blocksize=4000,
    dtype="int16",
    channels=1,
    callback=audio_callback
):
    while True:
        data = audio_queue.get()

        if recognizer.AcceptWaveform(data):
            result = json.loads(recognizer.Result())
            text = result.get("text", "").lower().strip()

            if text:
                print("Algilanan:", text)

                words = text.split()

                if WAKE_WORD in words:
                    speak("Efendim?")
