#include <algorithm>
#include <cmath>
#include <stdio.h>

#include "model.h"
#include "model_settings.h"
#include "mnist_model_data.h"

Model::Model() :
    model_(nullptr),
    input_(nullptr),
    interpreter_(nullptr),
    error_reporter_(nullptr)
{
}

Model::~Model()
{
}

bool Model::setup()
{
    static tflite::MicroErrorReporter micro_error_reporter;
    error_reporter_ = &micro_error_reporter;

    model_ = tflite::GetModel(mnist_model_data);
    if (model_->version() != TFLITE_SCHEMA_VERSION) {
        TF_LITE_REPORT_ERROR(error_reporter_,
                             "Model schema version %d not equal to supported %d.",
                             model_->version(), TFLITE_SCHEMA_VERSION);
        return false;
    }

    // Register operations used by the quantized MLP (and CNN if needed)
    static tflite::MicroMutableOpResolver<10> micro_op_resolver;
    micro_op_resolver.AddFullyConnected();
    micro_op_resolver.AddReshape();
    micro_op_resolver.AddSoftmax();
    micro_op_resolver.AddElu();
    micro_op_resolver.AddRelu();
    micro_op_resolver.AddDequantize();
    micro_op_resolver.AddQuantize();
    micro_op_resolver.AddConv2D();
    micro_op_resolver.AddMaxPool2D();

    static uint8_t tensor_arena[kTensorArenaSize];
    static tflite::MicroInterpreter static_interpreter(
        model_, micro_op_resolver, tensor_arena, kTensorArenaSize);
    interpreter_ = &static_interpreter;

    if (interpreter_->AllocateTensors() != kTfLiteOk) {
        TF_LITE_REPORT_ERROR(error_reporter_, "AllocateTensors() failed!");
        return false;
    }

    input_ = interpreter_->input(0);
    if (input_->type == kTfLiteInt8) {
        input_scale_ = input_->params.scale;
        input_zero_point_ = input_->params.zero_point;
        printf("TFLite Model setup OK (INT8): input bytes=%d, scale=%f, zero_point=%d\n",
               input_->bytes, input_scale_, input_zero_point_);
    } else {
        input_scale_ = 1.0f;
        input_zero_point_ = 0;
        printf("TFLite Model setup OK (Float32): input bytes=%d\n", input_->bytes);
    }
    return true;
}

bool Model::set_input_image(const uint8_t* pixels)
{
    if (input_ == nullptr) {
        return false;
    }

    if (input_->type == kTfLiteFloat32) {
        // Direct normalized float32 [0.0, 1.0]
        for (int i = 0; i < kNumInputs; i++) {
            input_->data.f[i] = (float)pixels[i] / 255.0f;
        }
    } else {
        // Convert raw 0..255 pixel intensity to [0, 1] then quantize to int8
        for (int i = 0; i < kNumInputs; i++) {
            float normalized = (float)pixels[i] / 255.0f;
            int32_t quantized = (int32_t)std::round(normalized / input_scale_) + input_zero_point_;
            if (quantized < -128) quantized = -128;
            if (quantized > 127) quantized = 127;
            input_->data.int8[i] = static_cast<int8_t>(quantized);
        }
    }
    return true;
}

int Model::predict(float* confidence_out, uint32_t* latency_us_out)
{
    if (interpreter_ == nullptr) {
        return -1;
    }

    uint32_t t_start = time_us_32();
    TfLiteStatus invoke_status = interpreter_->Invoke();
    uint32_t t_end = time_us_32();

    if (latency_us_out) {
        *latency_us_out = (t_end - t_start);
    }

    if (invoke_status != kTfLiteOk) {
        TF_LITE_REPORT_ERROR(error_reporter_, "Invoke() failed");
        return -1;
    }

    TfLiteTensor* output = interpreter_->output(0);
    int best_digit = 0;
    float best_confidence = 0.0f;

    if (output->type == kTfLiteFloat32) {
        float max_score = output->data.f[0];
        best_digit = 0;
        for (int i = 1; i < kCategoryCount; i++) {
            if (output->data.f[i] > max_score) {
                max_score = output->data.f[i];
                best_digit = i;
            }
        }
        best_confidence = max_score;
    } else {
        int8_t best_score = output->data.int8[0];
        best_digit = 0;
        for (int i = 1; i < kCategoryCount; i++) {
            if (output->data.int8[i] > best_score) {
                best_score = output->data.int8[i];
                best_digit = i;
            }
        }
        float scale = output->params.scale;
        int zero_point = output->params.zero_point;
        best_confidence = (static_cast<int>(best_score) - zero_point) * scale;
    }

    if (best_confidence < 0.0f) best_confidence = 0.0f;
    if (best_confidence > 1.0f) best_confidence = 1.0f;
    if (confidence_out) *confidence_out = best_confidence;

    return best_digit;
}

bool Model::get_output_scores(float* out_scores, int count)
{
    if (interpreter_ == nullptr || out_scores == nullptr) {
        return false;
    }
    TfLiteTensor* output = interpreter_->output(0);
    if (output->type == kTfLiteFloat32) {
        for (int i = 0; i < count && i < kCategoryCount; i++) {
            out_scores[i] = output->data.f[i];
        }
    } else {
        float scale = output->params.scale;
        int zero_point = output->params.zero_point;
        for (int i = 0; i < count && i < kCategoryCount; i++) {
            out_scores[i] = (static_cast<int>(output->data.int8[i]) - zero_point) * scale;
        }
    }
    return true;
}
