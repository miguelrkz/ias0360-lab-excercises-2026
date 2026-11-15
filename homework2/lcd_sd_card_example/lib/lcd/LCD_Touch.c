#include "LCD_Touch.h"
#include <stdlib.h>
#include <string.h>  
#include <stdio.h>

extern LCD_DIS sLCD_DIS;
extern uint8_t id;
static TP_DEV sTP_DEV;
static TP_DRAW sTP_Draw;

static mutex_t *p_mutex = NULL;

// Live shadow buffer for 280x280 drawn area (0 = background, 1 = stroke)
static uint8_t sDrawShadow[BOX_H][BOX_W];

// Capture pixel with 2x2 brush in shadow buffer
static inline void Capture_SetPixel(uint16_t x, uint16_t y)
{
    for (int dy = 0; dy < 2; dy++) {
        for (int dx = 0; dx < 2; dx++) {
            int py = (int)y + dy;
            int px = (int)x + dx;
            if (px >= BOX_X0 && px < BOX_X1 && py >= BOX_Y0 && py < BOX_Y1) {
                sDrawShadow[py - BOX_Y0][px - BOX_X0] = 1;
            }
        }
    }
}


static uint16_t TP_Read_ADC(uint8_t CMD)
{
    uint16_t Data = 0;

    DEV_Digital_Write(TP_CS_PIN, 0);

    SPI4W_Write_Byte(CMD);
    Driver_Delay_us(200);

    Data = SPI4W_Read_Byte(0X00);
    Data <<= 8;
    Data |= SPI4W_Read_Byte(0X00);
    Data >>= 3;
    DEV_Digital_Write(TP_CS_PIN, 1);
    return Data;
}

#define READ_TIMES 5 // Number of readings
#define LOST_NUM 1   // Discard min and max
static uint16_t TP_Read_ADC_Average(uint8_t Channel_Cmd)
{
    uint8_t i, j;
    uint16_t Read_Buff[READ_TIMES];
    uint16_t Read_Sum = 0, Read_Temp = 0;

    // Use 2 MHz for XPT2046 touch controller
    spi_set_baudrate(SPI_PORT, 2000000);

    // Discard first conversion after channel switch to allow sheet capacitance to settle
    TP_Read_ADC(Channel_Cmd);
    Driver_Delay_us(100);

    for (i = 0; i < READ_TIMES; i++)
    {
        Read_Buff[i] = TP_Read_ADC(Channel_Cmd);
        Driver_Delay_us(100);
    }
    // Restore SPI to 10 MHz safe speed for LCD
    spi_set_baudrate(SPI_PORT, 10000000);

    // Sort to obtain median
    for (i = 0; i < READ_TIMES - 1; i++)
    {
        for (j = i + 1; j < READ_TIMES; j++)
        {
            if (Read_Buff[i] > Read_Buff[j])
            {
                Read_Temp = Read_Buff[i];
                Read_Buff[i] = Read_Buff[j];
                Read_Buff[j] = Read_Temp;
            }
        }
    }

    for (i = LOST_NUM; i < READ_TIMES - LOST_NUM; i++)
        Read_Sum += Read_Buff[i];

    Read_Temp = Read_Sum / (READ_TIMES - 2 * LOST_NUM);

    return Read_Temp;
}

static void TP_Read_ADC_XY(uint16_t *pXCh_Adc, uint16_t *pYCh_Adc)
{
    *pXCh_Adc = TP_Read_ADC_Average(0xD0);
    *pYCh_Adc = TP_Read_ADC_Average(0x90);
}

