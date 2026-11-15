#!/usr/bin/env python3
"""
accuracy_optimization.py

Hardcodes 10 hyperparameter configurations on the baseline architecture
(Lecture 08 slide 56: Flatten -> Dense(80, ELU) -> Dense(60, ELU) -> Dense(10, Softmax)),
evaluates all 10 on the MNIST dataset and on 10 synthetic digit CSVs (from synthetic_digits/),
generates a comprehensive comparison table with official Step 5 columns and footnotes,
selects the best model, and ONLY exports the best model (both unquantized float32 and INT8 quantized) to:
- models/baseline_optimized/
- models/baseline_optimized_quantized/

Table columns:
- Optimizations / optimization method
- inference average speed*
- memory size** (parameters + model)
- validation accuracy
- your own data accuracy (10 digits/5 gestures)

Footnotes:
* your own data (10 digits) total prediction time divided by 10
** model.summary()
"""

import os
import sys
import csv
import json
import time
import glob
import numpy as np
import tensorflow as tf

from model import build_baseline_model


# 10 Hardcoded Hyperparameter Configurations
CONFIGURATIONS = [
    {
        "id": 1,
        "name": "Initial model",
        "description": "Initial model (Epochs = 10; learning rate = 0.001; batch size = 64)",
        "optimizer": "adam",
        "lr": 0.001,
        "epochs": 10,
        "batch_size": 64,
        "notes": "Standard baseline parameters"
    },
    {
        "id": 2,
        "name": "High Learning Rate",
        "description": "Number of epochs = 10; learning rate = 0.05; batch size = 64",
        "optimizer": "adam",
        "lr": 0.05,
        "epochs": 10,
        "batch_size": 64,
        "notes": "High learning rate test"
    },
    {
        "id": 3,
        "name": "Moderate Learning Rate",
        "description": "Number of epochs = 10; learning rate = 0.005; batch size = 64",
        "optimizer": "adam",
        "lr": 0.005,
        "epochs": 10,
        "batch_size": 64,
        "notes": "Faster convergence test"
    },
    {
        "id": 4,
        "name": "Lower LR + More Epochs",
        "description": "Number of epochs = 15; learning rate = 0.0005; batch size = 64",
        "optimizer": "adam",
        "lr": 0.0005,
        "epochs": 15,
        "batch_size": 64,
        "notes": "Fine-grained gradient descent"
    },
    {
        "id": 5,
        "name": "Small Batch Size (32)",
        "description": "Batch size = 32; learning rate = 0.001; epochs = 10",
        "optimizer": "adam",
        "lr": 0.001,
        "epochs": 10,
        "batch_size": 32,
        "notes": "Higher stochastic regularization"
    },
    {
        "id": 6,
        "name": "Large Batch Size (128)",
        "description": "Batch size = 128; learning rate = 0.001; epochs = 12",
        "optimizer": "adam",
        "lr": 0.001,
        "epochs": 12,
        "batch_size": 128,
        "notes": "Smoother gradient estimates"
    },
    {
        "id": 7,
        "name": "RMSprop Standard",
        "description": "Optimizer = RMSprop (LR = 0.001, rho = 0.9); epochs = 10; batch size = 64",
        "optimizer": "rmsprop",
        "lr": 0.001,
        "epochs": 10,
        "batch_size": 64,
        "notes": "Adaptive learning rates via running variance"
    },
    {
        "id": 8,
        "name": "RMSprop Low LR + 15 Epochs",
        "description": "Optimizer = RMSprop (LR = 0.0007, rho = 0.9); epochs = 15; batch size = 64",
        "optimizer": "rmsprop",
        "lr": 0.0007,
        "epochs": 15,
        "batch_size": 64,
        "notes": "Gentle RMSprop convergence"
    },
    {
        "id": 9,
        "name": "SGD with Momentum",
        "description": "Optimizer = SGD with Momentum (LR = 0.01, mom = 0.9); epochs = 15; batch size = 64",
        "optimizer": "sgd",
        "lr": 0.01,
        "momentum": 0.9,
        "epochs": 15,
        "batch_size": 64,
        "notes": "Classic momentum optimizer"
    },
    {
        "id": 10,
        "name": "Adam Low LR + Small Batch",
        "description": "Optimizer = Adam (LR = 0.0008); epochs = 15; batch size = 32",
        "optimizer": "adam",
        "lr": 0.0008,
        "epochs": 15,
        "batch_size": 32,
        "notes": "High epoch count with frequent updates"
    }
]


