/*
 * ui.c — 240x284 界面绘制。
 *
 * 只用 5x7 点阵 + 整数缩放，不引入 LVGL，省 flash 也省 RAM。
 * 内容全部大写英文/数字，避免中文字库体积。
 */
#include "ui.h"
#include "lcd_st7789.h"
#include "board.h"
#include <stdio.h>
#include <string.h>

/* RGB565 */
#define C_BG      0x0000
#define C_WHITE   0xFFFF
#define C_DIM     0x8410
#define C_ACCENT  0x07FF  /* 青 */
#define C_OK      0x07E0  /* 绿 */
#define C_WARN    0xFD20  /* 橙 */
#define C_GRID    0x2124

typedef struct {
    char    c;
    uint8_t col[5];
} glyph_t;

static const glyph_t FONT[] = {
    { ' ', { 0x00, 0x00, 0x00, 0x00, 0x00 } },
    { '.', { 0x00, 0x60, 0x60, 0x00, 0x00 } },
    { '-', { 0x08, 0x08, 0x08, 0x08, 0x08 } },
    { ':', { 0x00, 0x36, 0x36, 0x00, 0x00 } },
    { '/', { 0x20, 0x10, 0x08, 0x04, 0x02 } },
    { '+', { 0x08, 0x08, 0x3E, 0x08, 0x08 } },
    { '%', { 0x63, 0x13, 0x08, 0x64, 0x63 } },
    { '0', { 0x3E, 0x51, 0x49, 0x45, 0x3E } },
    { '1', { 0x00, 0x42, 0x7F, 0x40, 0x00 } },
    { '2', { 0x42, 0x61, 0x51, 0x49, 0x46 } },
    { '3', { 0x21, 0x41, 0x45, 0x4B, 0x31 } },
    { '4', { 0x18, 0x14, 0x12, 0x7F, 0x10 } },
    { '5', { 0x27, 0x45, 0x45, 0x45, 0x39 } },
    { '6', { 0x3C, 0x4A, 0x49, 0x49, 0x30 } },
    { '7', { 0x01, 0x71, 0x09, 0x05, 0x03 } },
    { '8', { 0x36, 0x49, 0x49, 0x49, 0x36 } },
    { '9', { 0x06, 0x49, 0x49, 0x29, 0x1E } },
    { 'A', { 0x7E, 0x11, 0x11, 0x11, 0x7E } },
    { 'B', { 0x7F, 0x49, 0x49, 0x49, 0x36 } },
    { 'C', { 0x3E, 0x41, 0x41, 0x41, 0x22 } },
    { 'D', { 0x7F, 0x41, 0x41, 0x22, 0x1C } },
    { 'E', { 0x7F, 0x49, 0x49, 0x49, 0x41 } },
    { 'F', { 0x7F, 0x09, 0x09, 0x09, 0x01 } },
    { 'G', { 0x3E, 0x41, 0x49, 0x49, 0x7A } },
    { 'H', { 0x7F, 0x08, 0x08, 0x08, 0x7F } },
    { 'I', { 0x00, 0x41, 0x7F, 0x41, 0x00 } },
    { 'J', { 0x20, 0x40, 0x41, 0x3F, 0x01 } },
    { 'K', { 0x7F, 0x08, 0x14, 0x22, 0x41 } },
    { 'L', { 0x7F, 0x40, 0x40, 0x40, 0x40 } },
    { 'M', { 0x7F, 0x02, 0x0C, 0x02, 0x7F } },
    { 'N', { 0x7F, 0x04, 0x08, 0x10, 0x7F } },
    { 'O', { 0x3E, 0x41, 0x41, 0x41, 0x3E } },
    { 'P', { 0x7F, 0x09, 0x09, 0x09, 0x06 } },
    { 'Q', { 0x3E, 0x41, 0x51, 0x21, 0x5E } },
    { 'R', { 0x7F, 0x09, 0x19, 0x29, 0x46 } },
    { 'S', { 0x46, 0x49, 0x49, 0x49, 0x31 } },
    { 'T', { 0x01, 0x01, 0x7F, 0x01, 0x01 } },
    { 'U', { 0x3F, 0x40, 0x40, 0x40, 0x3F } },
    { 'V', { 0x1F, 0x20, 0x40, 0x20, 0x1F } },
    { 'W', { 0x3F, 0x40, 0x38, 0x40, 0x3F } },
    { 'X', { 0x63, 0x14, 0x08, 0x14, 0x63 } },
    { 'Y', { 0x07, 0x08, 0x70, 0x08, 0x07 } },
    { 'Z', { 0x61, 0x51, 0x49, 0x45, 0x43 } },
};

static const uint8_t *find_glyph(char c)
{
    if (c >= 'a' && c <= 'z') c = (char)(c - 32);
    for (size_t i = 0; i < sizeof(FONT) / sizeof(FONT[0]); i++) {
        if (FONT[i].c == c) return FONT[i].col;
    }
    return FONT[0].col;  /* 未知字符画空格 */
}