#define ERR_RANGE 60 // 60 ADC counts is ~5 screen pixels: strictly rejects contact bounce and noise spikes
static bool TP_Read_TwiceADC(uint16_t *pXCh_Adc, uint16_t *pYCh_Adc)
{
    uint16_t XCh_Adc1, YCh_Adc1, XCh_Adc2, YCh_Adc2;

    TP_Read_ADC_XY(&XCh_Adc1, &YCh_Adc1);
    Driver_Delay_us(50);
    TP_Read_ADC_XY(&XCh_Adc2, &YCh_Adc2);

    // Check touch interrupt was held continuously throughout
    if (DEV_Digital_Read(TP_IRQ_PIN) != 0) {
        return false;
    }

    // Physical bounds check (ADC range is 0..4095; active touch area is ~150..3950)
    if (XCh_Adc1 < 150 || XCh_Adc1 > 3950 || YCh_Adc1 < 150 || YCh_Adc1 > 3950 ||
        XCh_Adc2 < 150 || XCh_Adc2 > 3950 || YCh_Adc2 < 150 || YCh_Adc2 > 3950) {
        return false;
    }

    int diff_x = abs((int)XCh_Adc1 - (int)XCh_Adc2);
    int diff_y = abs((int)YCh_Adc1 - (int)YCh_Adc2);

    if (diff_x < ERR_RANGE && diff_y < ERR_RANGE)
    {
        *pXCh_Adc = (XCh_Adc1 + XCh_Adc2) / 2;
        *pYCh_Adc = (YCh_Adc1 + YCh_Adc2) / 2;
        return true;
    }

    return false;
}

static uint8_t TP_Scan(uint8_t chCoordType)
{
    // 1. Initial touch check: Is the screen touched?
    if (DEV_Digital_Read(TP_IRQ_PIN) != 0)
    {
        sTP_DEV.chStatus &= ~(1 << 7);
        sTP_DEV.Xpoint0 = 0;
        sTP_DEV.Ypoint0 = 0;
        sTP_DEV.Xpoint = 0xffff;
        sTP_DEV.Ypoint = 0xffff;
        return 0;
    }

    // 2. Read ADC values twice and compare to filter contact bounce
    uint16_t x_raw, y_raw;
    if (!TP_Read_TwiceADC(&x_raw, &y_raw))
    {
        // Contact was bouncing or unstable -> clear PRESS_DOWN and drop
        sTP_DEV.chStatus &= ~(1 << 7);
        return 0;
    }

    // 3. Post-conversion check: verify user didn't lift the stylus during read
    if (DEV_Digital_Read(TP_IRQ_PIN) != 0)
    {
        sTP_DEV.chStatus &= ~(1 << 7);
        sTP_DEV.Xpoint = 0xffff;
        sTP_DEV.Ypoint = 0xffff;
        return 0;
    }

    sTP_DEV.Xpoint = x_raw;
    sTP_DEV.Ypoint = y_raw;

    if (chCoordType)
    {
        // Raw physical coordinates requested
    }
    else
    {
        int32_t calc_x = 0;
        int32_t calc_y = 0;

        if (LCD_2_8 == id)
        {
            calc_x = (int32_t)sLCD_DIS.LCD_Dis_Column -
                     (int32_t)(sTP_DEV.fXfac * sTP_DEV.Xpoint) -
                     sTP_DEV.iXoff;
            calc_y = (int32_t)sLCD_DIS.LCD_Dis_Page -
                     (int32_t)(sTP_DEV.fYfac * sTP_DEV.Ypoint) -
                     sTP_DEV.iYoff;
        }
        else
        {
            if (sTP_DEV.TP_Scan_Dir == R2L_D2U)
            {
                calc_x = (int32_t)(sTP_DEV.fXfac * sTP_DEV.Xpoint) + sTP_DEV.iXoff;
                calc_y = (int32_t)(sTP_DEV.fYfac * sTP_DEV.Ypoint) + sTP_DEV.iYoff;
            }
            else if (sTP_DEV.TP_Scan_Dir == L2R_U2D)
            {
                calc_x = (int32_t)sLCD_DIS.LCD_Dis_Column -
                         (int32_t)(sTP_DEV.fXfac * sTP_DEV.Xpoint) -
                         sTP_DEV.iXoff;
                calc_y = (int32_t)sLCD_DIS.LCD_Dis_Page -
                         (int32_t)(sTP_DEV.fYfac * sTP_DEV.Ypoint) -
                         sTP_DEV.iYoff;
            }
            else if (sTP_DEV.TP_Scan_Dir == U2D_R2L)
            {
                calc_x = (int32_t)(sTP_DEV.fXfac * sTP_DEV.Ypoint) + sTP_DEV.iXoff;
                calc_y = (int32_t)(sTP_DEV.fYfac * sTP_DEV.Xpoint) + sTP_DEV.iYoff;
            }
            else
            { // D2U_L2R (default for 3.5" Waveshare)
                calc_x = (int32_t)sLCD_DIS.LCD_Dis_Column -
                         (int32_t)(sTP_DEV.fXfac * sTP_DEV.Ypoint) -
                         sTP_DEV.iXoff;
                calc_y = (int32_t)sLCD_DIS.LCD_Dis_Page -
                         (int32_t)(sTP_DEV.fYfac * sTP_DEV.Xpoint) -
                         sTP_DEV.iYoff;
            }
        }

        // Clamp to screen bounds to prevent uint16 underflow/overflow
        if (calc_x < 0) calc_x = 0;
        if (calc_x >= sLCD_DIS.LCD_Dis_Column) calc_x = sLCD_DIS.LCD_Dis_Column - 1;
        if (calc_y < 0) calc_y = 0;
        if (calc_y >= sLCD_DIS.LCD_Dis_Page) calc_y = sLCD_DIS.LCD_Dis_Page - 1;

        sTP_Draw.Xpoint = (uint16_t)calc_x;
        sTP_Draw.Ypoint = (uint16_t)calc_y;

        if (0 == (sTP_DEV.chStatus & TP_PRESS_DOWN))
        {
            sTP_DEV.chStatus = TP_PRESS_DOWN | TP_PRESSED;
            sTP_DEV.Xpoint0 = sTP_DEV.Xpoint;
            sTP_DEV.Ypoint0 = sTP_DEV.Ypoint;
        }
    }

    return (sTP_DEV.chStatus & TP_PRESS_DOWN);
}