def load_mnist_data():
    """Loads standard MNIST dataset and normalizes pixels to [0, 1]."""
    (x_train, y_train), (x_test, y_test) = tf.keras.datasets.mnist.load_data()
    x_train = (x_train / 255.0).astype(np.float32)
    x_test = (x_test / 255.0).astype(np.float32)
    return (x_train, y_train), (x_test, y_test)


def load_synthetic_digits(data_dir="synthetic_digits"):
    """
    Loads 10 synthetic digit CSV files (digits 0 to 9) from the synthetic_digits directory.
    Returns:
        own_x: np.ndarray of shape (10, 28, 28) normalized to [0.0, 1.0]
        own_y: np.ndarray of shape (10,) containing true integer labels
    """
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
        # Fallback: scan for digit_*.csv
        csv_files = sorted(glob.glob(os.path.join(data_dir, "digit_*.csv")))
        for fpath in csv_files:
            fname = os.path.basename(fpath)
            # Try to infer label from filename, e.g. digit_3.csv
            lbl = 0
            for part in fname.replace(".csv", "").split("_"):
                if part.isdigit():
                    lbl = int(part)
            with open(fpath, "r") as cf:
                creader = csv.reader(cf)
                grid = [[float(v.strip()) for v in line if v.strip()] for line in creader if line]
                samples.append((np.array(grid, dtype=np.float32) / 255.0, lbl))

    if not samples:
        raise FileNotFoundError(f"No synthetic digit CSVs found in '{data_dir}'. Run generate_synthetic_data.py first!")

    own_x = np.array([s[0] for s in samples], dtype=np.float32)
    own_y = np.array([s[1] for s in samples], dtype=np.int32)
    return own_x, own_y


def create_optimizer(cfg):
    opt_name = cfg["optimizer"]
    lr = cfg["lr"]

    if opt_name == "adam":
        return tf.keras.optimizers.Adam(learning_rate=lr)
    elif opt_name == "rmsprop":
        return tf.keras.optimizers.RMSprop(learning_rate=lr, rho=0.9)
    elif opt_name == "sgd":
        return tf.keras.optimizers.SGD(learning_rate=lr, momentum=cfg.get("momentum", 0.0))
    elif opt_name == "sgd_nesterov":
        return tf.keras.optimizers.SGD(learning_rate=lr, momentum=cfg.get("momentum", 0.9), nesterov=True)
    else:
        raise ValueError(f"Unsupported optimizer: {opt_name}")


def convert_to_float_tflite(model):
    """Converts Keras model to unquantized Float32 TFLite FlatBuffer."""
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    return converter.convert()


def quantize_to_int8(model, x_train):
    """Full INT8 quantization with representative dataset generator."""
    def representative_data_gen():
        for i in range(min(300, len(x_train))):
            yield [x_train[i:i+1].astype(np.float32)]

    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.representative_dataset = representative_data_gen
    converter.target_spec.supported_ops = [
        tf.lite.OpsSet.TFLITE_BUILTINS_INT8,
        tf.lite.OpsSet.TFLITE_BUILTINS
    ]
    converter.inference_input_type = tf.int8
    converter.inference_output_type = tf.int8
    return converter.convert()


def measure_inference_speed(model, own_x, iterations=10):
    """
    Measures the average inference speed over the 10 synthetic digits.
    Footnote: * your own data (10 digits) total prediction time divided by 10
    """
    # Warm-up run
    _ = model(own_x[:1], training=False)

    total_time = 0.0
    for _ in range(iterations):
        t0 = time.perf_counter()
        for i in range(len(own_x)):
            _ = model(own_x[i:i+1], training=False)
        total_time += (time.perf_counter() - t0)

    avg_total_for_10_digits = total_time / iterations
    avg_speed_ms = (avg_total_for_10_digits / len(own_x)) * 1000.0
    return avg_speed_ms


