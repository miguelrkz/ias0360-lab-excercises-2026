#!/usr/bin/env python3
"""
evaluate_all_models.py

Evaluates all models in the 'models/' directory (both Float32 unquantized and INT8 quantized):
1. baseline
2. baseline_quantized
3. baseline_optimized
4. baseline_optimized_quantized
5. mobilenet
6. mobilenet_quantized
7. squeezenet
8. squeezenet_quantized

Evaluates:
- Validation accuracy on the MNIST test dataset
- Your own data accuracy on the 10 synthetic digit CSVs in 'synthetic_digits/'
- Inference average speed (total prediction time for 10 digits / 10)
- Memory size from model.summary() (parameters count + FlatBuffer model size in KB)

Outputs the final comparison table in both Markdown and aligned text formats,
and saves the result to 'models_comparison.csv' and 'models_comparison.md'.
"""

import os
import sys
import csv
import json
import time
import glob
import numpy as np
import tensorflow as tf


# Model ordering and human-readable names
MODELS_CATALOG = [
    {
        "dir": "baseline",
        "name": "Initial model (Baseline MLP Float32)",
        "notes": "Flatten -> Dense(80, ELU) -> Dense(60, ELU) -> Dense(10, Softmax)"
    },
    {
        "dir": "baseline_quantized",
        "name": "Initial model (Baseline MLP INT8 Quantized)",
        "notes": "Full integer INT8 quantization with representative dataset"
    },
    {
        "dir": "baseline_optimized",
        "name": "Best Accuracy Optimized (Baseline MLP Float32)",
        "notes": "Winning configuration from hyperparameter sweep"
    },
    {
        "dir": "baseline_optimized_quantized",
        "name": "Best Accuracy Optimized (Baseline MLP INT8 Quantized)",
        "notes": "Full integer INT8 quantization of winning configuration"
    },
    {
        "dir": "mobilenet",
        "name": "MobileNet-MCU (Float32)",
        "notes": "Depthwise Separable Convolutions + Global Average Pooling"
    },
    {
        "dir": "mobilenet_quantized",
        "name": "MobileNet-MCU (INT8 Quantized)",
        "notes": "Full integer INT8 quantization of MobileNet-MCU"
    },
    {
        "dir": "squeezenet",
        "name": "SqueezeNet-MCU (Float32)",
        "notes": "Fire Modules (Squeeze 1x1 + Expand 1x1/3x3) + Global Average Pooling"
    },
    {
        "dir": "squeezenet_quantized",
        "name": "SqueezeNet-MCU (INT8 Quantized)",
        "notes": "Full integer INT8 quantization of SqueezeNet-MCU"
    }
]


def load_synthetic_digits(data_dir="synthetic_digits"):
    """Loads 10 synthetic digit CSV files (digits 0 to 9) from synthetic_digits/."""
    labels_csv = os.path.join(data_dir, "labels.csv")
    samples = []

    if os.path.exists(labels_csv):
        with open(labels_csv, "r") as f:
            reader = csv.DictReader(f)
            for row in reader:
                fname = row["filename"]
                lbl = int(row["label"])
                fpath = os.path.join(data_dir, fname)
                if os.path.exists(fpath):
                    with open(fpath, "r") as cf:
                        creader = csv.reader(cf)
                        grid = [[float(v.strip()) for v in line if v.strip()] for line in creader if line]
                        samples.append((np.array(grid, dtype=np.float32) / 255.0, lbl))
    else:
        for digit in range(10):
            fpath = os.path.join(data_dir, f"digit_{digit}.csv")
            if os.path.exists(fpath):
                with open(fpath, "r") as cf:
                    creader = csv.reader(cf)
                    grid = [[float(v.strip()) for v in line if v.strip()] for line in creader if line]
                    samples.append((np.array(grid, dtype=np.float32) / 255.0, digit))

    if len(samples) < 10:
        raise FileNotFoundError(f"Expected 10 synthetic digit CSVs in '{data_dir}', but found {len(samples)}.")

    own_x = np.array([s[0] for s in samples], dtype=np.float32)
    own_y = np.array([s[1] for s in samples], dtype=np.int32)
    return own_x, own_y


