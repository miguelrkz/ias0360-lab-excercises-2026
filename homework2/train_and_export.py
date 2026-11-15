#!/usr/bin/env python3
"""
train_and_export.py - Train baseline MNIST classifier, export both the main float32
model and the INT8 quantized model to:
- models/baseline/
- models/baseline_quantized/
Generates model.tflite, mnist_model_data.h, mnist_model_data.cpp, and model_info.json for both.
"""

import os
import json
import time
import numpy as np
import tensorflow as tf

from model import build_baseline_model


def get_dataset():
    (x_train, y_train), (x_test, y_test) = tf.keras.datasets.mnist.load_data()
    x_train = (x_train / 255.0).astype(np.float32)
    x_test = (x_test / 255.0).astype(np.float32)
    return (x_train, y_train), (x_test, y_test)


def train_model(epochs=10, batch_size=64, learning_rate=0.001):
    (x_train, y_train), (x_test, y_test) = get_dataset()

    model = build_baseline_model(input_shape=(28, 28))
    optimizer = tf.keras.optimizers.Adam(learning_rate=learning_rate)
    model.compile(
        optimizer=optimizer,
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"]
    )

    print("\n==========================================")
    print("Training Baseline Architecture (Dense 80-60-10 ELU)")
    print(f"Epochs: {epochs}, Batch size: {batch_size}, LR: {learning_rate}")
    print("==========================================")
    model.summary()

    start_time = time.time()
    history = model.fit(
        x_train, y_train,
        epochs=epochs,
        batch_size=batch_size,
        validation_split=0.1,
        verbose=1
    )
    train_duration = time.time() - start_time

    test_loss, test_acc = model.evaluate(x_test, y_test, verbose=0)
    print(f"\nFloat32 Model Test Accuracy: {test_acc * 100:.2f}%, Test Loss: {test_loss:.4f}")
    print(f"Training Time: {train_duration:.2f}s")

    return model, (x_train, y_train), (x_test, y_test), test_acc, test_loss, train_duration


def convert_to_float_tflite(model):
    """Converts Keras model to unquantized Float32 TFLite FlatBuffer."""
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    return converter.convert()


def quantize_model(model, x_train):
    """Converts Keras model to full INT8 quantized TFLite FlatBuffer."""
    print("\nQuantizing model to full INT8 with representative dataset...")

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

    tflite_model = converter.convert()
    print(f"Quantization complete! Model size: {len(tflite_model):,} bytes ({len(tflite_model)/1024:.2f} KB)")
    return tflite_model


def evaluate_quantized_model(tflite_model, x_test, y_test, num_samples=1000):
    print(f"\nEvaluating quantized INT8 model on {num_samples} test samples...")
    interpreter = tf.lite.Interpreter(model_content=tflite_model)
    interpreter.allocate_tensors()

    input_details = interpreter.get_input_details()[0]
    output_details = interpreter.get_output_details()[0]
    input_scale, input_zero_point = input_details["quantization"]

    correct = 0
    total = min(num_samples, len(x_test))

    for i in range(total):
        img = x_test[i:i+1]
        quantized_input = np.round(img / input_scale + input_zero_point).astype(np.int8)

        interpreter.set_tensor(input_details["index"], quantized_input)
        interpreter.invoke()

        output_data = interpreter.get_tensor(output_details["index"])[0]
        predicted_class = np.argmax(output_data)

        if predicted_class == y_test[i]:
            correct += 1

    accuracy = correct / total
    print(f"Quantized INT8 Test Accuracy: {accuracy * 100:.2f}% ({correct}/{total})")
    return accuracy


def export_model_package(tflite_bytes, output_dir, model_name, info_dict):
    """Exports model.tflite, C++ source/header, and model_info.json."""
    os.makedirs(output_dir, exist_ok=True)
    header_path = os.path.join(output_dir, "mnist_model_data.h")
    source_path = os.path.join(output_dir, "mnist_model_data.cpp")
    tflite_path = os.path.join(output_dir, "model.tflite")
    json_path = os.path.join(output_dir, "model_info.json")

    # 1. Header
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

    # 2. Source C++ array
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

    # 3. FlatBuffer
    with open(tflite_path, "wb") as f:
        f.write(tflite_bytes)

    # 4. JSON Information
    info = dict(info_dict)
    info["model_name"] = model_name
    info["model_size_bytes"] = len(tflite_bytes)
    info["model_size_kb"] = round(len(tflite_bytes) / 1024.0, 2)
    info["exported_timestamp"] = time.strftime("%Y-%m-%d %H:%M:%S")

    with open(json_path, "w") as f:
        json.dump(info, f, indent=4)

    print(f"\nExported '{model_name}' to '{output_dir}':")
    print(f"  - Flatbuffer: {tflite_path} ({len(tflite_bytes):,} bytes, {len(tflite_bytes)/1024:.2f} KB)")
    print(f"  - C++ Header: {header_path}")
    print(f"  - C++ Source: {source_path}")
    print(f"  - Metadata:   {json_path}")


def main():
    epochs = 10
    batch_size = 64
    lr = 0.001

    model, (x_train, y_train), (x_test, y_test), float_acc, float_loss, train_dur = train_model(
        epochs=epochs,
        batch_size=batch_size,
        learning_rate=lr
    )

    # 1. Main Float32 Model Export
    tflite_float = convert_to_float_tflite(model)
    float_info = {
        "architecture": "baseline_elu",
        "description": "Lecture 08 slide 56: Flatten -> Dense(80, ELU) -> Dense(60, ELU) -> Dense(10, Softmax)",
        "quantized": False,
        "data_type": "float32",
        "parameters": model.count_params(),
        "input_shape": [28, 28],
        "num_classes": 10,
        "hyperparameters": {
            "optimizer": "adam",
            "learning_rate": lr,
            "epochs": epochs,
            "batch_size": batch_size
        },
        "metrics": {
            "test_accuracy": round(float_acc * 100.0, 2),
            "test_loss": round(float(float_loss), 4),
            "training_time_sec": round(train_dur, 2)
        }
    }
    export_model_package(tflite_float, os.path.join("models", "baseline"), "baseline", float_info)

    # 2. INT8 Quantized Model Export
    tflite_quant = quantize_model(model, x_train)
    quant_acc = evaluate_quantized_model(tflite_quant, x_test, y_test)
    quant_info = {
        "architecture": "baseline_elu",
        "description": "Lecture 08 slide 56: Flatten -> Dense(80, ELU) -> Dense(60, ELU) -> Dense(10, Softmax)",
        "quantized": True,
        "data_type": "int8",
        "parameters": model.count_params(),
        "input_shape": [28, 28],
        "num_classes": 10,
        "hyperparameters": {
            "optimizer": "adam",
            "learning_rate": lr,
            "epochs": epochs,
            "batch_size": batch_size
        },
        "metrics": {
            "float_test_accuracy": round(float_acc * 100.0, 2),
            "quantized_test_accuracy": round(quant_acc * 100.0, 2),
            "training_time_sec": round(train_dur, 2)
        }
    }
    export_model_package(tflite_quant, os.path.join("models", "baseline_quantized"), "baseline_quantized", quant_info)

    print("\n" + "=" * 60)
    print("Baseline & Baseline Quantized Models Exported Successfully!")
    print("=" * 60)


if __name__ == "__main__":
    main()