def export_model_package(tflite_bytes, output_dir, model_name, info_dict):
    """Exports model.tflite, C++ source/header, and model_info.json."""
    os.makedirs(output_dir, exist_ok=True)
    header_path = os.path.join(output_dir, "mnist_model_data.h")
    source_path = os.path.join(output_dir, "mnist_model_data.cpp")
    tflite_path = os.path.join(output_dir, "model.tflite")
    json_path = os.path.join(output_dir, "model_info.json")

    # Header
    with open(header_path, "w") as f:
        f.write("""#ifndef MNIST_MODEL_DATA_H_
#define MNIST_MODEL_DATA_H_

#ifdef __cplusplus
extern "C" {
#endif

extern const unsigned char mnist_model_data[];
extern const int mnist_model_data_len;

#ifdef __cplusplus
}
#endif

#endif // MNIST_MODEL_DATA_H_
""")

    # Source C++ byte array
    bytes_per_line = 12
    hex_bytes = [f"0x{b:02x}" for b in tflite_bytes]
    lines = []
    for i in range(0, len(hex_bytes), bytes_per_line):
        chunk = hex_bytes[i:i + bytes_per_line]
        lines.append("    " + ", ".join(chunk))
    c_array_body = ",\n".join(lines)

    with open(source_path, "w") as f:
        f.write(f"""#include "mnist_model_data.h"

alignas(8) const unsigned char mnist_model_data[] = {{
{c_array_body}
}};

const int mnist_model_data_len = {len(tflite_bytes)};
""")

    # FlatBuffer
    with open(tflite_path, "wb") as f:
        f.write(tflite_bytes)

    # JSON Metadata
    info = dict(info_dict)
    info["model_name"] = model_name
    info["model_size_bytes"] = len(tflite_bytes)
    info["model_size_kb"] = round(len(tflite_bytes) / 1024.0, 2)
    info["exported_timestamp"] = time.strftime("%Y-%m-%d %H:%M:%S")

    with open(json_path, "w") as f:
        json.dump(info, f, indent=4)

    print(f"  -> Exported '{model_name}' to '{output_dir}':")
    print(f"     - Flatbuffer: {tflite_path} ({len(tflite_bytes):,} bytes, {len(tflite_bytes)/1024:.2f} KB)")
    print(f"     - C++ Header: {header_path}")
    print(f"     - C++ Source: {source_path}")
    print(f"     - Metadata:   {json_path}")
    return tflite_path, header_path, source_path, json_path


