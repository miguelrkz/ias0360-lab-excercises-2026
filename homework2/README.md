# IAS0360 Homework 2: On-Device Handwritten Digit Recognition & TinyML Model Optimization

**Author:** Miguel Robledo  
**UNI-ID:** 262762IV (miguro)  
**Platform:** Raspberry Pi Pico 2 W (RP2350 Dual-Core Arm Cortex-M33 @ 150 MHz)  
**Display & Peripherals:** Waveshare 3.5" Touch LCD (320x480 ILI9486 SPI @ 32 MHz, XPT2046 Resistive Touch Controller)

---

## 1. Project Overview

This project implements an end-to-end TinyML handwritten digit classification system deployed on the **Raspberry Pi Pico 2 W**. The system enables real-time touchscreen digit drawing, feature extraction, and neural network inference directly on the RP2350 microcontroller using **TensorFlow Lite for Microcontrollers (TFLM)**.

### Key Capabilities:
- **Interactive Touchscreen GUI & Drawing Canvas:**
  - Responsive drawing canvas ($280 \times 280$ pixels) operating on a Waveshare 3.5" LCD ($320 \times 480$).
  - Real-time touch point capture with tactile `[PREDICT]` and `[CLEAR]` interactive buttons.
  - Spatial $10 \times 10$ box-averaging pooling downsampling to MNIST-standard $28 \times 28$ grayscale format with background inversion and normalization.
- **Dual-Mode On-Device Inference (Float32 vs. INT8 Quantization):**
  - Full support for both unquantized Float32 and full integer INT8 quantized neural network inference on-device.
  - Measured on-device latency: **~8.9 ms** for INT8 quantized vs. **~15.3 ms** for unquantized Float32 (1.71$\times$ speedup, 3.6$\times$ flash memory footprint reduction).
  - Real-time on-screen reporting of predicted digit ($0..9$), classification confidence percentage, and inference latency in milliseconds.
- **Accuracy Optimization Sweep (Step 5):**
  - Systematic exploration of 10 hyperparameter configurations (learning rates, optimizers, batch sizes, epochs) on the baseline MLP topology ($68,270$ parameters).
  - Winning model achieves **97.58%** validation accuracy and **100% (10/10)** accuracy on own synthetic digits.
  - Generates the official comparison table with required columns and footnotes.
- **Multi-Architecture TinyML Exploration (Step 6):**
  - Implementation and benchmarking of three distinct topologies: Baseline MLP, **MobileNet-MCU** (Depthwise Separable Convolutions), and **SqueezeNet-MCU** (Fire Modules).
  - Compact memory footprints: MobileNet ($1,922$ parameters, $9.8\text{ KB}$ INT8) and SqueezeNet ($3,862$ parameters, $12.7\text{ KB}$ INT8).
- **Synthetic Touchscreen Dataset Pipeline:**
  - Standalone generator creating 10 synthetic digit CSVs ($28 \times 28$, uint8 $0..255$) mimicking Pico 2 W touchscreen stroke capture for repeatable offline validation.
- **Automated Comprehensive Benchmark:**
  - Evaluates all 8 models in `models/` (Float32 and INT8) and exports comparison tables in both CSV and Markdown formats.

---

## 2. Directory Structure

