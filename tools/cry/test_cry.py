"""Check that the C classifier (firmware/src/cry.c) gives the same answers as the numpy reference.

Usage (needs numpy and a C compiler):  python test_cry.py ../../ml/output/baby_cry_int8.tflite
It builds host_test.c with cry.c, runs 20+ synthetic signals through both and compares the
int8 network input (allowed to differ by 1 in a few places because of float rounding)
and the int8 output (must be identical when fed the same input).
"""
import os
import subprocess
import sys
import tempfile

import numpy as np

import cry_ref as R

FW = "../../firmware"


def main():
    model = R.Model(sys.argv[1])
    tmp = tempfile.mkdtemp()
    exe = os.path.join(tmp, "host_test")
    raw = os.path.join(tmp, "s.raw")
    inb = os.path.join(tmp, "in.bin")
    subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", f"-I{FW}/include", f"-I{FW}/src", "host_test.c",
                    f"{FW}/src/cry.c", "-lm", "-o", exe], check=True)
    rng = np.random.default_rng(7)
    t = np.arange(16000) / 16000
    cases = {"silence": np.zeros(16000), "dc": np.full(16000, 0.01), "click": np.zeros(16000)}
    cases["click"][8000:8040] = 0.8
    for a in (0.002, 0.02, 0.2, 0.9):
        cases[f"noise {a}"] = np.clip(rng.normal(0, a, 16000), -1, 1)
    for f in (300, 700, 1000, 2000, 3500):
        cases[f"tone {f}"] = 0.3 * np.sin(2 * np.pi * f * t)
    for i in range(6):
        f0 = 350 + 80 * i + 60 * np.sin(2 * np.pi * (2 + i) * t)
        ph = 2 * np.pi * np.cumsum(f0) / 16000
        cases[f"cry-like {i}"] = np.clip(sum(np.sin(h * ph) / h ** (0.5 + 0.2 * i) for h in range(1, 12)) * 0.12
                                         * (0.6 + 0.4 * np.sin(2 * np.pi * 1.1 * t)) + rng.normal(0, 0.01, 16000), -1, 1)
    bad = 0
    for name, x in cases.items():
        s = np.clip(np.round(x * 32768), -32768, 32767).astype("<i2")
        s.tofile(raw)
        out = subprocess.run([exe, raw, inb], capture_output=True, text=True).stdout.split()
        cq = int(out[0])
        xin = np.frombuffer(open(inb, "rb").read(), dtype=np.int8).astype(int)
        q = model.quantize_input(R.log_mel(s / 32768.0)).reshape(-1)
        diff = np.abs(xin - q)
        ref_q = model.run(xin.reshape(20, 101))[0]
        ok = cq == ref_q and diff.max() <= 1
        bad += not ok
        print(f"{name:14s} C out {cq:5d}  reference {ref_q:5d}  input max diff {diff.max()}  {'ok' if ok else 'MISMATCH'}")
    print("all ok" if bad == 0 else f"{bad} mismatches")
    return bad


if __name__ == "__main__":
    sys.exit(main())
