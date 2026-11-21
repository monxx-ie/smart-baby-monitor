import os
import random
import numpy as np
import librosa
import tensorflow as tf
import matplotlib.pyplot as plt

from pathlib import Path
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    classification_report
)
from sklearn.model_selection import train_test_split


# =========================================================
# SETTINGS
# =========================================================

SAMPLE_RATE = 16000
WINDOW_SECONDS = 1
WINDOW_SAMPLES = SAMPLE_RATE * WINDOW_SECONDS

N_FFT = 512
WIN_LENGTH = 400
HOP_LENGTH = 160
N_MELS = 20
FMIN = 80
FMAX = 7600

SEED = 42

DATA_DIR = Path("ml/data")
CRY_DIR = DATA_DIR / "cry"
NOT_CRY_DIR = DATA_DIR / "not_cry"

OUTPUT_DIR = Path("ml/output")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

random.seed(SEED)
np.random.seed(SEED)
tf.random.set_seed(SEED)


# =========================================================
# HARD DEVICE FILES
# =========================================================

HARD_CRY_FILES = {
    "cry_002.wav",
    "cry_003.wav",
    "cry_004.wav",
    "cry_009.wav"
}

HARD_NOT_CRY_FILES = {
    "not_cry_002.wav",
    "not_cry_003.wav",
    "not_cry_014.wav"
}


# =========================================================
# AUDIO LOADING
# =========================================================

def load_audio(path):
    """
    Load audio as mono and resample to 16 kHz.
    """

    audio, _ = librosa.load(
        path,
        sr=SAMPLE_RATE,
        mono=True
    )

    return audio.astype(np.float32)


# =========================================================
# SPLIT RECORDING INTO 1-SECOND WINDOWS
# =========================================================

def split_into_windows(audio):
    """
    Split one recording into non-overlapping 1-second windows.
    Short recordings are zero padded.
    """

    if len(audio) < WINDOW_SAMPLES:
        audio = np.pad(
            audio,
            (0, WINDOW_SAMPLES - len(audio))
        )

    windows = []

    for start in range(
        0,
        len(audio) - WINDOW_SAMPLES + 1,
        WINDOW_SAMPLES
    ):
        window = audio[
            start:start + WINDOW_SAMPLES
        ]

        windows.append(window)

    return windows


# =========================================================
# FEATURE EXTRACTION
# =========================================================

def extract_log_mel(audio):
    """
    Convert 1-second waveform into a log-mel spectrogram.
    """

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
# LOAD FILE LIST
# =========================================================

def get_audio_files(folder):

    extensions = (
        "*.wav",
        "*.mp3",
        "*.flac",
        "*.ogg",
        "*.m4a"
    )

    files = []

    for ext in extensions:
        files.extend(folder.rglob(ext))

    return sorted(files)


cry_files = get_audio_files(CRY_DIR)
not_cry_files = get_audio_files(NOT_CRY_DIR)

print("Cry recordings:", len(cry_files))
print("Not-cry recordings:", len(not_cry_files))

if len(cry_files) == 0:
    raise RuntimeError(
        "No cry audio found in ml/data/cry"
    )

if len(not_cry_files) == 0:
    raise RuntimeError(
        "No not-cry audio found in ml/data/not_cry"
    )


# =========================================================
# RECORDING-LEVEL SPLIT
# =========================================================

def split_files(files):

    train_files, temp_files = train_test_split(
        files,
        test_size=0.30,
        random_state=SEED
    )

    val_files, test_files = train_test_split(
        temp_files,
        test_size=0.50,
        random_state=SEED
    )

    return train_files, val_files, test_files


cry_train, cry_val, cry_test = split_files(
    cry_files
)

not_train, not_val, not_test = split_files(
    not_cry_files
)


# =========================================================
# DATASET CREATION
# =========================================================

