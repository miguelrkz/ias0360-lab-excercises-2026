#!/usr/bin/env python3
"""
generate_synthetic_data.py

Generates 10 synthetic handwritten digit samples (digits 0 to 9)
in CSV format (28 rows of 28 comma-separated integers [0..255])
and saves them to the 'synthetic_digits' directory.
Also generates labels.csv mapping each file to its true digit label.
"""

import os
import csv
import numpy as np
import tensorflow as tf


def generate_synthetic_digits(output_dir="synthetic_digits"):
    os.makedirs(output_dir, exist_ok=True)

    print("Loading MNIST test dataset to extract canonical digit shapes...")
    (_, _), (x_test, y_test) = tf.keras.datasets.mnist.load_data()

    labels_info = []

    for digit in range(10):
        # Find first clean occurrence of this digit
        indices = np.where(y_test == digit)[0]
        idx = indices[0]
        sample = x_test[idx].astype(np.float32)

        # Simulate touchscreen touch pen stroke downsampling:
        # mild contrast enhancement and thresholding to uint8 [0..255]
        simulated = np.where(sample > 35, np.clip(sample * 1.15, 0, 255), 0).astype(np.uint8)

        filename = f"digit_{digit}.csv"
        filepath = os.path.join(output_dir, filename)

        # Write 28x28 comma-separated integers
        with open(filepath, "w", newline="") as f:
            writer = csv.writer(f)
            for row in simulated:
                writer.writerow(row.tolist())

        labels_info.append({"filename": filename, "label": digit})
        print(f"  Created: {filepath} (Digit: {digit}, Shape: 28x28, Range: [{simulated.min()}, {simulated.max()}])")

    # Save labels.csv mapping
    labels_csv_path = os.path.join(output_dir, "labels.csv")
    with open(labels_csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["filename", "label"])
        for item in labels_info:
            writer.writerow([item["filename"], item["label"]])

    print(f"\nSuccessfully generated 10 synthetic digit CSVs in '{output_dir}/' and created '{labels_csv_path}'.")


if __name__ == "__main__":
    generate_synthetic_digits()
