"""Kettle's hearing: a small program of its own, so that a hard-working speech model never makes him stutter.

It opens the microphone only between "listen" and the end of your sentence. Speech becomes words on this PC (Whisper small.en, in
models/); no sound is written to disk or sent anywhere. It waits for you without the speech model and with the microphone closed (40 MB);
unused for two minutes after a sentence, it ends to give the model's memory back, and hearing.py starts it afresh.

In, one line each:  {"do": "listen", "hints": "names he may hear"}   {"do": "enough"}   {"do": "never mind"}
Out, one line each: {"on": true} (sound is really coming in)   {"loud": 0..1, "spoke": have you begun?}   {"writing": true}   {"heard": "words", "sure": true}   {"nothing": "why"}"""

from __future__ import annotations

import ctypes
import json
import msvcrt
import os
import queue
import sys
import threading
import time
import wave
from ctypes import wintypes
from pathlib import Path

RATE, STEP = 16000, 480  # 30 ms at a time
LEAST, SHORT, LONG, WAIT, MOST = .015, .9, 1.7, 6.0, 90.0  # how loud speech is at least; the pause that ends a short sentence and a longer one; waiting for the first word; longest
MODEL = Path(__file__).resolve().parents[1] / "models" / "whisper-small.en"
IDLE = 120.0
kernel32 = ctypes.WinDLL("kernel32")


class Take:
    """One sentence being spoken. Decides when you are done; knows nothing of microphones."""

    def __init__(self) -> None:
        self.parts, self.quiet, self.t, self.spoke, self.last, self.pauses, self.start = [], [], 0.0, 0.0, 0.0, 0, None

    def add(self, part, loud: float) -> str:
        """'' go on, 'pause' perhaps done, 'done', or 'silence' when nothing was said at all."""
        long = len(part) / RATE
        self.parts.append(part)
        self.t += long
        self.quiet = (self.quiet + [loud])[-100:]
        floor = sorted(self.quiet)[len(self.quiet) // 10]  # the room itself, in the gaps between words
        if loud >= max(LEAST, min(floor * 2.5, .08)) or loud > .15:
            if self.start is None:
                self.start = max(0, len(self.parts) - 12)
            elif self.t - self.last > .4:
                self.pauses += 1
            self.spoke, self.last = self.spoke + long, self.t
        if self.t >= MOST:
            return "done" if self.start is not None else "silence"
        if self.start is None:
            return "silence" if self.t >= WAIT else ""
        still = self.t - self.last
        if still >= (SHORT if self.spoke < 2.2 and not self.pauses else LONG):
            return "done"
        return "pause" if still >= .3 else ""

    def sound(self):
        import numpy as np
        return np.concatenate(self.parts[self.start or 0:]) if self.parts else np.zeros(0, "float32")


class Writer(threading.Thread):
    """Turns sound into words, one piece at a time. The model is loaded once, while you are still talking."""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.jobs, self.model = queue.Queue(), None

    def write(self, sound, hints: str) -> "queue.Queue":
        answer = queue.Queue()
        self.jobs.put((sound, hints, answer))
        return answer

    def run(self) -> None:
        fault = ""
        try:
            os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
            if not (MODEL / "model.bin").is_file():
                raise FileNotFoundError("The speech model is not on this PC.")
            import onnxruntime
            from faster_whisper import WhisperModel
            onnxruntime.disable_telemetry_events()
            self.model = WhisperModel(str(MODEL), device="cpu", compute_type="int8", cpu_threads=6, num_workers=1, local_files_only=True)
        except Exception as e:
            fault = str(e) if isinstance(e, FileNotFoundError) else "The speech model could not start."
            print(repr(e), file=sys.stderr)
        while True:
            sound, hints, answer = self.jobs.get()
            while not self.jobs.empty():  # you went on talking: only the newest is still wanted
                sound, hints, answer = self.jobs.get()
            if fault:
                answer.put(("", False, fault))
                continue
            try:
                more = {"initial_prompt": hints} if hints else {}
                got = list(self.model.transcribe(sound, language="en", beam_size=5, condition_on_previous_text=False, vad_filter=True, vad_parameters={"min_silence_duration_ms": 500}, **more)[0])
                words = " ".join(s.text.strip() for s in got).strip()
                answer.put((words, bool(got) and all(s.avg_logprob > -.75 and s.no_speech_prob < .6 for s in got), "" if words else "I didn't catch any words."))
            except Exception as e:
                print(repr(e), file=sys.stderr)
                answer.put(("", False, "I couldn't turn that into words."))


looked = None  # when Windows was last asked which microphones there are


def sounds():
    """The sound library, with the microphones that are there now: it looks only when it starts, and he may have waited for hours since."""
    global looked
    import sounddevice as sd
    if looked and time.monotonic() - looked > 2:
        sd._terminate()
        sd._initialize()
    looked = time.monotonic()
    return sd


def microphone(put):
    """Opens it and hands over what it hears. Returns how to close it."""
    sd = sounds()
    stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=STEP, callback=lambda data, *_: put(data[:, 0].copy()))
    stream.start()
    return lambda: (stream.stop(), stream.close())