void TP_GetAdFac(void)
{
    if (LCD_2_8 == id)
    {
        sTP_DEV.fXfac = 0.066626;
        sTP_DEV.fYfac = 0.089779;
        sTP_DEV.iXoff = -20;
        sTP_DEV.iYoff = -34;
    }
    else
    {
        if (sTP_DEV.TP_Scan_Dir == D2U_L2R)
        { //SCAN_DIR_DFT = D2U_L2R
            sTP_DEV.fXfac = -0.132443;
            sTP_DEV.fYfac = 0.089997;
            sTP_DEV.iXoff = 516;
            sTP_DEV.iYoff = -22;
        }
        else if (sTP_DEV.TP_Scan_Dir == L2R_U2D)
        {
            sTP_DEV.fXfac = 0.089697;
            sTP_DEV.fYfac = 0.134792;
            sTP_DEV.iXoff = -21;
            sTP_DEV.iYoff = -39;
        }
        else if (sTP_DEV.TP_Scan_Dir == R2L_D2U)
        {
            sTP_DEV.fXfac = 0.089915;
            sTP_DEV.fYfac = 0.133178;
            sTP_DEV.iXoff = -22;
            sTP_DEV.iYoff = -38;
        }
        else if (sTP_DEV.TP_Scan_Dir == U2D_R2L)
        {
            sTP_DEV.fXfac = -0.132906;
            sTP_DEV.fYfac = 0.087964;
            sTP_DEV.iXoff = 517;
            sTP_DEV.iYoff = -20;
        }
        else
        {
            LCD_Clear(LCD_BACKGROUND);
            GUI_DisString_EN(0, 60, "Does not support touch-screen \
							calibration in this direction",
                             &Font16, FONT_BACKGROUND, RED);
        }
    }
}