def build_dataset(
    cry_list,
    not_cry_list,
    device_repeat=1
):

    X = []
    y = []

    # =====================================================
    # CRY
    # =====================================================

    for path in cry_list:

        audio = load_audio(path)
        windows = split_into_windows(audio)

        if path.name in HARD_CRY_FILES:
            repeat = device_repeat * 3

        elif path.name.startswith("cry_"):
            repeat = device_repeat

        else:
            repeat = 1

        for _ in range(repeat):

            for window in windows:

                feature = extract_log_mel(window)

                X.append(feature)
                y.append(1)

    # =====================================================
    # NOT CRY
    # =====================================================

    for path in not_cry_list:

        audio = load_audio(path)
        windows = split_into_windows(audio)

        if path.name in HARD_NOT_CRY_FILES:
            repeat = device_repeat * 3

        elif path.name.startswith("not_cry_"):
            repeat = device_repeat

        else:
            repeat = 1

        for _ in range(repeat):

            for window in windows:

                feature = extract_log_mel(window)

                X.append(feature)
                y.append(0)

    X = np.array(
        X,
        dtype=np.float32
    )

    y = np.array(
        y,
        dtype=np.float32
    )

    return X, y


# =========================================================
# BUILD DATASETS
# =========================================================

print("\nBuilding training data...")

X_train, y_train = build_dataset(
    cry_train,
    not_train,
    device_repeat=10
)

print("Building validation data...")

X_val, y_val = build_dataset(
    cry_val,
    not_val,
    device_repeat=1
)

print("Building test data...")

X_test, y_test = build_dataset(
    cry_test,
    not_test,
    device_repeat=1
)


# =========================================================
# NORMALIZATION
# =========================================================

mean = np.mean(X_train)
std = np.std(X_train) + 1e-8

print("\nFeature mean:", mean)
print("Feature std :", std)

X_train = (X_train - mean) / std
X_val = (X_val - mean) / std
X_test = (X_test - mean) / std


# Add CNN channel dimension
X_train = X_train[..., np.newaxis]
X_val = X_val[..., np.newaxis]
X_test = X_test[..., np.newaxis]

print("\nTrain shape:", X_train.shape)
print("Validation shape:", X_val.shape)
print("Test shape:", X_test.shape)


# =========================================================
# CLASS BALANCING
# =========================================================

num_cry = np.sum(y_train == 1)
num_not_cry = np.sum(y_train == 0)

total = len(y_train)

class_weight = {
    0: total / (2.0 * num_not_cry),
    1: total / (2.0 * num_cry)
}

print("\nClass weights:", class_weight)


# =========================================================
# TINY CNN
# =========================================================

input_shape = X_train.shape[1:]

model = tf.keras.Sequential([

    tf.keras.layers.Input(
        shape=input_shape
    ),

    tf.keras.layers.Conv2D(
        8,
        kernel_size=(3, 3),
        activation="relu",
        padding="same"
    ),

    tf.keras.layers.MaxPooling2D(
        pool_size=(2, 2)
    ),

    tf.keras.layers.Conv2D(
        16,
        kernel_size=(3, 3),
        activation="relu",
        padding="same"
    ),

    tf.keras.layers.GlobalAveragePooling2D(),

    tf.keras.layers.Dense(
        8,
        activation="relu"
    ),

    tf.keras.layers.Dense(
        1,
        activation="sigmoid"
    )
])

model.compile(
    optimizer="adam",
    loss="binary_crossentropy",
    metrics=["accuracy"]
)

model.summary()


# =========================================================
# TRAIN
# =========================================================

history = model.fit(
    X_train,
    y_train,
    validation_data=(
        X_val,
        y_val
    ),
    epochs=20,
    batch_size=32,
    class_weight=class_weight,
    verbose=1
)


# =========================================================
# EVALUATION
# =========================================================

probabilities = model.predict(
    X_test,
    verbose=0
).reshape(-1)

threshold = 0.50

predictions = (
    probabilities >= threshold
).astype(int)


accuracy = accuracy_score(
    y_test,
    predictions
)

precision = precision_score(
    y_test,
    predictions,
    zero_division=0
)

recall = recall_score(
    y_test,
    predictions,
    zero_division=0
)

f1 = f1_score(
    y_test,
    predictions,
    zero_division=0
)

cm = confusion_matrix(
    y_test,
    predictions
)


print("\n==============================")
print("TEST RESULTS")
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
        y_test,
        predictions,
        target_names=[
            "not_cry",
            "cry"
        ],
        zero_division=0
    )
)


# =========================================================
# SAVE CONFUSION MATRIX
# =========================================================

plt.figure(figsize=(5, 5))

plt.imshow(cm)

plt.title("Confusion Matrix")

plt.xticks(
    [0, 1],
    ["not_cry", "cry"]
)

plt.yticks(
    [0, 1],
    ["not_cry", "cry"]
)

