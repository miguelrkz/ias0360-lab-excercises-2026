# IAS0360 Homework 2: On-Device Handwritten Digit Recognition and TinyML Model Optimization

**Author:** Miguel Robledo  
**UNI-ID:** 262762IV (miguro)  
**Platform:** Raspberry Pi Pico 2 W (RP2350 Dual-Core Arm Cortex-M33 at 150 MHz)  
**Display and Peripherals:** Waveshare 3.5" Touch LCD (320x480 ILI9486 SPI at 32 MHz, XPT2046 Resistive Touch Controller)

---

## 1. Project Overview

This project implements an on-device handwritten digit recognition pipeline for the MNIST dataset on the Raspberry Pi Pico 2 W. The application uses TensorFlow Lite for Microcontrollers (TFLM) to run neural network inference on an RP2350 processor connected to a 3.5" touchscreen LCD.

### Core Components:
- **Interactive Touchscreen Interface:**
  - A 280x280 pixel canvas on the 320x480 display captures stylus strokes.
  - Two buttons control operation: `[PREDICT]` triggers feature processing and inference, while `[CLEAR]` resets the drawing buffer.
  - A 10x10 box-averaging pooling step reduces the 280x280 canvas to 28x28 grayscale, inverts the background, and maps pixel values to [0.0, 1.0].
- **Dual-Mode Inference (Float32 and INT8 Quantization):**
  - The firmware supports both unquantized Float32 and full integer INT8 models.
  - Hardware benchmarks show 8.95 ms latency for INT8 versus 15.27 ms for Float32 (1.71x acceleration).
  - Quantization cuts flash memory consumption from 270.2 KB to 74.2 KB (3.6x reduction) without reducing prediction accuracy.
- **Accuracy Optimization Sweep (Step 5):**
  - 10 training configurations evaluate optimizers, learning rates, batch sizes, and epoch counts on the baseline dense topology (68,270 parameters).
  - The top configuration uses RMSprop (learning rate 0.0007, rho 0.9, 15 epochs, batch size 64) and achieves 97.58% validation accuracy and 100% (10/10) on synthetic digits.
- **Multi-Architecture Comparison (Step 6):**
  - Two convolutional models target microcontrollers: MobileNet-MCU (1,922 parameters, 9.8 KB INT8) and SqueezeNet-MCU (3,862 parameters, 12.7 KB INT8).
  - The dense baseline MLP provides higher validation accuracy (97.58%) than the compact convolutional networks (90.22% and 85.96%) because small 28x28 inputs lack spatial complexity.
- **Synthetic Touchscreen Data:**
  - A generator script produces 10 synthetic digit CSV files (28x28 uint8 values from 0 to 255) that simulate touchscreen strokes for repeatable offline tests.

---

## 2. Directory Structure

```
homework2/
├── build_firmware.sh                   # Script to build Pico 2 W firmware in Docker
├── flash_firmware.sh                   # Script to flash UF2 binary to Pico in BOOTSEL mode
├── train_and_export.py                 # Initial baseline training and INT8 quantization export
├── generate_synthetic_data.py          # Standalone generator for 10 synthetic digit CSVs
├── accuracy_optimization.py            # Step 5 hyperparameter sweep and table export
├── additional_architectures.py         # Step 6 MobileNet-MCU and SqueezeNet-MCU training
├── evaluate_all_models.py              # Benchmark script evaluating all 8 models in models/
├── models_comparison.csv               # CSV comparison across all 8 models
├── models_comparison.md                # Markdown comparison across all 8 models
├── step5_accuracy_optimization.csv     # Step 5 hyperparameter sweep CSV
├── baseline.jpeg                       # Screen capture: Float32 baseline (15.27 ms latency)
├── baseline_quantized.jpeg             # Screen capture: INT8 baseline (8.95 ms latency)
├── Report_Homework2_Miguel_Robledo.tex # IEEE conference paper source (3 pages)
├── Report_Homework2_Miguel_Robledo.pdf # Compiled IEEE conference report
├── models/                             # Model packages (model.tflite, C++ source, JSON metadata)
│   ├── baseline/                       # Initial Float32 baseline MLP
│   ├── baseline_quantized/             # Initial INT8 quantized baseline MLP
│   ├── baseline_optimized/             # Optimized Float32 MLP
│   ├── baseline_optimized_quantized/   # Optimized INT8 quantized MLP
│   ├── mobilenet/                      # MobileNet-MCU Float32
│   ├── mobilenet_quantized/            # MobileNet-MCU INT8 quantized
│   ├── squeezenet/                     # SqueezeNet-MCU Float32
│   └── squeezenet_quantized/           # SqueezeNet-MCU INT8 quantized
├── synthetic_digits/                   # 10 synthetic digit CSVs simulating touch canvas
│   ├── digit_0.csv ... digit_9.csv     # 28x28 comma-separated uint8 pixel values
│   └── labels.csv                      # True label assignments
└── lcd_sd_card_example/                # Raspberry Pi Pico 2 W C++ firmware
    ├── CMakeLists.txt                  # Pico SDK build configuration
    ├── main.cpp                        # Touch canvas, TFLM inference, and GUI loop
    ├── config/                         # Hardware GPIO pin configuration
    ├── lib/                            # LCD driver, touch driver, and FATFS SD driver
    └── models/                         # Compiled C++ arrays (mnist_model_data.h and .cpp)
```

