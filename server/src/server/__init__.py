import ollama
import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel
import torch
from silero_vad import load_silero_vad
from kokoro import KPipeline
vad = load_silero_vad()
asr = WhisperModel("base.en", compute_type="int8")
tts = KPipeline(lang_code="a")   # "a" = American English

def heard_interrupt(duration, need_ms=300):
    speech_ms = 0
    with sd.InputStream(samplerate=16000, channels=1, dtype="float32", blocksize=512) as mic:
        for _ in range(int(duration / 0.032) + 1):
            data, _ = mic.read(512)
            if vad(torch.from_numpy(data.flatten()), 16000).item() > 0.5:
                speech_ms += 32
                if speech_ms >= need_ms:
                    return True
            else:
                speech_ms = 0
    return False

def speak(text):
    for _, _, audio in tts(text, voice="af_heart"):
        sd.play(audio, 24000)
        if heard_interrupt(len(audio) / 24000):
            sd.stop()
            return True     # interrupted
    return False

def listen(max_seconds=15, silence_ms=800, threshold=0.01):
    input("[Enter, then speak]")
    block = 512
    frames, silent_ms, heard = [], 0, False
    with sd.InputStream(samplerate=16000, channels=1, dtype="float32", blocksize=block) as mic:
        for _ in range(int(max_seconds / 0.032)):
            data, _ = mic.read(block)
            frames.append(data.copy())
            loud = vad(torch.from_numpy(data.flatten()), 16000).item() > 0.5
            if loud:
                heard, silent_ms = True, 0
            elif heard:
                silent_ms += 32
            if heard and silent_ms >= silence_ms:
                break
    audio = np.concatenate(frames).flatten()
    segments, _ = asr.transcribe(audio, language="en")
    return " ".join(s.text for s in segments).strip()

def main():
    history = [{"role": "system", "content":
        "You are uh-le ray, a cheerful little desk companion. Reply in 1-2 short sentences."}]
    while True:
        text = listen()
        print("you>", text)
        if text.lower().strip(" .!?,") in ("quit", "exit", "goodbye"):
            break
        history.append({"role": "user", "content": text})
        reply, buf, spoken = "", "", ""
        interrupted = False
        print("alere> ", end="", flush=True)
        for chunk in ollama.chat(model="llama3.2:3b", messages=history, stream=True):
            piece = chunk["message"]["content"]
            print(piece, end="", flush=True)
            reply += piece
            buf += piece
            if buf.rstrip().endswith((".", "!", "?")):
                if speak(buf):
                    interrupted = True
                    print(" [interrupted]")
                    break           # only stops the reply, not the whole program
                spoken += buf
                buf = ""
        if not interrupted and buf.strip():
            if speak(buf):
                interrupted = True
                print(" [interrupted]")
            else:
                spoken += buf
        print()
        if interrupted:
            spoken += " [user interrupted]"
        history.append({"role": "assistant", "content": spoken.strip()})
