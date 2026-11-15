#!/usr/bin/env python3
"""
additional_architectures.py

Trains MobileNet-MCU and SqueezeNet-MCU on MNIST, evaluates their test accuracy,
and exports both the main float32 models and full INT8 quantized models to:
- models/mobilenet/
- models/mobilenet_quantized/
- models/squeezenet/
- models/squeezenet_quantized/
Generates model.tflite, mnist_model_data.h, mnist_model_data.cpp, and model_info.json for each.
"""

import os
import sys
import json
import time
import numpy as np
import tensorflow as tf

from model import build_mobilenet_model, build_squeezenet_model


def load_mnist_data():
    """Load and normalize MNIST data with channel dimension (28, 28, 1)."""
    (x_train, y_train), (x_test, y_test) = tf.keras.datasets.mnist.load_data()
    x_train = (x_train / 255.0).astype(np.float32)[..., np.newaxis]
    x_test = (x_test / 255.0).astype(np.float32)[..., np.newaxis]
    return (x_train, y_train), (x_test, y_test)


def convert_to_float_tflite(model):
    """Converts Keras model to unquantized Float32 TFLite FlatBuffer."""
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    return converter.convert()


def quantize_to_int8(model, x_train):
    """Full post-training INT8 quantization using representative dataset generator."""
    def representative_dataset():
        for i in range(min(300, len(x_train))):
            yield [x_train[i:i+1].astype(np.float32)]

    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.representative_dataset = representative_dataset
    converter.target_spec.supported_ops = [
        tf.lite.OpsSet.TFLITE_BUILTINS_INT8,
        tf.lite.OpsSet.TFLITE_BUILTINS,
    ]
    converter.inference_input_type = tf.int8
    converter.inference_output_type = tf.int8
    return converter.convert()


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


def train_and_export_architecture(name, slug, build_fn, x_train, y_train, x_test, y_test, epochs=10, batch_size=64, lr=0.001):
    print("\n" + "=" * 75)
    print(f" Training Architecture: {name}")
    print("=" * 75)

    model = build_fn(input_shape=(28, 28, 1))
    model.summary()

    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=lr),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"]
    )

    t0 = time.time()
    history = model.fit(
        x_train, y_train,
        epochs=epochs,
        batch_size=batch_size,
        validation_split=0.1,
        verbose=1
    )
    train_duration = time.time() - t0

    # Float32 test evaluation
    test_loss, test_acc = model.evaluate(x_test, y_test, verbose=0)
    print(f"\nTest Results for {name}:")
    print(f"  - Test Accuracy: {test_acc * 100:.2f}%")
    print(f"  - Test Loss:     {test_loss:.4f}")
    print(f"  - Training Time: {train_duration:.1f}s")

    # 1. Export Main Float32 Model to models/<slug>
    float_dir = os.path.join("models", slug)
    tflite_float = convert_to_float_tflite(model)
    float_info = {
        "architecture": slug,
        "display_name": name,
        "quantized": False,
        "data_type": "float32",
        "parameters": model.count_params(),
        "input_shape": [28, 28, 1],
        "num_classes": 10,
        "hyperparameters": {
            "optimizer": "adam",
            "learning_rate": lr,
            "epochs": epochs,
            "batch_size": batch_size
        },
        "metrics": {
            "test_accuracy": round(test_acc * 100.0, 2),
            "test_loss": round(float(test_loss), 4),
            "training_time_sec": round(train_duration, 2)
        }
    }
    export_model_package(tflite_float, float_dir, slug, float_info)

    # 2. Export INT8 Quantized Model to models/<slug>_quantized
    quant_dir = os.path.join("models", f"{slug}_quantized")
    print(f"\nQuantizing {name} to full INT8...")
    tflite_quant = quantize_to_int8(model, x_train)
    quant_info = {
        "architecture": slug,
        "display_name": name,
        "quantized": True,
        "data_type": "int8",
        "parameters": model.count_params(),
        "input_shape": [28, 28, 1],
        "num_classes": 10,
        "hyperparameters": {
            "optimizer": "adam",
            "learning_rate": lr,
            "epochs": epochs,
            "batch_size": batch_size
        },
        "metrics": {
            "float_test_accuracy": round(test_acc * 100.0, 2),
            "test_loss": round(float(test_loss), 4),
            "training_time_sec": round(train_duration, 2)
        }
    }
    export_model_package(tflite_quant, quant_dir, f"{slug}_quantized", quant_info)

    return {
        "name": name,
        "parameters": model.count_params(),
        "test_acc": test_acc * 100.0,
        "float_size_kb": len(tflite_float) / 1024.0,
        "quant_size_kb": len(tflite_quant) / 1024.0,
        "float_dir": float_dir,
        "quant_dir": quant_dir
    }


def main():
    print("======================================================================")
    print("      ADDITIONAL ARCHITECTURES: MOBILENET & SQUEEZENET PIPELINE      ")
    print("======================================================================")

    # Load dataset
    print("\nLoading MNIST dataset...")
    (x_train, y_train), (x_test, y_test) = load_mnist_data()
    print(f"Loaded {len(x_train):,} training and {len(x_test):,} testing images.")

    architectures = [
        ("MobileNet-MCU", "mobilenet", build_mobilenet_model),
        ("SqueezeNet-MCU", "squeezenet", build_squeezenet_model)
    ]

    results = []
    for name, slug, build_fn in architectures:
        res = train_and_export_architecture(
            name=name,
            slug=slug,
            build_fn=build_fn,
            x_train=x_train,
            y_train=y_train,
            x_test=x_test,
            y_test=y_test,
            epochs=10,
            batch_size=64,
            lr=0.001
        )
        results.append(res)

    print("\n" + "=" * 80)
    print("                     TRAINING & EXPORT SUMMARY")
    print("=" * 80)
    print(f"{'Architecture':<18} | {'Params':<8} | {'Test Acc':<9} | {'Float Size':<11} | {'INT8 Size':<11}")
    print("-" * 80)
    for r in results:
        print(f"{r['name']:<18} | {r['parameters']:<8,d} | {r['test_acc']:.2f}%    | {r['float_size_kb']:<7.2f} KB | {r['quant_size_kb']:<7.2f} KB")
        print(f"  -> Float:     {r['float_dir']}")
        print(f"  -> Quantized: {r['quant_dir']}")
    print("=" * 80)
    print("\nAll models trained, tested, quantized, and exported successfully!")


if __name__ == "__main__":
    main()