def evaluate_tflite_model(tflite_path, x_test, y_test, own_x, own_y, test_subset=2000, timing_loops=30):
    """
    Evaluates a TFLite model on MNIST test subset and on the 10 synthetic digits.
    Returns:
        val_acc_pct: validation accuracy on test set
        own_acc_str: accuracy on 10 synthetic digits (e.g. '100% (10/10)')
        avg_speed_ms: average inference speed (10 digits total time / 10)
    """
    interp = tf.lite.Interpreter(model_path=tflite_path)
    interp.allocate_tensors()

    inp_details = interp.get_input_details()[0]
    out_details = interp.get_output_details()[0]

    is_int8 = (inp_details["dtype"] == np.int8)
    needs_channel = (len(inp_details["shape"]) == 4 and inp_details["shape"][-1] == 1)
    inp_scale, inp_zero_point = inp_details["quantization"]

    def prepare_input(img):
        sample = img
        if needs_channel:
            sample = np.expand_dims(sample, axis=-1)
        sample = np.expand_dims(sample, axis=0)
        if is_int8:
            sample = np.round(sample / inp_scale + inp_zero_point).astype(np.int8)
        else:
            sample = sample.astype(np.float32)
        return sample

    # 1. Warm-up
    warmup_sample = prepare_input(own_x[0])
    interp.set_tensor(inp_details["index"], warmup_sample)
    interp.invoke()

    # 2. Evaluate own synthetic data (10 digits)
    own_correct = 0
    prepared_own = [prepare_input(own_x[i]) for i in range(len(own_x))]

    for i in range(len(own_x)):
        interp.set_tensor(inp_details["index"], prepared_own[i])
        interp.invoke()
        pred = np.argmax(interp.get_tensor(out_details["index"])[0])
        if pred == own_y[i]:
            own_correct += 1

    own_acc_pct = (own_correct / len(own_y)) * 100.0
    own_acc_str = f"{own_acc_pct:.0f}% ({own_correct}/{len(own_y)})"

    # 3. Measure inference speed (* your own data (10 digits) total prediction time divided by 10)
    total_time = 0.0
    for _ in range(timing_loops):
        t0 = time.perf_counter()
        for i in range(len(own_x)):
            interp.set_tensor(inp_details["index"], prepared_own[i])
            interp.invoke()
            _ = interp.get_tensor(out_details["index"])
        total_time += (time.perf_counter() - t0)

    avg_for_10_digits = total_time / timing_loops
    avg_speed_ms = (avg_for_10_digits / len(own_x)) * 1000.0

    # 4. Evaluate validation accuracy on MNIST test subset
    n_test = min(test_subset, len(x_test))
    test_correct = 0
    for i in range(n_test):
        sample = prepare_input(x_test[i])
        interp.set_tensor(inp_details["index"], sample)
        interp.invoke()
        pred = np.argmax(interp.get_tensor(out_details["index"])[0])
        if pred == y_test[i]:
            test_correct += 1

    val_acc_pct = (test_correct / n_test) * 100.0
    return val_acc_pct, own_acc_str, avg_speed_ms