void TP_ClearCanvas(void)
{
    // Clear only inside the central drawing box
    GUI_DrawRectangle(BOX_X0 + 2, BOX_Y0 + 2, BOX_X1 - 2, BOX_Y1 - 2, WHITE, DRAW_FULL, DOT_PIXEL_1X1);

    // Reset right side prediction displays
    GUI_DrawRectangle(395, 50, 460, 80, WHITE, DRAW_FULL, DOT_PIXEL_1X1);
    GUI_DisString_EN(420, 55, "-", &Font24, WHITE, BLACK);

    GUI_DrawRectangle(388, 128, 478, 148, WHITE, DRAW_FULL, DOT_PIXEL_1X1);
    GUI_DisString_EN(395, 130, "-", &Font16, WHITE, BLACK);

    GUI_DrawRectangle(388, 203, 478, 223, WHITE, DRAW_FULL, DOT_PIXEL_1X1);
    GUI_DisString_EN(395, 205, "-", &Font16, WHITE, BLACK);

    // Clear live shadow buffer
    memset(sDrawShadow, 0, sizeof(sDrawShadow));
}

void TP_Dialog(void)
{
    LCD_Clear(WHITE);

    // Central 280x280 Drawing Box (x: 100..380, y: 20..300)
    GUI_DrawRectangle(BOX_X0, BOX_Y0, BOX_X1, BOX_Y1, BLACK, DRAW_EMPTY, DOT_PIXEL_2X2);
    GUI_DrawRectangle(BOX_X0 + 1, BOX_Y0 + 1, BOX_X1 - 1, BOX_Y1 - 1, WHITE, DRAW_FULL, DOT_PIXEL_1X1);

    // Left Side: PREDICT button (x: 10..90, y: 70..125)
    GUI_DrawRectangle(BTN_PREDICT_X0, BTN_PREDICT_Y0, BTN_PREDICT_X1, BTN_PREDICT_Y1, BLUE, DRAW_FULL, DOT_PIXEL_1X1);
    GUI_DrawRectangle(BTN_PREDICT_X0, BTN_PREDICT_Y0, BTN_PREDICT_X1, BTN_PREDICT_Y1, BLACK, DRAW_EMPTY, DOT_PIXEL_2X2);
    GUI_DisString_EN(14, 90, "PREDICT", &Font16, BLUE, WHITE);

    // Left Side: CLEAR button (x: 10..90, y: 170..225)
    GUI_DrawRectangle(BTN_CLEAR_X0, BTN_CLEAR_Y0, BTN_CLEAR_X1, BTN_CLEAR_Y1, RED, DRAW_FULL, DOT_PIXEL_1X1);
    GUI_DrawRectangle(BTN_CLEAR_X0, BTN_CLEAR_Y0, BTN_CLEAR_X1, BTN_CLEAR_Y1, BLACK, DRAW_EMPTY, DOT_PIXEL_2X2);
    GUI_DisString_EN(22, 190, "CLEAR", &Font16, RED, WHITE);

    // Right Side: Prediction, Confidence, Latency
    GUI_DisString_EN(388, 35, "PREDICTION:", &Font12, WHITE, BLACK);
    GUI_DisString_EN(420, 55, "-", &Font24, WHITE, BLACK);

    GUI_DisString_EN(388, 110, "CONFIDENCE:", &Font12, WHITE, BLACK);
    GUI_DisString_EN(395, 130, "-", &Font16, WHITE, BLACK);

    GUI_DisString_EN(388, 185, "LATENCY:", &Font12, WHITE, BLACK);
    GUI_DisString_EN(395, 205, "-", &Font16, WHITE, BLACK);

    // Clear live shadow buffer
    memset(sDrawShadow, 0, sizeof(sDrawShadow));
}

void TP_Downsample28x28(uint8_t out_image[MNIST_PIXELS])
{
    for (int r = 0; r < MNIST_SIZE; r++) {
        for (int c = 0; c < MNIST_SIZE; c++) {
            int sum = 0;
            for (int dy = 0; dy < 10; dy++) {
                for (int dx = 0; dx < 10; dx++) {
                    sum += sDrawShadow[r * 10 + dy][c * 10 + dx];
                }
            }
            // 100 pixels in each 10x10 cell.
            // If >= 30 pixels filled, scale up to 255.
            int val = (sum * 255) / 30;
            if (val > 255) val = 255;
            out_image[r * MNIST_SIZE + c] = (uint8_t)val;
        }
    }
}

