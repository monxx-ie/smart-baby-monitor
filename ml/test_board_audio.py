from pathlib import Path
import numpy as np
import librosa
import tensorflow as tf

# =========================
# SETTINGS
# =========================

SAMPLE_RATE = 16000
WINDOW_SAMPLES = 16000

N_FFT = 512
WIN_LENGTH = 400
HOP_LENGTH = 160
N_MELS = 20
FMIN = 80
FMAX = 7600

AUDIO_PATH = Path("ml/data/cry/rec_20261121_175656.wav")

KERAS_MODEL_PATH = Path("ml/output/baby_cry_model.keras")
TFLITE_MODEL_PATH = Path("ml/output/baby_cry_int8.tflite")
SETTINGS_PATH = Path("ml/output/FEATURE_SETTINGS.txt")


# =========================
# NORMALIZATION SETTINGS
# =========================

mean = None
std = None

with open(SETTINGS_PATH, "r") as f:
    for line in f:

        if line.startswith("Normalization mean:"):
            mean = float(line.split(":")[1].strip())

        if line.startswith("Normalization std:"):
            std = float(line.split(":")[1].strip())

if mean is None or std is None:
    raise RuntimeError("Could not read normalization settings")


# =========================
# FEATURE EXTRACTION
# =========================

def extract_log_mel(audio):

    mel = librosa.feature.melspectrogram(
        y=audio,
        sr=SAMPLE_RATE,
        n_fft=N_FFT,
        win_length=WIN_LENGTH,
        hop_length=HOP_LENGTH,
        n_mels=N_MELS,
        fmin=FMIN,
        fmax=FMAX,
        window="hann",
        power=2.0
    )

    log_mel = librosa.power_to_db(
        mel,
        ref=np.max
    )

    return log_mel.astype(np.float32)


# =========================
# LOAD AUDIO
# =========================

audio, _ = librosa.load(
    AUDIO_PATH,
    sr=SAMPLE_RATE,
    mono=True
)

print("Audio duration:", len(audio) / SAMPLE_RATE)
print()


# =========================
# LOAD FLOAT KERAS MODEL
# =========================

keras_model = tf.keras.models.load_model(
    KERAS_MODEL_PATH
)


# =========================
# LOAD INT8 MODEL
# =========================

interpreter = tf.lite.Interpreter(
    model_path=str(TFLITE_MODEL_PATH)
)

interpreter.allocate_tensors()

input_details = interpreter.get_input_details()[0]
output_details = interpreter.get_output_details()[0]

input_scale, input_zero = input_details["quantization"]
output_scale, output_zero = output_details["quantization"]


# =========================
# TEST EXACT TRAINING WINDOWS
# =========================

start_times = [0.0, 1.0]

for start_sec in start_times:

    start = int(start_sec * SAMPLE_RATE)
    end = start + WINDOW_SAMPLES

    window = audio[start:end]

    feature = extract_log_mel(window)

    normalized = (feature - mean) / std

    model_input = normalized[
        np.newaxis,
        ...,
        np.newaxis
    ].astype(np.float32)


    # =====================
    # FLOAT MODEL
    # =====================

    float_probability = float(
        keras_model.predict(
            model_input,
            verbose=0
        )[0][0]
    )


    # =====================
    # INT8 MODEL
    # =====================

    quantized = np.round(
        model_input / input_scale + input_zero
    )

    quantized = np.clip(
        quantized,
        -128,
        127
    ).astype(np.int8)

    interpreter.set_tensor(
        input_details["index"],
        quantized
    )

    interpreter.invoke()

    raw_output = interpreter.get_tensor(
        output_details["index"]
    )[0][0]

    int8_probability = (
        raw_output - output_zero
    ) * output_scale


    # =====================
    # RESULTS
    # =====================

    print(
        f"Window {start_sec:.1f}s - "
        f"{start_sec + 1:.1f}s"
    )

    print(
        f"FLOAT probability: {float_probability:.6f}"
    )

    print(
        "FLOAT prediction:",
        "CRY" if float_probability >= 0.5 else "NOT_CRY"
    )

    print(
        f"INT8 probability : {int8_probability:.6f}"
    )

    print(
        "INT8 prediction:",
        "CRY" if int8_probability >= 0.5 else "NOT_CRY"
    )

    print()


print("librosa:", librosa.__version__)
print("TensorFlow:", tf.__version__)