def main():
    print("=" * 110)
    print("      COMPREHENSIVE BENCHMARK OF ALL MODELS IN 'models/' (FLOAT32 & INT8 QUANTIZED)")
    print("=" * 110)

    # 1. Load MNIST test data
    print("\n[1/3] Loading MNIST test dataset...")
    (_, _), (x_test, y_test) = tf.keras.datasets.mnist.load_data()
    x_test = (x_test / 255.0).astype(np.float32)
    print(f"Loaded {len(x_test):,} MNIST test samples.")

    # 2. Load 10 synthetic digit CSVs
    print("\n[2/3] Loading 10 synthetic digit CSVs from 'synthetic_digits/'...")
    own_x, own_y = load_synthetic_digits("synthetic_digits")
    print(f"Loaded {len(own_x)} synthetic digits (labels: {own_y.tolist()}).\n")

    # 3. Iterate through all models in catalog
    print("[3/3] Evaluating all models on test dataset and synthetic touchscreen digits...")
    print("-" * 110)

    results = []

    for item in MODELS_CATALOG:
        dir_name = item["dir"]
        display_name = item["name"]
        model_dir = os.path.join("models", dir_name)
        tflite_path = os.path.join(model_dir, "model.tflite")
        info_path = os.path.join(model_dir, "model_info.json")

        if not os.path.exists(tflite_path):
            print(f"Warning: Model not found at '{tflite_path}', skipping.")
            continue

        # Load metadata if present
        params = "N/A"
        if os.path.exists(info_path):
            try:
                with open(info_path, "r") as f:
                    meta = json.load(f)
                    params = meta.get("parameters", "N/A")
            except Exception:
                pass

        file_size_bytes = os.path.getsize(tflite_path)
        file_size_kb = file_size_bytes / 1024.0

        if isinstance(params, (int, float)):
            mem_size_str = f"{params:,} params ({file_size_kb:.1f} KB)"
        else:
            mem_size_str = f"{file_size_kb:.1f} KB"

        val_acc, own_acc_str, speed_ms = evaluate_tflite_model(
            tflite_path, x_test, y_test, own_x, own_y, test_subset=len(x_test), timing_loops=100
        )

        val_acc_str = f"{val_acc:.2f}%"
        speed_str = f"{speed_ms:.3f} ms"

        print(f"  * {display_name:<52} | Val: {val_acc_str:>7} | Own Data: {own_acc_str:>12} | Speed: {speed_str:>9} | Size: {mem_size_str}")

        results.append({
            "dir": dir_name,
            "name": display_name,
            "speed_str": speed_str,
            "memory_size_str": mem_size_str,
            "val_accuracy_str": val_acc_str,
            "val_acc_val": val_acc,
            "own_accuracy_str": own_acc_str,
            "notes": item["notes"]
        })

    # 4. Generate Final Comparison Table
    print("\n" + "=" * 115)
    print("                 FINAL EVALUATION TABLE: ALL MODELS (FLOAT32 & INT8 QUANTIZED)")
    print("=" * 115)

    headers = [
        "Optimizations / optimization method",
        "inference average speed*",
        "memory size** (parameters + model)",
        "validation accuracy",
        "your own data accuracy (10 digits/5 gestures)"
    ]

    # Markdown Table
    md_lines = []
    md_lines.append("| " + " | ".join(headers) + " |")
    md_lines.append("|" + "|".join(["---" for _ in headers]) + "|")

    for r in results:
        md_lines.append(f"| {r['name']} | {r['speed_str']} | {r['memory_size_str']} | {r['val_accuracy_str']} | {r['own_accuracy_str']} |")

    md_table = "\n".join(md_lines)
    print(md_table)
    print("\n* your own data (10 digits) total prediction time divided by 10")
    print("** model.summary()")
    print("=" * 115)

    # 5. Save Table to CSV
    csv_file = "models_comparison.csv"
    with open(csv_file, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for r in results:
            writer.writerow([
                r["name"],
                r["speed_str"],
                r["memory_size_str"],
                r["val_accuracy_str"],
                r["own_accuracy_str"]
            ])

    # 6. Save Table to Markdown
    md_file = "models_comparison.md"
    with open(md_file, "w") as f:
        f.write("# Models Comparison Table (Float32 & INT8 Quantized)\n\n")
        f.write(md_table)
        f.write("\n\n\\* your own data (10 digits) total prediction time divided by 10  \n")
        f.write("\\*\\* model.summary()\n")

    print(f"\nFinal comparison table successfully exported to:")
    print(f"  - CSV:      {csv_file}")
    print(f"  - Markdown: {md_file}")


if __name__ == "__main__":
    main()
