import queue
from vela.listener import Listener

ls = Listener()
ls.start()
print("Talk, cough, clap, tap the keyboard, or stay silent. Press Ctrl+C to stop.\n")
try:
    while True:
        try:
            frame = ls.q.get(timeout=0.5)
        except queue.Empty:
            continue
        p = ls.speech_prob(frame)
        print(f"\r{p:4.2f} {'#' * int(p * 40):<40}", end="", flush=True)
except KeyboardInterrupt:
    pass
finally:
    ls.stop()
    print("\nStopped.")