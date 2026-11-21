from pathlib import Path
import numpy as np
import librosa
import tensorflow as tf

# =========================================================
# SETTINGS
# =========================================================

SAMPLE_RATE = 16000
WINDOW_SAMPLES = 16000

N_FFT = 512
WIN_LENGTH = 400
HOP_LENGTH = 160
N_MELS = 20
FMIN = 80
FMAX = 7600

CRY_DIR = Path("ml/data/cry")
NOT_CRY_DIR = Path("ml/data/not_cry")

MODEL_PATH = Path("ml/output/baby_cry_int8.tflite")
SETTINGS_PATH = Path("ml/output/FEATURE_SETTINGS.txt")

THRESHOLD = 0.70


# =========================================================
# READ NORMALIZATION VALUES
# =========================================================

mean = None
std = None

with open(SETTINGS_PATH, "r") as f:
    for line in f:
        if line.startswith("Normalization mean:"):
            mean = float(line.split(":")[1].strip())

        elif line.startswith("Normalization std:"):
            std = float(line.split(":")[1].strip())

if mean is None or std is None:
    raise RuntimeError(
        "Could not read normalization mean/std"
    )


# =========================================================
# FEATURE EXTRACTION
# =========================================================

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


# =========================================================
# LOAD TFLITE MODEL
# =========================================================

interpreter = tf.lite.Interpreter(
    model_path=str(MODEL_PATH)
)

interpreter.allocate_tensors()

input_details = interpreter.get_input_details()[0]
output_details = interpreter.get_output_details()[0]

input_scale, input_zero = (
    input_details["quantization"]
)

output_scale, output_zero = (
    output_details["quantization"]
)

print(
    "Input quantization:",
    input_details["quantization"]
)

print(
    "Output quantization:",
    output_details["quantization"]
)


# =========================================================
# PREDICT ONE FILE
# =========================================================

def predict_file(path):

    audio, _ = librosa.load(
        path,
        sr=SAMPLE_RATE,
        mono=True
    )

    # Pad short recordings
    if len(audio) < WINDOW_SAMPLES:
        audio = np.pad(
            audio,
            (0, WINDOW_SAMPLES - len(audio))
        )

    probabilities = []

    # Split into non-overlapping 1-second windows
    for start in range(
        0,
        len(audio) - WINDOW_SAMPLES + 1,
        WINDOW_SAMPLES
    ):

        window = audio[
            start:start + WINDOW_SAMPLES
        ]

        feature = extract_log_mel(
            window
        )

        normalized = (
            feature - mean
        ) / std

        model_input = normalized[
            np.newaxis,
            ...,
            np.newaxis
        ].astype(
            np.float32
        )

        # Quantize float input to INT8
        quantized = np.round(
            model_input / input_scale
            + input_zero
        )

        quantized = np.clip(
            quantized,
            -128,
            127
        ).astype(
            np.int8
        )

        interpreter.set_tensor(
            input_details["index"],
            quantized
        )

        interpreter.invoke()

        # IMPORTANT:
        # convert INT8 output to normal Python int
        # before subtracting zero point
        raw_output = int(
            interpreter.get_tensor(
                output_details["index"]
            )[0][0]
        )

        probability = (
            raw_output
            - int(output_zero)
        ) * float(output_scale)

        # Safety clamp
        probability = max(
            0.0,
            min(
                1.0,
                probability
            )
        )

        probabilities.append(
            probability
        )

    if len(probabilities) == 0:
        return 0.0

    # If any 1-second window looks like cry,
    # use the highest cry probability
    return max(
        probabilities
    )


# =========================================================
# GET DEVICE FILES
# =========================================================

cry_files = sorted(
    CRY_DIR.glob(
        "cry_*.wav"
    )
)

not_cry_files = sorted(
    NOT_CRY_DIR.glob(
        "not_cry_*.wav"
    )
)

print(
    "\nCry files found:",
    len(cry_files)
)

print(
    "Not-cry files found:",
    len(not_cry_files)
)


# =========================================================
# TEST CRY FILES
# =========================================================

cry_correct = 0

print("\n==============================")
print("CRY FILES")
print("==============================")

for path in cry_files:

    probability = predict_file(
        path
    )

    prediction = (
        "CRY"
        if probability >= THRESHOLD
        else "NOT_CRY"
    )

    if prediction == "CRY":
        cry_correct += 1

    print(
        f"{path.name} -> "
        f"{probability:.4f} -> "
        f"{prediction}"
    )


# =========================================================
# TEST NOT-CRY FILES
# =========================================================

not_cry_correct = 0

print("\n==============================")
print("NOT-CRY FILES")
print("==============================")

for path in not_cry_files:

    probability = predict_file(
        path
    )

    prediction = (
        "CRY"
        if probability >= THRESHOLD
        else "NOT_CRY"
    )

    if prediction == "NOT_CRY":
        not_cry_correct += 1

    print(
        f"{path.name} -> "
        f"{probability:.4f} -> "
        f"{prediction}"
    )


# =========================================================
# SUMMARY
# =========================================================

print("\n==============================")
print("DEVICE TEST SUMMARY")
print("==============================")

print(
    f"Cry correct: "
    f"{cry_correct}/"
    f"{len(cry_files)}"
)

print(
    f"Not-cry correct: "
    f"{not_cry_correct}/"
    f"{len(not_cry_files)}"
)

total = (
    len(cry_files)
    + len(not_cry_files)
)

correct = (
    cry_correct
    + not_cry_correct
)

if total > 0:

    accuracy = (
        correct / total
    )

    print(
        f"Overall device accuracy: "
        f"{accuracy:.4f}"
    )

print(
    f"Decision threshold: "
    f"{THRESHOLD:.2f}"
)