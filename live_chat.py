import sys
import time
import uuid

import sounddevice as sd

from vela import audio_io
from vela.agent.agent import respond
from vela.listener import Listener
from vela.providers import stt, tts
from vela.telemetry import TurnTrace

# python live_chat.py 500   -> use 500 ms of silence to decide you're done
SILENCE_MS = int(sys.argv[1]) if len(sys.argv) > 1 else 700

call_id = uuid.uuid4().hex[:8]
history = []

print("Loading the ears (please wait)...")
stt.load()
listener = Listener(silence_ms=SILENCE_MS)
listener.start()
print(f"Ready. Just talk. (patience = {SILENCE_MS} ms)  Press Ctrl+C to stop.\n")

try:
    while True:
        print("[LISTENING]")
        audio, last_voice = listener.listen()            # waits until you finish talking

        trace = TurnTrace(call_id=call_id)
        trace.t0 = last_voice                            # stopwatch starts at your LAST word
        trace.marks["audio_end"] = 0.0
        trace.mark("eos_detected")                       # Vela decided "they're done"
        print("[THINKING]")

        text = stt.transcribe(audio)
        trace.mark("stt_done")
        if not text:
            print("(heard a noise, no words)\n")
            listener.flush()
            continue
        print(f"You said: {text}")

        reply = respond(history, text, trace)
        print(f"Vela:     {reply}")

        samples, rate = tts.synthesize(reply)
        trace.mark("tts_done")

        print("[SPEAKING]")
        trace.mark("audio_start")                        # first sound you can hear
        audio_io.play(samples, rate)
        trace.emit()

        m = trace.marks
        print("\n  --- how long each part took ---")
        print(f"  patience wait (is she done?): {m['eos_detected']:.2f}s")
        print(f"  ears (speech to words):       {m['stt_done'] - m['eos_detected']:.2f}s")
        print(f"  brain (thinking):             {m['llm_done'] - m['stt_done']:.2f}s")
        print(f"  mouth (make the voice):       {m['tts_done'] - m['llm_done']:.2f}s")
        print(f"  TOTAL silence you felt:       {m['audio_start']:.2f}s")
        print(f"  tools used: {[t['name'] for t in trace.tool_calls]}\n")

        sd.wait()                                        # let Vela finish talking
        time.sleep(0.3)
        listener.flush()                                 # forget anything heard meanwhile

except KeyboardInterrupt:
    print("\nBye!")
finally:
    listener.stop()