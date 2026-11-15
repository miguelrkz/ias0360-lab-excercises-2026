/* hw_config.c
   Hardware configuration for Raspberry Pi Pico with Waveshare 3.5" / 2.8" LCD & SD Card
*/

#include <assert.h>
#include "hw_config.h"

// Using SPI1 to avoid conflicts with CYW43439 WiFi chip (which uses SPI0 internally on Pico W)
static spi_t spis[] = {
    {   // SPI1 for SD card (avoiding CYW43439 conflict)
        .hw_inst = spi1,            // Use SPI1 instead of SPI0
        .sck_gpio = 10,             // SPI1 SCK  (GP10)
        .mosi_gpio = 11,            // SPI1 MOSI (GP11) - TX
        .miso_gpio = 12,            // SPI1 MISO (GP12) - RX
        .set_drive_strength = true,
        .mosi_gpio_drive_strength = GPIO_DRIVE_STRENGTH_4MA,
        .sck_gpio_drive_strength  = GPIO_DRIVE_STRENGTH_12MA,
        .no_miso_gpio_pull_up = true,
        .baud_rate = 125 * 1000 * 1000 / 64  // ~2 MHz startup
    }
};

/* SPI Interfaces */
static sd_spi_if_t spi_ifs[] = {
    {
        .spi = &spis[0],
        .ss_gpio = 22           // CS (Chip Select) pin for SD card on Waveshare board (GP22)
    }
};

/* SDIO Interfaces */
static sd_sdio_if_t sdio_ifs[] = {
    {
        .CMD_gpio = 18,
        .D0_gpio = 19,
        .CLK_gpio_drive_strength = GPIO_DRIVE_STRENGTH_12MA,
        .CMD_gpio_drive_strength = GPIO_DRIVE_STRENGTH_4MA,
        .D0_gpio_drive_strength = GPIO_DRIVE_STRENGTH_4MA,
        .D1_gpio_drive_strength = GPIO_DRIVE_STRENGTH_4MA,
        .D2_gpio_drive_strength = GPIO_DRIVE_STRENGTH_4MA,
        .D3_gpio_drive_strength = GPIO_DRIVE_STRENGTH_4MA,
        .SDIO_PIO = pio0,
        .DMA_IRQ_num = DMA_IRQ_1,
        .baud_rate = 125 * 1000 * 1000 / 7
    }
};

/* Hardware Configuration of the SD Card "objects"
    These correspond to SD card sockets
*/
static sd_card_t sd_cards[] = {
    {   // sd_cards[0]: Socket sd0 using SPI interface on Waveshare board
        .type = SD_IF_SPI,
        .spi_if_p = &spi_ifs[0],
        .use_card_detect = false,
        .card_detect_gpio = 23,  
        .card_detected_true = 0,
        .card_detect_use_pull = true,
        .card_detect_pull_hi = true          
    }
};

size_t sd_get_num() { return count_of(sd_cards); }

sd_card_t *sd_get_by_num(size_t num) {
    assert(num < sd_get_num());
    if (num < sd_get_num()) {
        return &sd_cards[num];
    } else {
        return NULL;
    }
}