---

## 3. How to Compile the Code

The build environment runs inside the course Docker container `ias0360-2026:latest`.

### Option A: From inside the homework2 directory
```bash
cd homework2
./build_firmware.sh pico2_w
```

### Option B: Using Docker run
```bash
docker run --rm -v "$(pwd)/..:/root" -w /root/homework2/lcd_sd_card_example ias0360-2026:latest bash -c "mkdir -p build && cd build && cmake -DPICO_BOARD=pico2_w .. && make -j\$(nproc)"
```

The build process produces the firmware binary:
```
homework2/lcd_sd_card_example/build/main.uf2
```

---

## 4. How to Flash and Run on the Embedded System

1. Put the Raspberry Pi Pico 2 W into BOOTSEL mode:
   - Hold down the white **BOOTSEL** button.
   - Insert the micro-USB cable into your computer.
   - Release the button after two seconds.
   - Verify the connection with `lsusb` (device appears as `Raspberry Pi RP2 Boot`).
2. Flash the firmware:
   ```bash
   ./flash_firmware.sh lcd_sd_card_example/build/main.uf2
   ```
   Or use picotool:
   ```bash
   picotool load -f lcd_sd_card_example/build/main.uf2 && picotool reboot
   ```
3. The board reboots, initializes the display and touch drivers, and renders the canvas.

---

## 5. Expected Output Structure

### A. Touchscreen Interface
The 320x480 screen shows three zones:
- **Left Control Panel (x: 10 to 90):**
  - `[PREDICT]` button (Blue, y: 70 to 125): starts downsampling and triggers TFLM inference.
  - `[CLEAR]` button (Red, y: 170 to 225): clears the drawing area.
- **Center Canvas (x: 100 to 380, y: 20 to 300):**
  - White 280x280 pixel square for drawing digits.
- **Right Telemetry Panel (x: 388 to 478):**
  - **PREDICTION:** Displays the recognized digit (0 to 9).
  - **CONFIDENCE:** Displays the softmax probability percentage (e.g., 98.6% or 99.2%).
  - **LATENCY:** Displays the timer count in milliseconds (e.g., 8.95 ms or 15.27 ms).

### B. Hardware Captures
Physical test results from the Pico 2 W display:
- **Float32 Unquantized Model (`baseline.jpeg`):**
  - Prediction: 3, Confidence: 98.6%, Latency: 15.27 ms
- **INT8 Quantized Model (`baseline_quantized.jpeg`):**
  - Prediction: 3, Confidence: 99.2%, Latency: 8.95 ms

### C. Serial Output
Connect a serial terminal to `/dev/ttyACM0` at 115200 baud:
```bash
picocom -b 115200 /dev/ttyACM0
```
Example log:
```text
======================================================
  IAS0360 Homework 2 - MNIST On-Device Digit Classifier
  Author: Miguel Robledo | Platform: Pico 2 W (RP2350)
======================================================
[INIT] Initializing LCD and Touch drivers...
[INIT] LCD initialized successfully (320x480).
[TFLM] Model data pointer: 0x1004a000, length: 76864 bytes
[TFLM] Tensor arena allocated: 120 KB
[TFLM] Input tensor: shape [1, 28, 28], type INT8, scale=0.00392, zp=-128
[TFLM] Output tensor: shape [1, 10], type INT8, scale=0.00390, zp=-128
[UI] Canvas ready. Draw digit and press PREDICT.

[INFERENCE] Running digit classification...
[INFERENCE] Predicted Class: 3 | Confidence: 99.2% | Latency: 8.95 ms
```

---

## 6. Model Training, Optimization and Benchmarking Reproduction

Run these commands inside the Docker container to reproduce all models and tables.

### 1. Generate Synthetic Digits
Creates 10 simulated touch drawing CSVs in `synthetic_digits/`:
```bash
docker run --rm -v "$(pwd)/..:/root" -w /root/homework2 ias0360-2026:latest python3 generate_synthetic_data.py
```

