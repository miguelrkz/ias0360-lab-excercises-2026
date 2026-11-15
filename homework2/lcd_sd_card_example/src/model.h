#ifndef MODEL_H_
#define MODEL_H_

#include <cstdint>
#include <cmath>
#include "pico/stdlib.h"
#include "tensorflow/lite/micro/tflite_bridge/micro_error_reporter.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/schema/schema_generated.h"
#include "model_settings.h"

class Model {
public:
    Model();
    virtual ~Model();

    bool setup();

    // Normalizes raw 0..255 pixel values and quantizes them into the model's int8 input tensor
    bool set_input_image(const uint8_t* pixels);

    // Runs inference, returning winning digit (0..9) or -1 on error.
    // Optionally outputs winning confidence [0..1] and execution latency in microseconds.
    int predict(float* confidence_out = nullptr, uint32_t* latency_us_out = nullptr);

    // Dequantizes the output scores into an array of floats
    bool get_output_scores(float* out_scores, int count);

private:
    const tflite::Model* model_ = nullptr;
    TfLiteTensor* input_ = nullptr;
    tflite::MicroInterpreter* interpreter_ = nullptr;
    tflite::ErrorReporter* error_reporter_ = nullptr;

    float input_scale_ = 1.0f;
    int input_zero_point_ = 0;
};

#endif // MODEL_H_