plt.xlabel("Predicted")
plt.ylabel("Actual")

for i in range(2):
    for j in range(2):

        plt.text(
            j,
            i,
            cm[i, j],
            ha="center",
            va="center"
        )

plt.tight_layout()

plt.savefig(
    OUTPUT_DIR / "confusion_matrix.png",
    dpi=150
)

plt.close()


# =========================================================
# THRESHOLD CHECK
# =========================================================

print("\nThreshold comparison:")

for t in [
    0.50,
    0.45,
    0.40,
    0.35,
    0.30
]:

    pred_t = (
        probabilities >= t
    ).astype(int)

    p = precision_score(
        y_test,
        pred_t,
        zero_division=0
    )

    r = recall_score(
        y_test,
        pred_t,
        zero_division=0
    )

    f = f1_score(
        y_test,
        pred_t,
        zero_division=0
    )

    print(
        f"Threshold {t:.2f} | "
        f"Precision={p:.3f} "
        f"Recall={r:.3f} "
        f"F1={f:.3f}"
    )


# =========================================================
# SAVE FLOAT MODEL
# =========================================================

model.save(
    OUTPUT_DIR / "baby_cry_model.keras"
)


# =========================================================
# FULL INT8 QUANTIZATION
# =========================================================

def representative_dataset():

    max_samples = min(
        200,
        len(X_train)
    )

    for i in range(max_samples):

        sample = X_train[
            i:i + 1
        ].astype(
            np.float32
        )

        yield [sample]


converter = tf.lite.TFLiteConverter.from_keras_model(
    model
)

converter.optimizations = [
    tf.lite.Optimize.DEFAULT
]

converter.representative_dataset = (
    representative_dataset
)

converter.target_spec.supported_ops = [
    tf.lite.OpsSet.TFLITE_BUILTINS_INT8
]

converter.inference_input_type = (
    tf.int8
)

converter.inference_output_type = (
    tf.int8
)

tflite_model = converter.convert()

tflite_path = (
    OUTPUT_DIR /
    "baby_cry_int8.tflite"
)

with open(
    tflite_path,
    "wb"
) as f:

    f.write(
        tflite_model
    )


# =========================================================
# MODEL SIZE
# =========================================================

size_bytes = os.path.getsize(
    tflite_path
)

size_kb = (
    size_bytes / 1024
)

print("\n==============================")
print("INT8 MODEL")
print("==============================")

print(
    f"Model size: "
    f"{size_bytes} bytes "
    f"({size_kb:.2f} KB)"
)


# =========================================================
# TFLITE INPUT / OUTPUT INFO
# =========================================================

interpreter = tf.lite.Interpreter(
    model_path=str(
        tflite_path
    )
)

interpreter.allocate_tensors()

input_details = (
    interpreter.get_input_details()[0]
)

output_details = (
    interpreter.get_output_details()[0]
)

print(
    "\nInput shape:",
    input_details["shape"]
)

print(
    "Input dtype:",
    input_details["dtype"]
)

print(
    "Input quantization:",
    input_details["quantization"]
)

print(
    "\nOutput shape:",
    output_details["shape"]
)

print(
    "Output dtype:",
    output_details["dtype"]
)

print(
    "Output quantization:",
    output_details["quantization"]
)


# =========================================================
# SAVE FEATURE SETTINGS
# =========================================================

settings_path = (
    OUTPUT_DIR /
    "FEATURE_SETTINGS.txt"
)

with open(
    settings_path,
    "w"
) as f:

    f.write(
        f"""Baby Cry Detection Feature Settings

Sample rate: {SAMPLE_RATE} Hz
Channels: mono
Audio window: {WINDOW_SECONDS} second
Samples per audio window: {WINDOW_SAMPLES}

Feature type: log-mel spectrogram

FFT size: {N_FFT}
Frame length: {WIN_LENGTH} samples
Hop length: {HOP_LENGTH} samples
Mel bins: {N_MELS}
Minimum frequency: {FMIN} Hz
Maximum frequency: {FMAX} Hz
Window function: Hann

Normalization mean: {mean}
Normalization std: {std}

Class labels:
0 = not_cry
1 = cry

Default decision threshold: {threshold}
"""
    )


print(
    "\nSaved feature settings to:",
    settings_path
)

print("\nTraining complete.")