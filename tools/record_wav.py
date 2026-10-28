"""Save a 2 s microphone recording from the board as a .wav file.

Usage (close the PlatformIO monitor first, only one program can use the port):
    python -m pip install pyserial
    python tools\\record_wav.py COM5
Then press the RIGHT key on the board, make the sound, and wait about 15 s.
The file is saved in the current folder as rec_YYYYMMDD_HHMMSS.wav.
"""
import sys
import time
import wave

import serial  # pyserial


def main():
    if len(sys.argv) < 2:
        print("usage: python tools\\record_wav.py COMx")
        return 1
    port = serial.Serial(sys.argv[1], 115200, timeout=1)
    print("Waiting for a recording. Press the RIGHT key on the board...")
    data = {}
    total = None
    while True:
        line = port.readline().decode("ascii", "ignore").strip()
        if line.startswith("REC:"):
            print(line)
        elif line.startswith("REC begin"):
            total = int(line.split()[-1])
            data = {}
        elif line.startswith("AUD ") and total:
            _, off, hx = line.split()
            data[int(off, 16)] = bytes.fromhex(hx)
        elif line.startswith("REC end") and total:
            pcm = b"".join(data.get(o, b"\x00" * 32) for o in range(0, total, 32))
            missing = sum(1 for o in range(0, total, 32) if o not in data)
            ok = sum(pcm) == int(line.split()[-1])
            name = time.strftime("rec_%Y%m%d_%H%M%S.wav")
            with wave.open(name, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes(pcm)
            print(f"Saved {name} ({len(pcm)} bytes), checksum {'OK' if ok else 'MISMATCH'}, "
                  f"missing lines {missing}")
            if not ok:
                print("Some lines were damaged. Record again.")
            return 0


if __name__ == "__main__":
    sys.exit(main())