def recording(file: str):
    """For the checks: a sound file instead of the microphone, at the speed of real speech, then silence."""
    def source(put):
        import numpy as np
        with wave.open(file, "rb") as w:
            sound = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype("float32") / 32768
        go = threading.Event()

        def play():
            start, i = time.perf_counter(), 0
            while not go.is_set():
                part = sound[i * STEP:(i + 1) * STEP]
                put(part if len(part) == STEP else np.zeros(STEP, "float32"))
                i += 1
                time.sleep(max(0, start + i * STEP / RATE - time.perf_counter()))
        threading.Thread(target=play, daemon=True).start()
        return go.set
    return source


def full_speed() -> None:
    """Windows slows down programs without a window. You are waiting for this one: a fifth faster."""
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetProcessInformation(wintypes.HANDLE(kernel32.GetCurrentProcess()), 4, (wintypes.DWORD * 3)(1, 1, 0), 12)


def light() -> None:
    """Before anything large is loaded. Left alone, these libraries reserve 3 GB for him and keep spinning after a sentence; so it is 0.4 GB, just as fast, and still."""
    os.environ.update(CT2_USE_MKL="0", OPENBLAS_NUM_THREADS="1", KMP_BLOCKTIME="0")


def main(source=microphone) -> None:
    light()
    full_speed()
    out, orders, sound = sys.stdout, queue.Queue(), queue.Queue()

    def say(**what) -> None:
        out.write(json.dumps(what) + "\n")
        out.flush()

    def read() -> None:
        """Looks whether there is an order, and never waits inside a read: that would keep Windows from loading the speech model meanwhile."""
        pipe, there, rest = wintypes.HANDLE(msvcrt.get_osfhandle(0)), wintypes.DWORD(), b""
        while kernel32.PeekNamedPipe(pipe, None, 0, None, ctypes.byref(there), None):
            if not there.value:
                time.sleep(.02)
                continue
            *lines, rest = (rest + os.read(0, there.value)).split(b"\n")
            for line in lines:
                try:
                    orders.put(json.loads(line))
                except ValueError:
                    pass
        orders.put({"do": "end"})  # Kettle is gone

    threading.Thread(target=read, daemon=True).start()
    try:  # what takes long to load is there before you press the key
        import numpy as np
        if source is microphone:
            sounds()
    except Exception as e:
        print(repr(e), file=sys.stderr)  # told when you speak to him
    writer = Writer()
    while True:
        try:
            order = orders.get(timeout=IDLE if writer.is_alive() else None)
        except queue.Empty:
            return
        if order.get("do") == "end":
            return
        if order.get("do") != "listen":
            continue
        hints, take, early, shut, told, on = str(order.get("hints", ""))[:600], Take(), None, None, 0.0, False
        while not sound.empty():
            sound.get()
        try:
            import numpy as np
            shut = source(sound.put)
            state, heard = "", time.monotonic()
            while state not in ("done", "silence"):
                try:
                    order = orders.get_nowait()
                    if order.get("do") == "end":
                        return
                    state = {"enough": "done", "never mind": "stop"}.get(order.get("do"), state)
                    if state in ("done", "stop"):
                        break
                except queue.Empty:
                    pass
                try:
                    part = sound.get(timeout=.1)
                except queue.Empty:
                    if time.monotonic() - heard > 3:
                        raise OSError("the microphone went quiet")
                    continue
                heard = time.monotonic()
                if not on:  # not when it opens: Windows says so .3 s before any sound comes, and those words would be lost
                    on = True
                    say(on=True)
                    if not writer.is_alive():  # only now: loading the model at the same time as the microphone made you wait longer before you could talk
                        writer.start()
                loud = float(np.sqrt(np.mean(part * part)))
                state = take.add(part, loud)
                if state == "pause" and (not early or early[0] != take.last):  # probably done: begin already
                    early = take.last, writer.write(take.sound(), hints)
                if take.t - told > .05:
                    told = take.t
                    say(loud=round(min(1.0, loud * 9), 2), spoke=take.start is not None)
        except Exception as e:
            print(repr(e), file=sys.stderr)
            say(nothing="I can't use the microphone. Is it plugged in, and allowed in Windows Settings?")
            continue
        finally:
            if shut:
                try:
                    shut()
                except Exception as e:
                    print(repr(e), file=sys.stderr)
        if state == "stop":
            say(nothing="")
        elif take.start is None:
            say(nothing="I didn't hear anything.")
        else:
            say(writing=True)
            answer = early[1] if early and early[0] == take.last else writer.write(take.sound(), hints)
            words, sure, why = None, False, ""
            while words is None:
                try:
                    words, sure, why = answer.get(timeout=.05)
                except queue.Empty:
                    try:
                        order = orders.get_nowait()
                    except queue.Empty:
                        continue
                    if order.get("do") == "end":
                        return
                    if order.get("do") == "never mind":
                        words = why = ""
            say(heard=words, sure=sure) if words else say(nothing=why)


if __name__ == "__main__":
    if len(sys.argv) > 3:  # for the checks: a shorter time until it rests
        IDLE = float(sys.argv[3])
    main(recording(sys.argv[2]) if sys.argv[1:2] == ["--from"] else microphone)
