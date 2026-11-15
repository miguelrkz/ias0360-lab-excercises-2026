#ifndef __LCD_TOUCH_H_
#define __LCD_TOUCH_H_

#ifdef __cplusplus
extern "C" {
#endif

#include "DEV_Config.h"
#include "LCD_Driver.h"
#include "LCD_GUI.h"
#include <math.h>
#include <stdio.h>
#include <stdbool.h>
#include "pico/stdlib.h"
#include "pico/float.h"
#include "pico/multicore.h"
#include "pico/sync.h"

#define TP_PRESS_DOWN           0x80
#define TP_PRESSED              0x40

#define DATA_READY_FLAG         0xABCDEF01

// ---- Drawing Box: 280x280 centered square for exact 10x10 pooling to 28x28 ---
#define BOX_X0 100
#define BOX_Y0 20
#define BOX_X1 380   // width = 280
#define BOX_Y1 300   // height = 280

#define BOX_W (BOX_X1 - BOX_X0)   // 280
#define BOX_H (BOX_Y1 - BOX_Y0)   // 280

#define MNIST_SIZE 28
#define MNIST_PIXELS (MNIST_SIZE * MNIST_SIZE) // 784

// ---- Left Side Buttons (one below the other) ----
#define BTN_PREDICT_X0  10
#define BTN_PREDICT_X1  90
#define BTN_PREDICT_Y0  70
#define BTN_PREDICT_Y1  125

#define BTN_CLEAR_X0    10
#define BTN_CLEAR_X1    90
#define BTN_CLEAR_Y0    170
#define BTN_CLEAR_Y1    225

// Touch screen structure
typedef struct {
    POINT Xpoint0;
    POINT Ypoint0;
    POINT Xpoint;
    POINT Ypoint;
    uint8_t chStatus;
    uint8_t chType;
    int16_t iXoff;
    int16_t iYoff;
    float fXfac;
    float fYfac;
    LCD_SCAN_DIR TP_Scan_Dir;
} TP_DEV;

// Brush structure
typedef struct {
    POINT Xpoint;
    POINT Ypoint;
    COLOR Color;
    DOT_PIXEL DotPixel; 
} TP_DRAW;

// Data structure passed to SD card writer
typedef struct {
    uint8_t image_28x28[MNIST_PIXELS]; // 28x28 grayscale [0..255]
    int8_t predicted_digit;            // 0..9
    float confidence;                  // 0.0 .. 1.0
    uint32_t latency_us;               // inference latency in microseconds
    uint32_t sample_count;             // 1, 2, ...
    bool ready_for_sd;
} DIGIT_RECORD;

void TP_GetAdFac(void);
void TP_Adjust(void);
void TP_Dialog(void);
void TP_ClearCanvas(void);
int TP_DrawBoard(void);
void TP_Init(LCD_SCAN_DIR Lcd_ScanDir, mutex_t *mutex);

// Downsample 280x280 drawn box to 28x28 grayscale image
void TP_Downsample28x28(uint8_t out_image[MNIST_PIXELS]);

// Update on-screen prediction, confidence, and latency
void TP_DisplayPrediction(int digit, float confidence, uint32_t latency_us);

#ifdef __cplusplus
}
#endif

#endif // __LCD_TOUCH_H_
