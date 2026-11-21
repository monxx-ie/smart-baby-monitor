"""Record many 2 s clips from the board's microphone, one after another.

Usage (close the PlatformIO monitor first, only one program can use the port):
    python tools\\record_many.py COM3 cry
    python tools\\record_many.py COM3 not_cry
Each time it prints "READY", start the sound and press RIGHT on the board. Wait for "Saved"
(about 20 s), then repeat. Press Ctrl+C when you have enough.
Clips are saved to clips\\<label>\\<label>_001.wav, _002.wav, ... (numbering continues
if you run it again). Damaged transfers are discarded and not counted.
"""
import os
import sys
import wave

import serial  # pyserial


def save(path, pcm):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)


def main(argv, port=None):
    if len(argv) < 3 or argv[2] not in ("cry", "not_cry"):
        print("usage: python tools\\record_many.py COMx cry|not_cry")
        return 1
    label = argv[2]
    out = os.path.join("clips", label)
    os.makedirs(out, exist_ok=True)
    n = len([f for f in os.listdir(out) if f.endswith(".wav")])
    port = port or serial.Serial(argv[1], 115200, timeout=1)
    data, total, bad = {}, None, 0
    print(f"READY ({label}). Start the sound, press RIGHT on the board. Ctrl+C to stop.")
    try:
        while True:
            line = port.readline().decode("ascii", "ignore").strip()
            if line.startswith("REC begin"):
                total, data, bad = int(line.split()[-1]), {}, 0
                print("recording... keep the sound going, then wait for 'Saved'")
            elif line.startswith("AUD ") and total:
                try:
                    _, off, hx = line.split()
                    chunk = bytes.fromhex(hx)
                    if len(chunk) == 32:
                        data[int(off, 16)] = chunk
                except ValueError:
                    bad += 1
            elif line.startswith("REC end") and total:
                missing = sum(1 for o in range(0, total, 32) if o not in data)
                pcm = b"".join(data.get(o, b"\x00" * 32) for o in range(0, total, 32))
                if missing == 0 and sum(pcm) == int(line.split()[-1]):
                    n += 1
                    save(os.path.join(out, f"{label}_{n:03d}.wav"), pcm)
                    print(f"Saved {label}_{n:03d}.wav   ({n} clips of {label} so far)")
                else:
                    print(f"Damaged transfer ({missing} lines missing), clip discarded. Record again.")
                total = None
                print("READY. Next sound, then press RIGHT.")
    except KeyboardInterrupt:
        print(f"\nStopped. {n} clips in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
