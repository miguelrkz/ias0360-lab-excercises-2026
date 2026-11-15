#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "pico/stdlib.h"
#include "hardware/sync.h"
#include "pico/multicore.h"
#include "hardware/watchdog.h"

#include "ff.h"
#include "sd_card.h"
#include "f_util.h"
#include "hw_config.h"
#include "LCD_Driver.h"
#include "LCD_Touch.h"
#include "LCD_GUI.h"
#include "DEV_Config.h"

#include "model.h"
#include "model_settings.h"

#define PATH_MAX_LEN 256

// ML Model
static Model ml_model;

// FatFs globals (must live as long as mount)
static FATFS fs;
static sd_card_t *g_sd = NULL;
static const char *g_drive = NULL;

static void join_path(char *out, size_t out_sz, const char *drive, const char *rel) {
    if (rel && rel[0] == '/') rel++;
    if (drive && drive[strlen(drive) - 1] == '/')
        snprintf(out, out_sz, "%s%s", drive, rel ? rel : "");
    else
        snprintf(out, out_sz, "%s/%s", drive, rel ? rel : "");
}

static bool sd_init_and_mount(void) {
    if (!sd_init_driver()) {
        printf("sd_init_driver() failed\n");
        return false;
    }

    g_sd = sd_get_by_num(0);
    if (!g_sd) {
        printf("No SD config found (sd_get_by_num(0) == NULL)\n");
        return false;
    }

    g_drive = sd_get_drive_prefix(g_sd);
    if (!g_drive) {
        printf("sd_get_drive_prefix() returned NULL\n");
        return false;
    }

    FRESULT fr = f_mount(&fs, g_drive, 1);
    printf("f_mount -> %s (%d)\n", FRESULT_str(fr), fr);

    if (fr == FR_NO_FILESYSTEM) {
        static BYTE work[4096];
        MKFS_PARM opt = { FM_FAT | FM_SFD, 0, 0, 0, 0 };
        fr = f_mkfs(g_drive, &opt, work, sizeof work);
        printf("f_mkfs -> %s (%d)\n", FRESULT_str(fr), fr);
        if (fr == FR_OK) {
            fr = f_mount(&fs, g_drive, 1);
            printf("f_mount(after mkfs) -> %s (%d)\n", FRESULT_str(fr), fr);
        }
    }

    if (fr != FR_OK) {
        printf("Mount failed: %s (%d)\n", FRESULT_str(fr), fr);
        return false;
    }

    return true;
}

static bool save_digit_csv(const char *path, const uint8_t image[MNIST_PIXELS]) {
    FIL f;
    FRESULT fr = f_open(&f, path, FA_WRITE | FA_CREATE_ALWAYS);
    if (fr != FR_OK) {
        printf("save_digit_csv: f_open('%s') failed: %d\n", path, fr);
        return false;
    }

    char line_buf[160];
    UINT bw = 0;

    for (int r = 0; r < MNIST_SIZE; r++) {
        int pos = 0;
        for (int c = 0; c < MNIST_SIZE; c++) {
            pos += snprintf(line_buf + pos, sizeof(line_buf) - pos,
                            (c == MNIST_SIZE - 1) ? "%u\n" : "%u,",
                            (unsigned int)image[r * MNIST_SIZE + c]);
        }
        f_write(&f, line_buf, pos, &bw);
    }

    f_sync(&f);
    f_close(&f);
    return true;
}

static bool save_digit_pgm(const char *path, const uint8_t image[MNIST_PIXELS]) {
    FIL f;
    FRESULT fr = f_open(&f, path, FA_WRITE | FA_CREATE_ALWAYS);
    if (fr != FR_OK) {
        printf("save_digit_pgm: f_open('%s') failed: %d\n", path, fr);
        return false;
    }

    char header[32];
    int hlen = snprintf(header, sizeof(header), "P5\n%d %d\n255\n", MNIST_SIZE, MNIST_SIZE);
    UINT bw = 0;
    f_write(&f, header, hlen, &bw);
    f_write(&f, image, MNIST_PIXELS, &bw);
    f_sync(&f);
    f_close(&f);
    return true;
}

static bool append_log_csv(const char *path, uint32_t sample, int digit, float conf, uint32_t lat, const char *fname) {
    FIL f;
    FRESULT fr = f_open(&f, path, FA_WRITE | FA_OPEN_APPEND);
    if (fr != FR_OK) {
        fr = f_open(&f, path, FA_WRITE | FA_CREATE_ALWAYS);
    }
    if (fr != FR_OK) {
        printf("append_log_csv: f_open('%s') failed: %d\n", path, fr);
        return false;
    }

    if (f_tell(&f) == 0) {
        const char *hdr = "sample_id,predicted_digit,confidence,latency_us,filename\n";
        UINT bw = 0;
        f_write(&f, hdr, strlen(hdr), &bw);
    }

    char row[128];
    int len = snprintf(row, sizeof(row), "%lu,%d,%.4f,%lu,%s\n",
                       sample, digit, conf, lat, fname);
    UINT bw = 0;
    f_write(&f, row, len, &bw);
    f_sync(&f);
    f_close(&f);
    return true;
}