```
homework2/
├── build_firmware.sh                   # Helper script to build Pico 2 W firmware in Docker
├── flash_firmware.sh                   # Helper script to flash UF2 to Pico in BOOTSEL mode
├── train_and_export.py                 # Initial baseline training & INT8 quantization export
├── generate_synthetic_data.py          # Standalone 10 synthetic digit generator (CSVs)
├── accuracy_optimization.py            # Step 5 hyperparameter sweep & table generation
├── additional_architectures.py         # Step 6 MobileNet-MCU & SqueezeNet-MCU training
├── evaluate_all_models.py              # Final benchmark evaluating all 8 models in models/
├── models_comparison.csv               # Comprehensive CSV comparison across all 8 models
├── models_comparison.md                # Comprehensive Markdown comparison across all 8 models
├── step5_accuracy_optimization.csv     # Step 5 hyperparameter sweep comparison CSV
├── baseline.jpeg                       # On-device capture: Float32 baseline (15.27 ms latency)
├── baseline_quantized.jpeg             # On-device capture: INT8 baseline (8.95 ms latency)
├── Report_Homework2_Miguel_Robledo.tex # IEEE conference paper source (1-3 pages)
├── Report_Homework2_Miguel_Robledo.pdf # Compiled IEEE conference report
├── models/                             # Exported model packages (model.tflite, C++ source, JSON)
│   ├── baseline/                       # Initial Float32 baseline MLP
│   ├── baseline_quantized/             # Initial INT8 quantized baseline MLP
│   ├── baseline_optimized/             # Best Accuracy Optimized Float32 MLP
│   ├── baseline_optimized_quantized/   # Best Accuracy Optimized INT8 quantized MLP
│   ├── mobilenet/                      # MobileNet-MCU Float32
│   ├── mobilenet_quantized/            # MobileNet-MCU INT8 quantized
│   ├── squeezenet/                     # SqueezeNet-MCU Float32
│   └── squeezenet_quantized/           # SqueezeNet-MCU INT8 quantized
├── synthetic_digits/                   # 10 synthetic digit CSVs simulating touch canvas
│   ├── digit_0.csv ... digit_9.csv     # 28x28 comma-separated uint8 pixel values
│   └── labels.csv                      # True label mapping
└── lcd_sd_card_example/                # Raspberry Pi Pico 2 W C++ firmware
    ├── CMakeLists.txt                  # Pico SDK build configuration
    ├── main.cpp                        # Touch drawing canvas, TFLM inference & GUI
    ├── config/                         # Hardware GPIO pinout configuration
    ├── lib/                            # LCD driver, touch driver, FATFS SD driver
    └── models/                         # Compiled-in model C++ arrays (mnist_model_data.h/cpp)
```

---

## 3. How to Compile the Code

The build environment is pre-configured in the Docker container `ias0360-2026`.

### Option A: Using the provided build script
From the repository root or `homework2/` directory:
```bash
cd homework2
./build_firmware.sh pico2_w
```

### Option B: From the host machine via Docker run
```bash
docker run --rm -v "$(pwd)/..:/root" -w /root/homework2/lcd_sd_card_example ias0360-2026:latest bash -c "mkdir -p build && cd build && cmake -DPICO_BOARD=pico2_w .. && make -j\$(nproc)"
```

The resulting executable binary will be generated at:
```
homework2/lcd_sd_card_example/build/main.uf2
```

---

## 4. How to Flash and Run on the Embedded System

1. Put the Raspberry Pi Pico 2 W into BOOTSEL mode:
   - Hold the white **BOOTSEL** button on the Pico board.
   - Connect the micro-USB cable to your PC.
   - Release the button after 2 seconds.
   - Verify with `lsusb`: device appears as **"Raspberry Pi RP2 Boot"**.
2. Flash the compiled firmware using the flashing script:
   ```bash
   ./flash_firmware.sh lcd_sd_card_example/build/main.uf2
   ```
   Or manually copy:
   ```bash
   picotool load -f lcd_sd_card_example/build/main.uf2 && picotool reboot
   ```
3. Once flashed, the Pico reboots automatically, initializes the ILI9486 display and XPT2046 touch controller, and renders the interactive drawing interface.

---

## 5. Expected Output Structure

### A. Touchscreen GUI and On-Device Classification Output
The Waveshare 3.5" LCD ($320 \times 480$) layout is structured as follows:
- **Left Panel ($x: 10..90$):**
  - `[PREDICT]` button (Blue, $y: 70..125$): triggers downsampling, normalization, and TFLM inference.
  - `[CLEAR]` button (Red, $y: 170..225$): clears canvas buffer and resets result labels.
- **Center Canvas ($x: 100..380, y: 20..300$):**
  - $280 \times 280$ white drawing canvas with border.
  - Users draw digits with a stylus or finger.
- **Right Telemetry Panel ($x: 388..478$):**
  - **PREDICTION:** Displays classified digit ($0..9$) in blue.
  - **CONFIDENCE:** Displays softmax probability score (e.g. `98.6%` or `99.2%`).
  - **LATENCY:** Displays exact hardware execution time in milliseconds (e.g. `8.95 ms` for INT8, `15.27 ms` for Float32).

### B. Hardware Verification Captures
On-device physical tests on Raspberry Pi Pico 2 W:
- **Float32 Unquantized Model (`baseline.jpeg`):**
  - Prediction: `3` | Confidence: `98.6%` | Measured Latency: **15.27 ms**
