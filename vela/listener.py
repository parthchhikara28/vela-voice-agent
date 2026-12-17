import collections
import queue
import time

import numpy as np
import sounddevice as sd
import torch
from silero_vad import load_silero_vad

SAMPLE_RATE = 16000
FRAME = 512                              # the VAD needs exactly 512 samples at a time
FRAME_MS = FRAME * 1000 / SAMPLE_RATE    # = 32 milliseconds per slice


class Listener:
    def __init__(self, silence_ms=700, threshold=0.5, start_frames=4, max_seconds=20):
        self.silence_frames = int(silence_ms / FRAME_MS)   # how many quiet slices mean "done"
        self.threshold = threshold                         # score needed to count as a voice
        self.start_frames = start_frames                   # voice slices in a row to count as "started"
        self.max_frames = int(max_seconds * 1000 / FRAME_MS)
        self.vad = load_silero_vad()
        self.q = queue.Queue()                             # microphone slices wait here
        self.stream = None
        self.last_voice_time = None

    def _on_audio(self, indata, frames, time_info, status):
        """The microphone calls this by itself, many times a second."""
        self.q.put(indata[:, 0].copy())

    def start(self):
        self.stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                     blocksize=FRAME, callback=self._on_audio)
        self.stream.start()

    def stop(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None

    def flush(self):
        """Throw away any sound that piled up (like Vela's own voice)."""
        while True:
            try:
                self.q.get_nowait()
            except queue.Empty:
                break
        self.vad.reset_states()

    def speech_prob(self, frame):
        """Score one slice of sound from 0 (not a voice) to 1 (definitely a voice)."""
        with torch.no_grad():
            return float(self.vad(torch.from_numpy(frame), SAMPLE_RATE).item())

    def listen(self):
        """Wait until someone talks and then stops. Returns (audio, time of last voice)."""
        self.vad.reset_states()
        preroll = collections.deque(maxlen=10)   # the rewind buffer, about 0.3 seconds
        frames = []
        speaking = False
        voiced_run = 0
        silence_run = 0

        while True:
            try:
                frame = self.q.get(timeout=0.5)  # timeout lets Ctrl+C work on Windows
            except queue.Empty:
                continue
            now = time.perf_counter()
            is_voice = self.speech_prob(frame) >= self.threshold

            if not speaking:                      # IDLE: waiting for a voice
                preroll.append(frame)
                voiced_run = voiced_run + 1 if is_voice else 0
                if voiced_run >= self.start_frames:
                    speaking = True               # -> LISTENING
                    frames = list(preroll)
                    silence_run = 0
                    self.last_voice_time = now
            else:                                 # LISTENING: recording the voice
                frames.append(frame)
                if is_voice:
                    silence_run = 0
                    self.last_voice_time = now
                else:
                    silence_run += 1
                if silence_run >= self.silence_frames or len(frames) >= self.max_frames:
                    return np.concatenate(frames), self.last_voice_time