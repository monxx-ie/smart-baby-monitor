# Cry detector: tools and tests

The model comes from the ML role (`ml/output/baby_cry_int8.tflite`). The board runs it with our own
small C code (`firmware/src/cry.c`) instead of TensorFlow Lite Micro: the model is a 6 KB CNN with
only conv, max-pool, mean and fully connected layers, so a few hundred lines of C are enough and
use far less memory.

| File | Job |
|---|---|
| `tflite_reader.py` | reads the .tflite file (no TensorFlow needed) |
| `cry_ref.py` | numpy reference: librosa-style log-mel features and the int8 network with TFLite's integer arithmetic |
| `gen_headers.py` | writes `firmware/include/cry_model_data.h` (weights, scales) and `cry_feat_tables.h` (mel filters, window, FFT table) from the .tflite |
| `host_test.c`, `test_cry.py` | run `cry.c` on a PC and compare with the reference |

Regenerate after a new model: `python gen_headers.py ../../ml/output/baby_cry_int8.tflite ../../firmware/include`

Feature settings (from `ml/train.py`): 16 kHz, 1 s window (16000 samples), FFT 512, Hann window 400, hop 160,
20 mel bins 80 to 7600 Hz (Slaney scale and normalization), power spectrum, dB relative to the loudest
cell of the window, floor at -80 dB, then (x + 33.60) / 21.08. The padding at the window edges
is zeros (librosa 0.10 and newer); set `CRY_PAD_REFLECT 1` in `cry.h` for older versions.