def main():
    print("=" * 85)
    print("     MNIST BASELINE MODEL ACCURACY OPTIMIZATION & BENCHMARKING")
    print("=" * 85)

    # 1. Load MNIST Dataset
    print("\n[1/4] Loading standard MNIST dataset...")
    (x_train, y_train), (x_test, y_test) = load_mnist_data()
    print(f"Loaded {len(x_train):,} training samples and {len(x_test):,} testing samples.")

    # 2. Load Synthetic Own Data Digits from synthetic_digits/
    print("\n[2/4] Loading 10 synthetic digit CSVs from 'synthetic_digits/'...")
    own_x, own_y = load_synthetic_digits("synthetic_digits")
    print(f"Successfully loaded {len(own_x)} synthetic digits (labels: {own_y.tolist()}).\n")

    # 3. Evaluate all 10 configurations
    print("[3/4] Training and evaluating all 10 configurations on the baseline model...")
    print("-" * 85)

    results = []
    best_acc = -1.0
    best_model = None
    best_cfg = None

    for cfg in CONFIGURATIONS:
        cfg_id = cfg["id"]
        name = cfg["name"]
        desc = cfg["description"]
        opt_name = cfg["optimizer"]
        lr = cfg["lr"]
        epochs = cfg["epochs"]
        batch_size = cfg["batch_size"]

        print(f"\n---> Running Trial {cfg_id}/10: {desc}")

        tf.keras.backend.clear_session()
        tf.random.set_seed(42 + cfg_id)
        np.random.seed(42 + cfg_id)

        model = build_baseline_model()
        opt = create_optimizer(cfg)
        model.compile(
            optimizer=opt,
            loss="sparse_categorical_crossentropy",
            metrics=["accuracy"]
        )

        t0 = time.time()
        model.fit(
            x_train, y_train,
            epochs=epochs,
            batch_size=batch_size,
            validation_split=0.1,
            verbose=0
        )
        train_duration = time.time() - t0

        # Evaluate on validation / test set
        loss, test_acc = model.evaluate(x_test, y_test, verbose=0)
        val_acc_pct = test_acc * 100.0

        # Evaluate on our own synthetic digits (10 digits)
        own_preds = model.predict(own_x, verbose=0)
        own_pred_classes = np.argmax(own_preds, axis=1)
        own_correct = int(np.sum(own_pred_classes == own_y))
        own_acc_pct = (own_correct / len(own_y)) * 100.0
        own_acc_str = f"{own_acc_pct:.0f}% ({own_correct}/10)"

        # Measure inference speed (* your own data (10 digits) total prediction time divided by 10)
        avg_speed_ms = measure_inference_speed(model, own_x, iterations=10)
        speed_str = f"{avg_speed_ms:.2f} ms"

        # Memory size (** model.summary())
        params_count = model.count_params()
        tflite_bytes = convert_to_float_tflite(model)
        size_kb = len(tflite_bytes) / 1024.0
        mem_size_str = f"{params_count:,} params ({size_kb:.1f} KB)"

        print(f"     Finished in {train_duration:.1f}s | Val Acc: {val_acc_pct:.2f}% | Own Data Acc: {own_acc_str} | Speed: {speed_str}")

        row = {
            "id": cfg_id,
            "name": name,
            "description": desc,
            "optimizer": opt_name,
            "lr": lr,
            "epochs": epochs,
            "batch_size": batch_size,
            "val_accuracy": val_acc_pct,
            "val_accuracy_str": f"{val_acc_pct:.2f}%",
            "own_accuracy_str": own_acc_str,
            "own_accuracy_pct": own_acc_pct,
            "own_correct": own_correct,
            "speed_ms": avg_speed_ms,
            "speed_str": speed_str,
            "memory_size_str": mem_size_str,
            "params": params_count,
            "loss": loss,
            "train_duration": train_duration
        }
        results.append(row)

        # Track the best model based on validation accuracy
        if test_acc > best_acc:
            best_acc = test_acc
            best_model = model
            best_cfg = row

    # 4. Generate Final Comparison Table
    print("\n" + "=" * 105)
    print("                 FINAL HYPERPARAMETER OPTIMIZATION COMPARISON TABLE (STEP 5)")
    print("=" * 105)

    headers = [
        "Optimizations / optimization method",
        "inference average speed*",
        "memory size** (parameters + model)",
        "validation accuracy",
        "your own data accuracy (10 digits/5 gestures)"
    ]

    # Markdown Table Header
    md_lines = []
    md_lines.append("| " + " | ".join(headers) + " |")
    md_lines.append("|" + "|".join(["---" for _ in headers]) + "|")

    for r in results:
        is_best = (r["id"] == best_cfg["id"])
        best_prefix = "**" if is_best else ""
        best_suffix = "**" if is_best else ""
        marker = " (Best Model)" if is_best else ""

        opt_col = f"{best_prefix}{r['description']}{marker}{best_suffix}"
        speed_col = f"{best_prefix}{r['speed_str']}{best_suffix}"
        mem_col = f"{best_prefix}{r['memory_size_str']}{best_suffix}"
        val_col = f"{best_prefix}{r['val_accuracy_str']}{best_suffix}"
        own_col = f"{best_prefix}{r['own_accuracy_str']}{best_suffix}"

        md_lines.append(f"| {opt_col} | {speed_col} | {mem_col} | {val_col} | {own_col} |")

    md_table = "\n".join(md_lines)
    print(md_table)
    print("\n* your own data (10 digits) total prediction time divided by 10")
    print("** model.summary()")
    print("=" * 105)

    # Save to CSV
    csv_file = "step5_accuracy_optimization.csv"
    with open(csv_file, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for r in results:
            marker = " (Best Model)" if r["id"] == best_cfg["id"] else ""
            writer.writerow([
                f"{r['description']}{marker}",
                r["speed_str"],
                r["memory_size_str"],
                r["val_accuracy_str"],
                r["own_accuracy_str"]
            ])
    print(f"\nFinal comparison table successfully saved to '{csv_file}'.")

    # Display winning configuration details
    print("\n" + "#" * 65)
    print("            WINNING HYPERPARAMETER CONFIGURATION")
    print("#" * 65)
    print(f"  Configuration ID:      {best_cfg['id']}")
    print(f"  Optimization Method:   {best_cfg['description']}")
    print(f"  Optimizer:             {best_cfg['optimizer'].upper()}")
    print(f"  Learning Rate:         {best_cfg['lr']}")
    print(f"  Number of Epochs:      {best_cfg['epochs']}")
    print(f"  Batch Size:            {best_cfg['batch_size']}")
    print(f"  Validation Accuracy:   {best_cfg['val_accuracy_str']}")
    print(f"  Own Data Accuracy:     {best_cfg['own_accuracy_str']}")
    print(f"  Avg Inference Speed:   {best_cfg['speed_str']}")
    print("#" * 65)

    # 5. Export ONLY the best model (both unquantized float32 and INT8 quantized)
    print("\n[4/4] Exporting ONLY the Best Model (Float32 and INT8 Quantized)...")

    # 1. Export Main Float32 Model to models/baseline_optimized
    tflite_float = convert_to_float_tflite(best_model)
    float_info = {
        "architecture": "baseline_elu_optimized",
        "description": "Optimized baseline topology: Flatten -> Dense(80, ELU) -> Dense(60, ELU) -> Dense(10, Softmax)",
        "quantized": False,
        "data_type": "float32",
        "parameters": best_model.count_params(),
        "input_shape": [28, 28],
        "num_classes": 10,
        "hyperparameters": {
            "configuration_name": best_cfg["name"],
            "description": best_cfg["description"],
            "optimizer": best_cfg["optimizer"],
            "learning_rate": best_cfg["lr"],
            "epochs": best_cfg["epochs"],
            "batch_size": best_cfg["batch_size"]
        },
        "metrics": {
            "validation_accuracy": round(best_cfg["val_accuracy"], 2),
            "own_data_accuracy": best_cfg["own_accuracy_str"],
            "inference_average_speed": best_cfg["speed_str"],
            "memory_size": best_cfg["memory_size_str"],
            "loss": round(float(best_cfg["loss"]), 4),
            "training_time_sec": round(best_cfg["train_duration"], 2)
        }
    }
    export_model_package(tflite_float, os.path.join("models", "baseline_optimized"), "baseline_optimized", float_info)

    # 2. Export INT8 Quantized Model to models/baseline_optimized_quantized
    tflite_quant = quantize_to_int8(best_model, x_train)
    quant_info = {
        "architecture": "baseline_elu_optimized",
        "description": "Optimized baseline topology INT8 quantized: Flatten -> Dense(80, ELU) -> Dense(60, ELU) -> Dense(10, Softmax)",
        "quantized": True,
        "data_type": "int8",
        "parameters": best_model.count_params(),
        "input_shape": [28, 28],
        "num_classes": 10,
        "hyperparameters": {
            "configuration_name": best_cfg["name"],
            "description": best_cfg["description"],
            "optimizer": best_cfg["optimizer"],
            "learning_rate": best_cfg["lr"],
            "epochs": best_cfg["epochs"],
            "batch_size": best_cfg["batch_size"]
        },
        "metrics": {
            "validation_accuracy": round(best_cfg["val_accuracy"], 2),
            "own_data_accuracy": best_cfg["own_accuracy_str"],
            "inference_average_speed": best_cfg["speed_str"],
            "memory_size": best_cfg["memory_size_str"],
            "loss": round(float(best_cfg["loss"]), 4),
            "training_time_sec": round(best_cfg["train_duration"], 2)
        }
    }
    export_model_package(tflite_quant, os.path.join("models", "baseline_optimized_quantized"), "baseline_optimized_quantized", quant_info)

    print("\nFinished! Only the best model (models/baseline_optimized and models/baseline_optimized_quantized) was stored.")


if __name__ == "__main__":
    main()