// ------------------------- Core 0 (Main Loop & UI) -------------------------
int main(void) {
    System_Init();
    sleep_ms(1000);

    LCD_SCAN_DIR lcd_scan_dir = SCAN_DIR_DFT;
    LCD_Init(lcd_scan_dir, 1000);
    TP_Init(lcd_scan_dir, NULL);
    TP_GetAdFac();
    TP_Dialog();

    printf("Main: Setting up TFLite Micro model...\n");
    if (!ml_model.setup()) {
        printf("Main: Model setup failed!\n");
        TP_DisplayPrediction(-1, 0, 0);
        while (1) tight_loop_contents();
    }
    printf("Main: Model setup successful!\n");

    // Initialize SD card once on boot
    printf("Main: Initializing SD card...\n");
    bool sd_ok = sd_init_and_mount();
    if (!sd_ok) {
        printf("Main: SD card not detected or mount failed. Continuing without SD logging.\n");
    } else {
        char dir_path[PATH_MAX_LEN];
        join_path(dir_path, sizeof(dir_path), g_drive, "digits");
        FRESULT fr = f_mkdir(dir_path);
        if (fr == FR_OK || fr == FR_EXIST) {
            printf("Main: Directory '%s' ready\n", dir_path);
        } else {
            printf("Main: f_mkdir('%s') -> %d\n", dir_path, fr);
        }
        printf("Main: SD card mounted and ready.\n");
    }

    // Ensure all SPI CS lines are deasserted (idle high) and SD card releases MISO
    DEV_Digital_Write(TP_CS_PIN, 1);
    DEV_Digital_Write(LCD_CS_PIN, 1);
    DEV_Digital_Write(SD_CS_PIN, 1);
    uint8_t dummy_release = 0xFF;
    for (int i = 0; i < 8; i++) {
        spi_write_blocking(SPI_PORT, &dummy_release, 1);
    }
    spi_set_baudrate(SPI_PORT, 10000000);

    uint32_t sample_count = 0;

    while (1) {
        int action = TP_DrawBoard();

        if (action == 1) { // PREDICT button tapped
            sample_count++;

            // 1. Downsample drawn area to 28x28 grayscale
            uint8_t image[MNIST_PIXELS];
            TP_Downsample28x28(image);

            // 2. Set input and run inference
            ml_model.set_input_image(image);
            float confidence = 0.0f;
            uint32_t latency = 0;
            int digit = ml_model.predict(&confidence, &latency);

            printf("\n=========================================\n");
            printf("Sample: %lu\n", sample_count);
            printf("Predicted digit: %d\n", digit);
            printf("Confidence: %.2f%%\n", confidence * 100.0f);
            printf("Inference Latency: %.2f ms (%lu us)\n", (float)latency / 1000.0f, latency);
            printf("=========================================\n");

            // 3. Update LCD prediction display on right side
            TP_DisplayPrediction(digit, confidence, latency);

            // 4. Save to SD card sequentially if available (~15ms)
            if (sd_ok) {
                char csv_name[64];
                char pgm_name[64];
                char csv_path[PATH_MAX_LEN];
                char pgm_path[PATH_MAX_LEN];
                char log_path[PATH_MAX_LEN];

                snprintf(csv_name, sizeof(csv_name), "digits/digit_%04lu_pred_%d.csv",
                         sample_count, digit);
                snprintf(pgm_name, sizeof(pgm_name), "digits/digit_%04lu_pred_%d.pgm",
                         sample_count, digit);

                join_path(csv_path, sizeof(csv_path), g_drive, csv_name);
                join_path(pgm_path, sizeof(pgm_path), g_drive, pgm_name);
                join_path(log_path, sizeof(log_path), g_drive, "digits/log.csv");

                save_digit_csv(csv_path, image);
                save_digit_pgm(pgm_path, image);
                append_log_csv(log_path, sample_count, digit, confidence, latency, csv_name);
                printf("Saved sample #%lu to SD card successfully.\n", sample_count);

                // Restore SPI bus state for LCD and Touch: deassert SD CS, clock dummy bytes to release MISO
                DEV_Digital_Write(SD_CS_PIN, 1);
                for (int i = 0; i < 8; i++) {
                    spi_write_blocking(SPI_PORT, &dummy_release, 1);
                }
                spi_set_baudrate(SPI_PORT, 10000000);
            }
        }
    }
        return 0;
}