static void fill_rect(int x, int y, int w, int h, uint16_t color)
{
    uint16_t *fb = lcd_fb();
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > LCD_W) w = LCD_W - x;
    if (y + h > LCD_H) h = LCD_H - y;
    if (w <= 0 || h <= 0) return;
    for (int j = 0; j < h; j++) {
        uint16_t *row = fb + (y + j) * LCD_W + x;
        for (int i = 0; i < w; i++) row[i] = color;
    }
}

static void draw_text(int x, int y, const char *s, int scale, uint16_t color)
{
    int cx = x;
    for (; *s; s++) {
        const uint8_t *g = find_glyph(*s);
        for (int col = 0; col < 5; col++) {
            uint8_t bits = g[col];
            for (int row = 0; row < 7; row++) {
                if (bits & (1 << row)) {
                    fill_rect(cx + col * scale, y + row * scale, scale, scale, color);
                }
            }
        }
        cx += 6 * scale;
    }
}

static int text_width(const char *s, int scale)
{
    return (int)strlen(s) * 6 * scale - scale;
}

/* 右侧画一个"重力方向"示意：方框 + 高亮条指示哪条边朝下，随象限旋转
 * （Q0 正放指示在下、Q1 顺时针90°在右、Q2 倒立在顶、Q3 在左） */
static void draw_orientation_badge(int x, int y, int quad, uint16_t color)
{
    int size = 54;
    fill_rect(x, y, size, size, C_BG);

    int cx = x + size / 2;
    int cy = y + size / 2;
    int hw = size / 2 - 3;

    /* 画正方形边框（按 45° 旋转不影响，始终画正框） */
    fill_rect(cx - hw, cy - hw, 2 * hw, 2, color);
    fill_rect(cx - hw, cy + hw - 2, 2 * hw, 2, color);
    fill_rect(cx - hw, cy - hw, 2, 2 * hw, color);
    fill_rect(cx + hw - 2, cy - hw, 2, 2 * hw, color);

    /* 高亮条表示重力方向（哪条边贴地） */
    int len = hw - 6;
    switch (quad & 3) {
        case 0: fill_rect(cx - len, cy + hw - 9, 2 * len, 5, C_ACCENT); break;              /* 下 */
        case 1: fill_rect(cx + hw - 9, cy - len, 5, 2 * len, C_ACCENT); break;              /* 右 */
        case 2: fill_rect(cx - len, cy - hw + 4, 2 * len, 5, C_ACCENT); break;              /* 上 */
        case 3: fill_rect(cx - hw + 4, cy - len, 5, 2 * len, C_ACCENT); break;              /* 左 */
    }
}

void ui_draw(const imu_sample_t *s, bool hid_mounted, int secs_to_blank)
{
    uint16_t *fb = lcd_fb();
    for (int i = 0; i < LCD_W * LCD_H; i++) fb[i] = C_BG;

    /* 顶栏 */
    draw_text(8, 6, "TILT2HID", 1, C_DIM);
    draw_text(LCD_W - text_width("USB HID", 1) - 8, 6, "USB HID", 1,
              hid_mounted ? C_OK : C_WARN);

    fill_rect(0, 18, LCD_W, 1, C_GRID);

    /* 主区：大 ROT 数字 + 朝向示意 */
    draw_text(10, 28, "ROT", 1, C_DIM);

    char buf[32];
    int deg = s->quad * 90;
    snprintf(buf, sizeof(buf), "%d", deg);
    draw_text(10, 40, buf, 4, C_WHITE);

    draw_orientation_badge(LCD_W - 66, 30, s->quad, C_DIM);

    /* 屏幕形态文字 */
    const char *shape = (deg == 0 || deg == 180) ? "LANDSCAPE" : "PORTRAIT";
    draw_text(10, 72, shape, 1, C_ACCENT);

    fill_rect(0, 86, LCD_W, 1, C_GRID);

    /* 角度 */
    snprintf(buf, sizeof(buf), "ANGLE %5.1f", (double)s->roll);
    draw_text(10, 94, buf, 2, C_WHITE);

    /* 加速度三轴 */
    snprintf(buf, sizeof(buf), "X %+.2f G", (double)s->ax);
    draw_text(10, 116, buf, 1, C_DIM);
    snprintf(buf, sizeof(buf), "Y %+.2f G", (double)s->ay);
    draw_text(10, 130, buf, 1, C_DIM);
    snprintf(buf, sizeof(buf), "Z %+.2f G", (double)s->az);
    draw_text(10, 144, buf, 1, C_DIM);

    /* 状态 */
    fill_rect(0, 160, LCD_W, 1, C_GRID);
    draw_text(10, 168, "STABLE", 1, C_DIM);
    draw_text(80, 168, s->stable ? "YES" : "MOVING", 1, s->stable ? C_OK : C_WARN);

    /* 息屏倒计时 */
    fill_rect(0, 186, LCD_W, 1, C_GRID);
    snprintf(buf, sizeof(buf), "BLANK IN %ds", secs_to_blank);
    draw_text(10, 194, buf, 1, C_DIM);
    draw_text(10, 208, "TOUCH TO WAKE", 1, C_DIM);

    /* 底部：象限代号，便于标定时对照 */
    snprintf(buf, sizeof(buf), "Q%d / %d DEG", s->quad, deg);
    draw_text(10, LCD_H - 14, buf, 1, C_GRID);

    lcd_flush();
}