- **INT8 Quantized Model (`baseline_quantized.jpeg`):**
  - Prediction: `3` | Confidence: `99.2%` | Measured Latency: **8.95 ms**
  - Demonstrates a **1.71$\times$ latency speedup** and **72.4% memory reduction** directly on the RP2350 Cortex-M33 hardware.

### C. Serial Console Output
Connect using your preferred serial terminal (e.g. `picocom`, `minicom`, or `screen`):
```bash
picocom -b 115200 /dev/ttyACM0
```
Expected boot and inference log:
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

## 6. Model Training, Optimization & Benchmarking Reproduction

All Python training and evaluation scripts run inside the `ias0360-2026:latest` Docker environment.

### 1. Synthetic Touchscreen Digit Generation
Generates 10 simulated touchscreen CSV files in `synthetic_digits/`:
```bash
docker run --rm -v "$(pwd)/..:/root" -w /root/homework2 ias0360-2026:latest python3 generate_synthetic_data.py
```

### 2. Step 5: Baseline Accuracy Optimization Sweep
Sweeps 10 hyperparameter configurations on the baseline architecture ($68,270$ parameters), generates the official comparison table, and exports only the best model:
```bash
docker run --rm -v "$(pwd)/..:/root" -w /root/homework2 ias0360-2026:latest python3 accuracy_optimization.py
```
**Results Summary (`step5_accuracy_optimization.csv`):**

| Optimizations / optimization method | inference average speed* | memory size** (parameters + model) | validation accuracy | your own data accuracy (10 digits/5 gestures) |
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

*\* your own data (10 digits) total prediction time divided by 10*  
*\*\* model.summary()*

### 3. Step 6: Additional TinyML Architectures
Trains and exports MobileNet-MCU and SqueezeNet-MCU:
```bash
docker run --rm -v "$(pwd)/..:/root" -w /root/homework2 ias0360-2026:latest python3 additional_architectures.py
```

### 4. Final Comprehensive Benchmark of All Models
Evaluates all 8 models in `models/` on the full MNIST test set and the 10 synthetic touchscreen digits:
```bash
docker run --rm -v "$(pwd)/..:/root" -w /root/homework2 ias0360-2026:latest python3 evaluate_all_models.py
```
**Final Benchmark Output (`models_comparison.csv` / `models_comparison.md`):**

| Optimizations / optimization method | inference average speed* | memory size** (parameters + model) | validation accuracy | your own data accuracy (10 digits/5 gestures) |
|---|---|---|---|---|
| Initial model (Baseline MLP Float32) | 0.006 ms | 68,270 params (269.2 KB) | 97.58% | 100% (10/10) |
| Initial model (Baseline MLP INT8 Quantized) | 0.002 ms | 68,270 params (74.2 KB) | 97.47% | 100% (10/10) |
| Best Accuracy Optimized (Baseline MLP Float32) | 0.006 ms | 68,270 params (270.2 KB) | 97.58% | 100% (10/10) |
| Best Accuracy Optimized (Baseline MLP INT8 Quantized) | 0.002 ms | 68,270 params (75.1 KB) | 97.64% | 100% (10/10) |
| MobileNet-MCU (Float32) | 0.027 ms | 1,922 params (11.9 KB) | 91.40% | 60% (6/10) |
| MobileNet-MCU (INT8 Quantized) | 0.033 ms | 1,922 params (9.8 KB) | 90.22% | 50% (5/10) |
| SqueezeNet-MCU (Float32) | 0.013 ms | 3,862 params (20.5 KB) | 85.93% | 80% (8/10) |
| SqueezeNet-MCU (INT8 Quantized) | 0.011 ms | 3,862 params (12.7 KB) | 85.96% | 80% (8/10) |

*\* your own data (10 digits) total prediction time divided by 10*  
*\*\* model.summary()*

---

## 7. Recompiling the LaTeX Report

The IEEE conference paper report is generated using `pdflatex`:
```bash
cd homework2
pdflatex -interaction=nonstopmode Report_Homework2_Miguel_Robledo.tex
pdflatex -interaction=nonstopmode Report_Homework2_Miguel_Robledo.tex
```
The output PDF is saved at:
```
homework2/Report_Homework2_Miguel_Robledo.pdf
```
(Verified: strictly within the 1--3 page requirement).
