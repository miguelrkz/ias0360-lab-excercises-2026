#ifndef MODEL_SETTINGS_H_
#define MODEL_SETTINGS_H_

constexpr int kImageRows = 28;
constexpr int kImageCols = 28;
constexpr int kNumInputs = kImageRows * kImageCols; // 784
constexpr int kCategoryCount = 10;
constexpr int kTensorArenaSize = 32 * 1024; // 32 KB

#endif // MODEL_SETTINGS_H_
