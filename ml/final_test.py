from pathlib import Path
import csv

import librosa
import numpy as np
import tensorflow as tf

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    classification_report,
)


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

THRESHOLD = 0.70

CRY_DIR = Path("ml/final_test/cry")
NOT_CRY_DIR = Path("ml/final_test/not_cry")

MODEL_PATH = Path("ml/output/baby_cry_int8.tflite")
SETTINGS_PATH = Path("ml/output/FEATURE_SETTINGS.txt")
CSV_PATH = Path("ml/output/final_test_predictions.csv")


# =========================================================
# READ NORMALIZATION SETTINGS
# =========================================================

mean = None
std = None

with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
    for line in f:
        if line.startswith("Normalization mean:"):
            mean = float(line.split(":")[1].strip())

        elif line.startswith("Normalization std:"):
            std = float(line.split(":")[1].strip())


if mean is None or std is None:
    raise RuntimeError(
        "Could not read normalization mean/std from FEATURE_SETTINGS.txt"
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
        power=2.0,
    )

    log_mel = librosa.power_to_db(
        mel,
        ref=np.max,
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

input_scale, input_zero = input_details["quantization"]
output_scale, output_zero = output_details["quantization"]

print("Input quantization:", input_details["quantization"])
print("Output quantization:", output_details["quantization"])


# =========================================================
# PREDICT ONE FILE
# =========================================================

def predict_file(path):
    audio, _ = librosa.load(
        path,
        sr=SAMPLE_RATE,
        mono=True,
    )

    # Pad files shorter than one second
    if len(audio) < WINDOW_SAMPLES:
        audio = np.pad(
            audio,
            (0, WINDOW_SAMPLES - len(audio)),
        )

    probabilities = []

    # Evaluate each full 1-second window
    for start in range(
        0,
        len(audio) - WINDOW_SAMPLES + 1,
        WINDOW_SAMPLES,
    ):
        window = audio[
            start:start + WINDOW_SAMPLES
        ]

        feature = extract_log_mel(window)

        normalized = (
            feature - mean
        ) / std

        model_input = normalized[
            np.newaxis,
            ...,
            np.newaxis,
        ].astype(np.float32)

        # Quantize float input to INT8
        quantized = np.round(
            model_input / input_scale
            + input_zero
        )

        quantized = np.clip(
            quantized,
            -128,
            127,
        ).astype(np.int8)

        interpreter.set_tensor(
            input_details["index"],
            quantized,
        )

        interpreter.invoke()

        raw_output = int(
            interpreter.get_tensor(
                output_details["index"]
            )[0][0]
        )

        probability = (
            raw_output - int(output_zero)
        ) * float(output_scale)

        probability = max(
            0.0,
            min(1.0, probability),
        )

        probabilities.append(probability)

    if not probabilities:
        return 0.0

    # If the recording contains multiple seconds,
    # use the strongest cry probability.
    return max(probabilities)


# =========================================================
# FIND FRESH HELD-OUT FILES
# =========================================================

cry_files = sorted(
    CRY_DIR.glob("*.wav")
)

not_cry_files = sorted(
    NOT_CRY_DIR.glob("*.wav")
)

if len(cry_files) == 0:
    raise RuntimeError(
        "No WAV files found in ml/final_test/cry"
    )

if len(not_cry_files) == 0:
    raise RuntimeError(
        "No WAV files found in ml/final_test/not_cry"
    )


print("\nFresh cry files:", len(cry_files))
print("Fresh not-cry files:", len(not_cry_files))


# =========================================================
# EVALUATE
# =========================================================

y_true = []
y_pred = []

csv_rows = []


# =========================================================
# CRY FILES
# =========================================================

print("\n==============================")
print("FRESH CRY FILES")
print("==============================")

for path in cry_files:
    probability = predict_file(path)

    prediction = (
        1
        if probability >= THRESHOLD
        else 0
    )

    y_true.append(1)
    y_pred.append(prediction)

    predicted_label = (
        "cry"
        if prediction == 1
        else "not_cry"
    )

    correct = prediction == 1

    print(
        f"{path.name} -> "
        f"{probability:.4f} -> "
        f"{predicted_label.upper()}"
    )

    csv_rows.append(
        {
            "filename": path.name,
            "true_label": "cry",
            "cry_probability": f"{probability:.4f}",
            "decision_threshold": f"{THRESHOLD:.2f}",
            "predicted_label": predicted_label,
            "correct": correct,
        }
    )


# =========================================================
# NOT-CRY FILES
# =========================================================

print("\n==============================")
print("FRESH NOT-CRY FILES")
print("==============================")

for path in not_cry_files:
    probability = predict_file(path)

    prediction = (
        1
        if probability >= THRESHOLD
        else 0
    )

    y_true.append(0)
    y_pred.append(prediction)

    predicted_label = (
        "cry"
        if prediction == 1
        else "not_cry"
    )

    correct = prediction == 0

    print(
        f"{path.name} -> "
        f"{probability:.4f} -> "
        f"{predicted_label.upper()}"
    )

    csv_rows.append(
        {
            "filename": path.name,
            "true_label": "not_cry",
            "cry_probability": f"{probability:.4f}",
            "decision_threshold": f"{THRESHOLD:.2f}",
            "predicted_label": predicted_label,
            "correct": correct,
        }
    )


# =========================================================
# SAVE CSV
# =========================================================

CSV_PATH.parent.mkdir(
    parents=True,
    exist_ok=True,
)

with open(
    CSV_PATH,
    "w",
    newline="",
    encoding="utf-8",
) as f:
    writer = csv.DictWriter(
        f,
        fieldnames=[
            "filename",
            "true_label",
            "cry_probability",
            "decision_threshold",
            "predicted_label",
            "correct",
        ],
    )

    writer.writeheader()
    writer.writerows(csv_rows)


# =========================================================
# METRICS
# =========================================================

accuracy = accuracy_score(
    y_true,
    y_pred,
)

precision = precision_score(
    y_true,
    y_pred,
    zero_division=0,
)

recall = recall_score(
    y_true,
    y_pred,
    zero_division=0,
)

f1 = f1_score(
    y_true,
    y_pred,
    zero_division=0,
)

cm = confusion_matrix(
    y_true,
    y_pred,
)


print("\n==============================")
print("FINAL HELD-OUT TEST RESULTS")
print("==============================")

print(f"Accuracy : {accuracy:.4f}")
print(f"Precision: {precision:.4f}")
print(f"Recall   : {recall:.4f}")
print(f"F1 Score : {f1:.4f}")

print("\nConfusion Matrix:")
print(cm)

print("\nClassification Report:")

print(
    classification_report(
        y_true,
        y_pred,
        target_names=[
            "not_cry",
            "cry",
        ],
        zero_division=0,
    )
)

print(
    f"\nDecision threshold: "
    f"{THRESHOLD:.2f}"
)

print(
    f"\nCSV saved to: "
    f"{CSV_PATH}"
)