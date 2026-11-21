"""Reference implementation of the cry detector pipeline in numpy, used to test the C code.

Features follow ml/train.py (librosa melspectrogram + power_to_db(ref=max)); the network is the
int8 model ml/output/baby_cry_int8.tflite evaluated with TFLite's integer arithmetic.
"""
import math
import numpy as np
from tflite_reader import load

SR, N_FFT, WIN, HOP, N_MELS, FMIN, FMAX = 16000, 512, 400, 160, 20, 80.0, 7600.0
MEAN, STD = -33.60234069824219, 21.08026695251465
PAD_REFLECT = False        # librosa >= 0.10 pads with zeros; older versions reflect


# ---------------- features ----------------
def hz_to_mel(f):
    f = np.asarray(f, dtype=np.float64)
    mel = f / (200.0 / 3)
    lg = np.log(6.4) / 27.0
    return np.where(f >= 1000.0, 15.0 + np.log(np.maximum(f, 1e-9) / 1000.0) / lg, mel)


def mel_to_hz(m):
    m = np.asarray(m, dtype=np.float64)
    f = (200.0 / 3) * m
    lg = np.log(6.4) / 27.0
    return np.where(m >= 15.0, 1000.0 * np.exp(lg * (m - 15.0)), f)


def mel_weights():
    fftfreqs = np.linspace(0, SR / 2, 1 + N_FFT // 2)
    mel_f = mel_to_hz(np.linspace(hz_to_mel(FMIN), hz_to_mel(FMAX), N_MELS + 2))
    fdiff = np.diff(mel_f)
    ramps = np.subtract.outer(mel_f, fftfreqs)
    w = np.zeros((N_MELS, 1 + N_FFT // 2))
    for i in range(N_MELS):
        lower = -ramps[i] / fdiff[i]
        upper = ramps[i + 2] / fdiff[i + 1]
        w[i] = np.maximum(0, np.minimum(lower, upper))
    w *= (2.0 / (mel_f[2:N_MELS + 2] - mel_f[:N_MELS]))[:, None]
    return w


def hann():
    n = np.arange(WIN)
    return 0.5 - 0.5 * np.cos(2 * np.pi * n / WIN)


def log_mel(x):
    """x: float array of 16000 samples in [-1, 1). Returns (20, 101) dB values like train.py."""
    n = len(x)
    pad = N_FFT // 2
    xp = np.pad(x, (pad, pad), mode="reflect" if PAD_REFLECT else "constant")
    win = np.zeros(N_FFT)
    win[(N_FFT - WIN) // 2:(N_FFT - WIN) // 2 + WIN] = hann()
    frames = 1 + n // HOP
    W = mel_weights()
    S = np.zeros((N_MELS, frames))
    for i in range(frames):
        fr = xp[i * HOP:i * HOP + N_FFT] * win
        P = np.abs(np.fft.rfft(fr)) ** 2
        S[:, i] = W @ P
    amin = 1e-10
    ref = max(amin, S.max())
    db = 10 * np.log10(np.maximum(amin, S)) - 10 * np.log10(ref)
    return np.maximum(db, db.max() - 80.0)


# ---------------- int8 network (TFLite integer arithmetic) ----------------
def srdhm(a, b):
    a = np.asarray(a, dtype=np.int64)
    ab = a * np.int64(b)
    nudge = np.where(ab >= 0, 1 << 30, 1 - (1 << 30))
    v = ab + nudge
    return np.where(v >= 0, v >> 31, -((-v) >> 31)).astype(np.int64)


def rdpot(x, e):
    x = np.asarray(x, dtype=np.int64)
    if e == 0:
        return x
    mask = (1 << e) - 1
    rem = x & mask
    thr = (mask >> 1) + (x < 0)
    return (x >> e) + (rem > thr)


def mqm(x, mult, shift):
    left = max(shift, 0)
    right = max(-shift, 0)
    return rdpot(srdhm(np.asarray(x, dtype=np.int64) * (1 << left), mult), right)


def quant_mult(real):
    if real == 0:
        return 0, 0
    q, sh = math.frexp(real)
    qf = int(round(q * (1 << 31)))
    if qf == (1 << 31):
        qf //= 2
        sh += 1
    if sh < -31:
        sh, qf = 0, 0
    return qf, sh


class Model:
    def __init__(self, path):
        g = load(path)
        T = g["tensors"]
        self.T = T
        def i8(t): return np.frombuffer(T[t]["data"], dtype=np.int8)
        def i32(t): return np.frombuffer(T[t]["data"], dtype=np.int32)
        s = lambda t: np.float32(T[t]["scale"][0])
        z = lambda t: int(T[t]["zp"][0])
        self.in_scale, self.in_zp = s(0), z(0)
        # conv1: in 0, w 9, b 8, out 10
        self.c1 = self.mk_conv(0, 9, 8, 10)
        self.c2 = self.mk_conv(11, 7, 6, 12)
        self.mean_in = (s(12), z(12)); self.mean_out = (s(13), z(13))
        self.f1 = self.mk_fc(13, 5, 4, 14)
        self.f2 = self.mk_fc(14, 3, 2, 15)
        self.out15 = (s(15), z(15))

    def mk_conv(self, ti, tw, tb, to):
        T = self.T
        w = np.frombuffer(T[tw]["data"], dtype=np.int8).reshape(T[tw]["shape"]).astype(np.int32)
        b = np.frombuffer(T[tb]["data"], dtype=np.int32).astype(np.int64)
        ws = [np.float32(x) for x in T[tw]["scale"]]
        si, so = np.float32(T[ti]["scale"][0]), np.float32(T[to]["scale"][0])
        qm = [quant_mult(float(si) * float(x) / float(so)) for x in ws]
        return dict(w=w, b=b, mult=[m for m, _ in qm], shift=[sh for _, sh in qm],
                    in_zp=int(T[ti]["zp"][0]), out_zp=int(T[to]["zp"][0]))

    def mk_fc(self, ti, tw, tb, to):
        return self.mk_conv(ti, tw, tb, to)

    def conv(self, x, c):
        H, W, Cin = x.shape
        w = c["w"]; Cout = w.shape[0]
        xp = np.pad(x.astype(np.int64) - c["in_zp"], ((1, 1), (1, 1), (0, 0)))   # padded taps add 0
        out = np.zeros((H, W, Cout), dtype=np.int64)
        for o in range(Cout):
            acc = np.zeros((H, W), dtype=np.int64) + c["b"][o]
            for ky in range(3):
                for kx in range(3):
                    for ci in range(Cin):
                        acc += xp[ky:ky + H, kx:kx + W, ci] * int(w[o, ky, kx, ci])
            r = mqm(acc, c["mult"][o], c["shift"][o]) + c["out_zp"]
            out[:, :, o] = np.clip(r, -128, 127)
        return out

    def fc(self, x, c):
        w = c["w"].astype(np.int64)
        res = []
        for o in range(w.shape[0]):
            acc = int(np.sum((x.astype(np.int64) - c["in_zp"]) * w[o])) + int(c["b"][o])
            r = int(mqm(acc, c["mult"][o], c["shift"][o])) + c["out_zp"]
            res.append(min(127, max(-128, r)))
        return np.array(res, dtype=np.int64)

    def quantize_input(self, db):
        xn = (db - MEAN) / STD
        q = np.round(xn / float(self.in_scale)).astype(np.int64) + self.in_zp
        return np.clip(q, -128, 127)

    def run(self, qin):
        """qin: (20, 101) int8-range ints. Returns (logit_q, logit, prob)."""
        x = qin[:, :, None]
        x = self.conv(x, self.c1)
        H, W, C = x.shape
        x = x[:H // 2 * 2, :W // 2 * 2].reshape(H // 2, 2, W // 2, 2, C).max(axis=(1, 3))
        x = self.conv(x, self.c2)
        sum_ = (x.astype(np.int64) - self.mean_in[1]).sum(axis=(0, 1))
        n = x.shape[0] * x.shape[1]
        ratio = float(self.mean_in[0]) / float(self.mean_out[0])
        m = np.floor(sum_ / n * ratio + 0.5).astype(np.int64) + self.mean_out[1]
        m = np.clip(m, -128, 127)
        x = self.fc(m, self.f1)
        y = int(self.fc(x, self.f2)[0])
        logit = (y - self.out15[1]) * float(self.out15[0])
        return y, logit, 1.0 / (1.0 + math.exp(-logit))
