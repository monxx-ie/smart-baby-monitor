"""Save a 2 s microphone recording from the board as a .wav file.

Usage (close the PlatformIO monitor first, only one program can use the port):
    python tools\\record_wav.py COM3
Then press the RIGHT key on the board, make the sound, and wait about 20 s.
The file is saved in the current folder as rec_YYYYMMDD_HHMMSS.wav and the raw
serial text is saved as rec_raw.txt (useful if something looks wrong).
"""
import sys
import time
import wave

import serial  # pyserial


def save(data, total, bad, raw_lines, expected_sum):
    pcm = b"".join(data.get(o, b"\x00" * 32) for o in range(0, total, 32))
    missing = sum(1 for o in range(0, total, 32) if o not in data)
    ok = expected_sum is not None and sum(pcm) == expected_sum
    name = time.strftime("rec_%Y%m%d_%H%M%S.wav")
    with wave.open(name, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)
    with open("rec_raw.txt", "w", encoding="ascii", errors="ignore") as f:
        f.write("\n".join(raw_lines))
    if bad:
        print(f"{len(bad)} damaged lines, first one: {bad[0][:90]!r}")
    print(f"Saved {name} ({len(pcm)} bytes), checksum {'OK' if ok else 'MISMATCH'}, "
          f"missing lines {missing} of {total // 32}")
    if not ok:
        print("Some data is missing or damaged. Record again. rec_raw.txt holds the raw text.")


def main():
    if len(sys.argv) < 2:
        print("usage: python tools\\record_wav.py COMx")
        return 1
    port = serial.Serial(sys.argv[1], 115200, timeout=1)
    print("Waiting for a recording. Press the RIGHT key on the board...")
    data, bad, raw = {}, [], []
    total = None
    expected = None
    last_rx = time.time()
    started = None
    shown = 0
    while True:
        line = port.readline().decode("ascii", "ignore").strip()
        now = time.time()
        if line:
            last_rx = now
            if total:
                raw.append(line)
        if line.startswith("REC:"):
            print(line)
        elif line.startswith("REC begin"):
            total = int(line.split()[-1])
            data, bad, raw, expected = {}, [], [line], None
            started = now
        elif line.startswith("AUD ") and total:
            try:
                _, off, hx = line.split()
                chunk = bytes.fromhex(hx)
                if len(chunk) == 32:
                    data[int(off, 16)] = chunk
                else:
                    bad.append(line)
            except ValueError:
                bad.append(line)
            if len(data) // 250 > shown:
                shown = len(data) // 250
                print(f"  received {len(data)} of {total // 32} lines")
        elif line.startswith("REC end") and total:
            try:
                expected = int(line.split()[-1])
            except ValueError:
                pass
            save(data, total, bad, raw, expected)
            return 0
        if total and now - last_rx > 6:
            print(f"No data for 6 s (got {len(data)} of {total // 32} lines). Saving what arrived.")
            save(data, total, bad, raw, expected)
            return 1
        if total and now - started > 60:
            print("Taking too long. Saving what arrived.")
            save(data, total, bad, raw, expected)
            return 1


if __name__ == "__main__":
    sys.exit(main())