### 2. Step 5: Hyperparameter Accuracy Sweep
Trains 10 configurations on the baseline architecture (68,270 parameters), generates the comparison table, and saves the best model:
```bash
docker run --rm -v "$(pwd)/..:/root" -w /root/homework2 ias0360-2026:latest python3 accuracy_optimization.py
```
**Results (`step5_accuracy_optimization.csv`):**

| Optimizations / optimization method | inference average speed | memory size | validation accuracy | synthetic data (10 digits) |
|---|---|---|---|---|
| Initial model (Epochs = 10; learning rate = 0.001; batch size = 64) | 1.63 ms | 68,270 params (270.2 KB) | 97.21% | 100% (10/10) |
| Number of epochs = 10; learning rate = 0.05; batch size = 64 | 1.68 ms | 68,270 params (270.2 KB) | 89.22% | 70% (7/10) |
| Number of epochs = 10; learning rate = 0.005; batch size = 64 | 1.72 ms | 68,270 params (270.2 KB) | 96.39% | 90% (9/10) |
| Number of epochs = 15; learning rate = 0.0005; batch size = 64 | 1.67 ms | 68,270 params (270.2 KB) | 97.49% | 80% (8/10) |
| Batch size = 32; learning rate = 0.001; epochs = 10 | 1.66 ms | 68,270 params (270.2 KB) | 97.35% | 90% (9/10) |
| Batch size = 128; learning rate = 0.001; epochs = 12 | 1.69 ms | 68,270 params (270.2 KB) | 97.36% | 90% (9/10) |
| Optimizer = RMSprop (LR = 0.001, rho = 0.9); epochs = 10; batch size = 64 | 1.70 ms | 68,270 params (270.2 KB) | 97.18% | 100% (10/10) |
| **Optimizer = RMSprop (LR = 0.0007, rho = 0.9); epochs = 15; batch size = 64 (Best Model)** | **1.66 ms** | **68,270 params (270.2 KB)** | **97.58%** | **100% (10/10)** |
| Optimizer = SGD with Momentum (LR = 0.01, mom = 0.9); epochs = 15; batch size = 64 | 1.78 ms | 68,270 params (270.2 KB) | 97.50% | 100% (10/10) |
| Optimizer = Adam (LR = 0.0008); epochs = 15; batch size = 32 | 1.68 ms | 68,270 params (270.2 KB) | 97.51% | 90% (9/10) |

### 3. Step 6: Train MobileNet-MCU and SqueezeNet-MCU
Trains and quantizes both convolutional topologies:
```bash
docker run --rm -v "$(pwd)/..:/root" -w /root/homework2 ias0360-2026:latest python3 additional_architectures.py
```

### 4. Comprehensive Evaluation Across All 8 Models
Evaluates all models against the 10,000-sample test set and the 10 synthetic digits:
```bash
docker run --rm -v "$(pwd)/..:/root" -w /root/homework2 ias0360-2026:latest python3 evaluate_all_models.py
```
**Results (`models_comparison.csv` and `models_comparison.md`):**

| Optimizations / optimization method | inference average speed | memory size | validation accuracy | synthetic data (10 digits) |
|---|---|---|---|---|
| Initial model (Baseline MLP Float32) | 0.006 ms | 68,270 params (269.2 KB) | 97.58% | 100% (10/10) |
| Initial model (Baseline MLP INT8 Quantized) | 0.002 ms | 68,270 params (74.2 KB) | 97.47% | 100% (10/10) |
| Best Accuracy Optimized (Baseline MLP Float32) | 0.006 ms | 68,270 params (270.2 KB) | 97.58% | 100% (10/10) |
| Best Accuracy Optimized (Baseline MLP INT8 Quantized) | 0.002 ms | 68,270 params (75.1 KB) | 97.64% | 100% (10/10) |
| MobileNet-MCU (Float32) | 0.027 ms | 1,922 params (11.9 KB) | 91.40% | 60% (6/10) |
| MobileNet-MCU (INT8 Quantized) | 0.033 ms | 1,922 params (9.8 KB) | 90.22% | 50% (5/10) |
| SqueezeNet-MCU (Float32) | 0.013 ms | 3,862 params (20.5 KB) | 85.93% | 80% (8/10) |
| SqueezeNet-MCU (INT8 Quantized) | 0.011 ms | 3,862 params (12.7 KB) | 85.96% | 80% (8/10) |

---

## 7. Recompiling the LaTeX Report

Compile the 3-page IEEE conference paper report using `pdflatex`:
```bash
cd homework2
pdflatex -interaction=nonstopmode Report_Homework2_Miguel_Robledo.tex
pdflatex -interaction=nonstopmode Report_Homework2_Miguel_Robledo.tex
```
The resulting document is saved to:
```
homework2/Report_Homework2_Miguel_Robledo.pdf
```