void TP_DisplayPrediction(int digit, float confidence, uint32_t latency_us)
{
    char buf[32];

    // Clear and update digit
    GUI_DrawRectangle(395, 50, 460, 80, WHITE, DRAW_FULL, DOT_PIXEL_1X1);
    if (digit >= 0 && digit <= 9) {
        snprintf(buf, sizeof(buf), "%d", digit);
        GUI_DisString_EN(420, 55, buf, &Font24, WHITE, BLUE);
    } else {
        GUI_DisString_EN(420, 55, "-", &Font24, WHITE, BLACK);
    }

    // Clear and update confidence
    GUI_DrawRectangle(388, 128, 478, 148, WHITE, DRAW_FULL, DOT_PIXEL_1X1);
    if (digit >= 0) {
        snprintf(buf, sizeof(buf), "%.1f%%", confidence * 100.0f);
        GUI_DisString_EN(395, 130, buf, &Font16, WHITE, BLACK);
    } else {
        GUI_DisString_EN(395, 130, "-", &Font16, WHITE, BLACK);
    }

    // Clear and update latency
    GUI_DrawRectangle(388, 203, 478, 223, WHITE, DRAW_FULL, DOT_PIXEL_1X1);
    if (latency_us > 0) {
        snprintf(buf, sizeof(buf), "%.2f ms", (float)latency_us / 1000.0f);
        GUI_DisString_EN(395, 205, buf, &Font16, WHITE, BLACK);
    } else {
        GUI_DisString_EN(395, 205, "-", &Font16, WHITE, BLACK);
    }
}

int TP_DrawBoard(void)
{
    int action = 0; // 0 = idle, 1 = predict, 2 = clear
    TP_Scan(0);

    if (sTP_DEV.chStatus & TP_PRESS_DOWN)
    {
        // PREDICT Button (x: 10..90, y: 70..125)
        if (sTP_Draw.Xpoint >= BTN_PREDICT_X0 && sTP_Draw.Xpoint <= BTN_PREDICT_X1 &&
            sTP_Draw.Ypoint >= BTN_PREDICT_Y0 && sTP_Draw.Ypoint <= BTN_PREDICT_Y1)
        {
            action = 1;
            sleep_ms(250);
        }
        // CLEAR Button (x: 10..90, y: 170..225)
        else if (sTP_Draw.Xpoint >= BTN_CLEAR_X0 && sTP_Draw.Xpoint <= BTN_CLEAR_X1 &&
                 sTP_Draw.Ypoint >= BTN_CLEAR_Y0 && sTP_Draw.Ypoint <= BTN_CLEAR_Y1)
        {
            TP_ClearCanvas();
            action = 2;
            sleep_ms(250);
        }
        // Central Drawing Area (BOX_X0 < x < BOX_X1 && BOX_Y0 < y < BOX_Y1)
        else if (sTP_Draw.Xpoint > (BOX_X0 + 3) && sTP_Draw.Xpoint < (BOX_X1 - 3) &&
                 sTP_Draw.Ypoint > (BOX_Y0 + 3) && sTP_Draw.Ypoint < (BOX_Y1 - 3))
        {
            GUI_DrawPoint(sTP_Draw.Xpoint, sTP_Draw.Ypoint, BLACK, DOT_PIXEL_2X2, DOT_FILL_RIGHTUP);
            Capture_SetPixel(sTP_Draw.Xpoint, sTP_Draw.Ypoint);
        }
    }
    SPI4W_Write_Byte(0xFF);

    return action;
}

void TP_Init(LCD_SCAN_DIR Lcd_ScanDir, mutex_t *mutex)
{
    DEV_Digital_Write(TP_CS_PIN, 1);
    sTP_DEV.TP_Scan_Dir = Lcd_ScanDir;
    p_mutex = mutex;
    TP_Read_ADC_XY(&sTP_DEV.Xpoint, &sTP_DEV.Ypoint);
}


