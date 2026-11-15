"""
Model architectures for MNIST digit recognition (Homework 2).

Provides:
- build_baseline_model(): Architecture from lecture 08 slide 56 (Dense 80-60-10 with ELU).
- build_mobilenet_model(): MobileNet-inspired Depthwise Separable CNN (~3.8k params, extreme efficiency).
- build_squeezenet_model(): SqueezeNet-inspired Fire module CNN (~6.2k params, high parameter efficiency).
"""

import tensorflow as tf


def build_baseline_model(input_shape=(28, 28), num_classes=10):
    """
    Lecture 08 slide 56 architecture:
    Flatten -> Dense(80, ELU) -> Dense(60, ELU) -> Dense(10, Softmax)
    Total parameters: 68,270
    """
    model = tf.keras.models.Sequential([
        tf.keras.layers.Flatten(input_shape=input_shape, name="flatten"),
        tf.keras.layers.Dense(80, activation="elu", name="dense_80"),
        tf.keras.layers.Dense(60, activation="elu", name="dense_60"),
        tf.keras.layers.Dense(num_classes, activation="softmax", name="output_dense")
    ], name="mnist_baseline_elu")
    return model


def build_mobilenet_model(input_shape=(28, 28, 1), num_classes=10):
    """
    Step 6 Architecture 2: MobileNet-inspired Depthwise Separable CNN for MCU.
    Decomposes standard 2D convolutions into:
    1) Depthwise Conv (spatial filtering per channel)
    2) Pointwise 1x1 Conv (linear combination of channels)
    """
    inputs = tf.keras.layers.Input(shape=input_shape, name="input")

    # Initial standard convolution
    x = tf.keras.layers.Conv2D(12, kernel_size=3, strides=1, padding="same", activation="relu", name="conv_init")(inputs)

    # Depthwise Separable Block 1
    x = tf.keras.layers.DepthwiseConv2D(kernel_size=3, padding="same", activation="relu", name="dw_conv1")(x)
    x = tf.keras.layers.Conv2D(24, kernel_size=1, padding="same", activation="relu", name="pw_conv1")(x)
    x = tf.keras.layers.MaxPooling2D(pool_size=2, name="pool1")(x)

    # Depthwise Separable Block 2
    x = tf.keras.layers.DepthwiseConv2D(kernel_size=3, padding="same", activation="relu", name="dw_conv2")(x)
    x = tf.keras.layers.Conv2D(32, kernel_size=1, padding="same", activation="relu", name="pw_conv2")(x)
    x = tf.keras.layers.MaxPooling2D(pool_size=2, name="pool2")(x)

    # Global Average Pooling eliminates large dense parameter matrix
    x = tf.keras.layers.GlobalAveragePooling2D(name="gap")(x)
    outputs = tf.keras.layers.Dense(num_classes, activation="softmax", name="output_dense")(x)

    model = tf.keras.models.Model(inputs=inputs, outputs=outputs, name="mnist_mobilenet_mcu")
    return model


def build_squeezenet_model(input_shape=(28, 28, 1), num_classes=10):
    """
    Step 6 Architecture 3: SqueezeNet-inspired Fire Module CNN for MCU.
    Uses 'Fire Modules' consisting of:
    - Squeeze layer: 1x1 convolutions to compress feature channels
    - Expand layer: mix of 1x1 and 3x3 convolutions to extract multi-scale features
    """
    def fire_module(x, squeeze=8, expand=12, name="fire"):
        s = tf.keras.layers.Conv2D(squeeze, kernel_size=1, padding="same", activation="relu", name=f"{name}_squeeze")(s if False else x)
        e1 = tf.keras.layers.Conv2D(expand, kernel_size=1, padding="same", activation="relu", name=f"{name}_e1x1")(s)
        e3 = tf.keras.layers.Conv2D(expand, kernel_size=3, padding="same", activation="relu", name=f"{name}_e3x3")(s)
        return tf.keras.layers.Concatenate(axis=-1, name=f"{name}_concat")([e1, e3])

    inputs = tf.keras.layers.Input(shape=input_shape, name="input")

    # Initial stride-2 conv
    x = tf.keras.layers.Conv2D(16, kernel_size=3, strides=2, padding="same", activation="relu", name="conv1")(inputs)

    # Fire Module 1: squeeze to 8, expand to 12+12 = 24
    x = fire_module(x, squeeze=8, expand=12, name="fire1")
    x = tf.keras.layers.MaxPooling2D(pool_size=2, name="pool1")(x)

    # Fire Module 2: squeeze to 12, expand to 16+16 = 32
    x = fire_module(x, squeeze=12, expand=16, name="fire2")

    # Final 1x1 conv to num_classes
    x = tf.keras.layers.Conv2D(num_classes, kernel_size=1, padding="same", activation="relu", name="conv_final")(x)
    x = tf.keras.layers.GlobalAveragePooling2D(name="gap")(x)
    outputs = tf.keras.layers.Softmax(name="output_softmax")(x)

    model = tf.keras.models.Model(inputs=inputs, outputs=outputs, name="mnist_squeezenet_mcu")
    return model


if __name__ == "__main__":
    print("================ Model Summaries ================")
    for builder in [build_baseline_model, build_mobilenet_model, build_squeezenet_model]:
        m = builder()
        print(f"\nModel: {m.name} | Parameters: {m.count_params():,}")
        m.summary()
