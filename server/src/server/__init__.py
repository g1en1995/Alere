import ollama
import subprocess
import sounddevice as sd
from faster_whisper import WhisperModel
asr = WhisperModel("base.en", compute_type="int8")

def listen(seconds=5):
    input("[Enter, then speak]")
    audio = sd.rec(int(seconds * 16000), samplerate=16000, channels=1, dtype="float32")
    sd.wait()
    segments, _ = asr.transcribe(audio.flatten(), language="en")
    return " ".join(s.text for s in segments).strip()

def main():
    history = [{"role": "system", "content":
        "You are uh-le ray, a cheerful little desk companion. Reply in 1-2 short sentences."}]
    while True:
        text = listen()
        print("you>", text)
        if text == "quit":
            break
        history.append({"role": "user", "content": text})
        reply, buf = "", ""
        print("alere> ", end="", flush=True)
        for chunk in ollama.chat(model="llama3.2:3b", messages=history, stream=True):
            piece = chunk["message"]["content"]
            print(piece, end="", flush=True)
            reply += piece
            buf += piece
            if buf.rstrip().endswith((".", "!", "?")):
                subprocess.run(["say", buf])
                buf = ""
        if buf.strip():
            subprocess.run(["say", buf])
        print()
        history.append({"role": "assistant", "content": reply})

