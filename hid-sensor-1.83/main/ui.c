/*
 * ui.c — 240x284 界面绘制。
 *
 * 只用 5x7 点阵 + 整数缩放，不引入 LVGL，省 flash 也省 RAM。
 * 内容全部大写英文/数字，避免中文字库体积。
 */
#include "ui.h"
#include "lcd_st7789.h"
#include "board.h"
#include "ota_update.h"
#include "wifi_manager.h"
#include "screen_timeout.h"
#include "esp_log.h"
#include "esp_system.h"
#include "soc/rtc_cntl_reg.h"
#include <stdio.h>
#include <string.h>
#include <time.h>
/* newlib sys/types.h 有 BSD 兼容宏 "#define quad quad_t"，
 * 会污染 imu_sample_t 的成员名 s->quad，这里解除 */
#undef quad

/* RGB565 */
#define C_BG      0x0000
#define C_WHITE   0xFFFF
#define C_DIM     0x8410
#define C_ACCENT  0x07FF  /* 青 */
#define C_OK      0x07E0  /* 绿 */
#define C_WARN    0xFD20  /* 橙 */
#define C_DL      0xFFE0  /* 黄：固件写入模式按钮 */
#define C_GRID    0x2124

/* 时钟页配色（RGB565） */
#define C_CLOCK_BG  0x3968  /* #392f41 */
#define C_CLOCK_FG  0xF79E  /* #f0f0f4 */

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

/* ---------------- 中文点阵字体（font_cn.h 自动生成） ----------------
 * 中文/全角 16x16（32B/字），ASCII 半角 8x16（16B/字）；
 * 字号 = 原 5x7 点阵的 2 倍以上（16px 起，标题/按钮 2x 放大到 32px）。
 * 未收录的字符回退旧 5x7 点阵（scale 2），保证任意 ASCII（SSID 等）可见。 */
#include "font_cn.h"

/* UTF-8 解码一个码点，*p 前进实际消耗的字节数 */
static uint32_t utf8_next(const char **p)
{
    const uint8_t *s = (const uint8_t *)*p;
    uint8_t c = s[0];
    uint32_t cp = c;
    int len = 1;
    if ((c & 0xE0) == 0xC0) { cp = c & 0x1Fu; len = 2; }
    else if ((c & 0xF0) == 0xE0) { cp = c & 0x0Fu; len = 3; }
    else if ((c & 0xF8) == 0xF0) { cp = c & 0x07u; len = 4; }
    int consumed = 1;
    for (int i = 1; i < len && s[i]; i++) {
        cp = (cp << 6) | (uint32_t)(s[i] & 0x3Fu);
        consumed++;
    }
    *p += consumed;
    return cp;
}

/* 查字形：ASCII -> 8x16；CJK -> 16x16（二分）；未收录返回 NULL */
static const uint8_t *font_cn_glyph(uint32_t cp, int *w)
{
    if (cp >= FONT_CN_ASCII_FIRST && cp <= FONT_CN_ASCII_LAST) {
        *w = 8;
        return &FONT_CN_ASCII[(cp - FONT_CN_ASCII_FIRST) * 16u];
    }
    int lo = 0, hi = (int)FONT_CN_CJK_COUNT - 1;
    while (lo <= hi) {
        int mid = (lo + hi) / 2;
        if (FONT_CN_CJK_ENTRIES[mid].cp == cp) {
            *w = 16;
            return &FONT_CN_CJK_DATA[FONT_CN_CJK_ENTRIES[mid].off];
        }
        if (FONT_CN_CJK_ENTRIES[mid].cp < cp) lo = mid + 1;
        else hi = mid - 1;
    }
    return NULL;
}

static int font_cn_char_w(uint32_t cp)
{
    int w = 0;
    return font_cn_glyph(cp, &w) ? w : 10;   /* 回退字形按 10px 计宽 */
}

/* UTF-8 文本宽度（scale=1 时中文 16px、ASCII 8px） */
static int text_width_cn(const char *s, int scale)
{
    int w = 0;
    while (*s) {
        uint32_t cp = utf8_next(&s);
        w += (font_cn_char_w(cp) + 1) * scale;
    }
    return w > 0 ? w - scale : 0;
}

/* 绘制一行 UTF-8 文本；缺字回退旧 5x7（scale 2）。返回结束 x。 */
static int draw_text_cn(int x, int y, const char *s, uint16_t color, int scale)
{
    int cx = x;
    while (*s) {
        uint32_t cp = utf8_next(&s);
        int w = 0;
        const uint8_t *g = font_cn_glyph(cp, &w);
        if (g) {
            int bytes = (w == 16) ? 2 : 1;
            for (int row = 0; row < 16; row++) {
                for (int col = 0; col < w; col++) {
                    uint8_t bit = g[row * bytes + (col >> 3)] & (0x80u >> (col & 7));
                    if (bit) {
                        fill_rect(cx + col * scale, y + row * scale,
                                  scale, scale, color);
                    }
                }
            }
            cx += (w + 1) * scale;
        } else {
            /* 回退：旧 5x7 点阵放大 2 倍（高 14px），未知字符画 '?' */
            const uint8_t *lg = find_glyph((cp < 128) ? (char)cp : '?');
            for (int col = 0; col < 5; col++) {
                for (int row = 0; row < 7; row++) {
                    if (lg[col] & (1 << row)) {
                        fill_rect(cx + col * 2, y + row * 2, 2, 2, color);
                    }
                }
            }
            cx += 12;
        }
    }
    return cx;
}

/* 按最大宽度截断换行逐行绘制（用于 OTA 状态等长文本） */
static void draw_wrapped_cn(int x, int y, const char *s, int max_w,
                            int line_h, uint16_t color)
{
    char line[128];
    while (*s) {
        int w = 0;
        const char *start = s;
        const char *cut = s;
        while (*s && *s != '\n') {
            const char *prev = s;
            uint32_t cp = utf8_next(&s);
            w += font_cn_char_w(cp) + 1;
            if (w > max_w) {
                s = prev;
                break;
            }
            cut = s;
        }
        size_t bytes = (size_t)(cut - start);
        if (bytes >= sizeof(line)) bytes = sizeof(line) - 1;
        memcpy(line, start, bytes);
        line[bytes] = '\0';
        draw_text_cn(x, y, line, color, 1);
        y += line_h;
        if (*s == '\n') s++;
    }
}

/* ---------------- 页面模型 ----------------
 * 页面 0    = 时钟页（默认，SNTP 对时）
 * 页面 1    = 传感器首屏（原默认页）
 * 页面 -1   = 硬件设置：菜单 / 网络信息 / 更新
 * 左滑链：0 -> 1 -> -1；右滑反向
 */
typedef enum {
    SETTINGS_MENU = 0,
    SETTINGS_NETWORK,
    SETTINGS_UPDATE,
    SETTINGS_DISPLAY,
    SETTINGS_SYSTEM,
} settings_view_t;

static int s_page = 0;
static settings_view_t s_view = SETTINGS_MENU;

#define BTN_X           20
#define BTN_W           200
#define BTN_H           34
#define BTN_ACTION_Y    178
#define BTN_BACK_Y      232

/* 设置菜单：可滚动列表。
 * 项间距 46（按钮 34 + 12 间隙），视口为标题分隔线到 BACK 按钮之间；
 * 超出视口的项通过触摸上下拖动滚动（ui_scroll_by），BACK 固定不滚。 */
#define MENU_VIEW_TOP    72
#define MENU_VIEW_BOTTOM 224
#define MENU_ITEM_STEP   46
static const char *const MENU_LABELS[] = {
    "网络信息", "固件更新", "屏幕显示", "系统",
};
#define MENU_ITEM_COUNT  (sizeof(MENU_LABELS) / sizeof(MENU_LABELS[0]))

static int s_menu_scroll = 0;   /* 菜单滚动偏移（像素） */

static int menu_max_scroll(void)
{
    int content = (int)MENU_ITEM_COUNT * MENU_ITEM_STEP;
    int view = MENU_VIEW_BOTTOM - MENU_VIEW_TOP;
    int m = content - view;
    return m > 0 ? m : 0;
}

static int menu_item_y(int i)
{
    return MENU_VIEW_TOP + i * MENU_ITEM_STEP - s_menu_scroll;
}

bool ui_scroll_by(int dy)
{
    if (s_page != -1 || s_view != SETTINGS_MENU) {
        return false;
    }
    int max = menu_max_scroll();
    int ns = s_menu_scroll + dy;
    if (ns < 0) ns = 0;
    if (ns > max) ns = max;
    if (ns == s_menu_scroll) {
        return false;
    }
    s_menu_scroll = ns;
    return true;
}

static void draw_button(int x, int y, int w, int h, const char *label, uint16_t color)
{
    fill_rect(x, y, w, h, C_BG);
    fill_rect(x, y, w, 2, color);
    fill_rect(x, y + h - 2, w, 2, color);
    fill_rect(x, y, 2, h, color);
    fill_rect(x + w - 2, y, 2, h, color);
    int tw = text_width_cn(label, 2);
    draw_text_cn(x + (w - tw) / 2, y + (h - 32) / 2, label, color, 2);
}

static void draw_progress(int x, int y, int w, int h, int percent)
{
    if (percent < 0) percent = 0;
    if (percent > 100) percent = 100;
    fill_rect(x, y, w, h, C_GRID);
    int inner = w - 4;
    int filled = (inner * percent) / 100;
    if (filled > 0) {
        fill_rect(x + 2, y + 2, filled, h - 4, C_OK);
    }
    char buf[16];
    snprintf(buf, sizeof(buf), "%d%%", percent);
    draw_text_cn(x + 2, y - 18, buf, 1, C_WHITE);
}

static bool hit_box(uint16_t x, uint16_t y, int bx, int by, int w, int h)
{
    return x >= bx && x < bx + w && y >= by && y < by + h;
}

/* 带 8px 外扩命中区：修复触摸在屏幕下部与显示轻微不对齐时 BACK 点不中 */
static bool hit_box_margin(uint16_t x, uint16_t y, int bx, int by, int w, int h, int m)
{
    return hit_box(x, y, bx - m, by - m, w + 2 * m, h + 2 * m);
}

/* 屏幕 4 角是 10×10px 圆弧，圆角区内不放任何文字：所有文字/元素
 * 距四条边至少 12px（UI_EDGE_MARGIN），顶部横线随之下移。 */
#define UI_EDGE_MARGIN  12

static void draw_settings_top(const char *title)
{
    uint16_t *fb = lcd_fb();
    for (int i = 0; i < LCD_W * LCD_H; i++) fb[i] = C_BG;
    draw_text_cn(UI_EDGE_MARGIN, 10, "设置", 1, C_DIM);
    fill_rect(0, 24, LCD_W, 1, C_GRID);
    draw_text_cn(UI_EDGE_MARGIN, 30, title, C_WHITE, 2);
    fill_rect(0, 66, LCD_W, 1, C_GRID);
}

static void draw_settings_menu(void)
{
    draw_settings_top("硬件菜单");

    for (size_t i = 0; i < MENU_ITEM_COUNT; i++) {
        int y = menu_item_y((int)i);
        if (y + BTN_H <= MENU_VIEW_TOP || y >= MENU_VIEW_BOTTOM) {
            continue;   /* 视口外不画 */
        }
        draw_button(BTN_X, y, BTN_W, BTN_H, MENU_LABELS[i], C_ACCENT);
    }

    /* 右侧滚动条：有可滚内容时显示 */
    int max = menu_max_scroll();
    if (max > 0) {
        int track_h = MENU_VIEW_BOTTOM - MENU_VIEW_TOP;
        int thumb_h = track_h * (track_h - max > 0 ? track_h - max : 8) / track_h;
        int thumb_y = MENU_VIEW_TOP + (track_h - thumb_h) * s_menu_scroll / max;
        fill_rect(LCD_W - 6, MENU_VIEW_TOP, 3, track_h, C_GRID);
        fill_rect(LCD_W - 6, thumb_y, 3, thumb_h, C_ACCENT);
    }

    draw_button(BTN_X, BTN_BACK_Y, BTN_W, BTN_H, "返回", C_DIM);
    draw_text_cn(UI_EDGE_MARGIN, LCD_H - 18, "右滑返回传感器", 1, C_GRID);
}

/* ---------------- 页面 -1：系统（手动重启 / 固件写入模式） ---------------- */

/* 重启进 ROM 下载模式（固件写入）：置 RTC 强制下载标志后复位。
 * 复位后芯片由 ROM USB-Serial-JTAG 枚举，可直接 idf.py/esptool 烧录，
 * 无需按住 BOOT 再插拔 USB；esptool 硬复位前会自动清掉该标志。 */
static void enter_download_mode(void)
{
    REG_WRITE(RTC_CNTL_OPTION1_REG, RTC_CNTL_FORCE_DOWNLOAD_BOOT);
    esp_restart();
}

#define BTN_REBOOT_Y  150
#define BTN_DL_Y      190

static void draw_system_view(void)
{
    char ver[32];
    ota_update_get_local_version(ver, sizeof(ver));
    draw_settings_top("系统");

    draw_text_cn(UI_EDGE_MARGIN, 80, "固件版本", 1, C_DIM);
    draw_text_cn(UI_EDGE_MARGIN + 76, 80, ver, 1, C_WHITE);
    draw_text_cn(UI_EDGE_MARGIN, 104, "立即重启", 1, C_DIM);

    draw_button(BTN_X, BTN_REBOOT_Y, BTN_W, BTN_H, "重启设备", C_WARN);
    draw_button(BTN_X, BTN_DL_Y, BTN_W, BTN_H, "固件写入模式", C_DL);
    draw_button(BTN_X, BTN_BACK_Y, BTN_W, BTN_H, "返回", C_DIM);
}

/* ---------------- 页面 -1：屏幕显示（息屏超时设置） ---------------- */
static const int BLANK_OPTIONS[] = { 30, 60, 120, 300, 600, 0 };  /* 0 = 长亮 */
static const char *const BLANK_LABELS[] = {
    "30 秒", "60 秒", "120 秒", "300 秒", "600 秒", "常亮",
};
#define BLANK_OPT_COUNT  (sizeof(BLANK_OPTIONS) / sizeof(BLANK_OPTIONS[0]))
#define DISP_ROW_H       24
#define DISP_ROW_Y0      76

static void draw_display_view(void)
{
    draw_settings_top("屏幕显示");

    draw_text_cn(UI_EDGE_MARGIN, 76, "息屏超时", 1, C_DIM);
    int cur = screen_timeout_get_s();

    for (size_t i = 0; i < BLANK_OPT_COUNT; i++) {
        int y = DISP_ROW_Y0 + (int)i * DISP_ROW_H;
        bool selected = (BLANK_OPTIONS[i] == cur);
        draw_text_cn(UI_EDGE_MARGIN, y, selected ? ">" : " ", 1, C_OK);
        draw_text_cn(UI_EDGE_MARGIN + 22, y, BLANK_LABELS[i], 1,
                     selected ? C_OK : C_WHITE);
    }

    draw_button(BTN_X, BTN_BACK_Y, BTN_W, BTN_H, "返回", C_DIM);
    draw_text_cn(UI_EDGE_MARGIN, LCD_H - 18, "点按即生效，已自动保存", 1, C_GRID);
}

static void draw_network_info(void)
{
    wifi_netinfo_t net;
    wifi_manager_get_netinfo(&net);
    draw_settings_top("网络信息");

    /* 逐字段分行：标签暗色 + 值亮色，行距 20（中文 16px） */
    const int x_label = UI_EDGE_MARGIN;
    const int x_value = 88;
    int y = 76;
    const char *fields_ok = net.connected ? "已连接" : "未连接";

    draw_text_cn(x_label, y, "状态", 1, C_DIM);
    draw_text_cn(x_value, y, fields_ok, 1, net.connected ? C_OK : C_WARN);
    y += 20;
    draw_text_cn(x_label, y, "网络名称", 1, C_DIM);
    draw_text_cn(x_value, y, net.ssid, 1, C_WHITE);
    y += 20;
    draw_text_cn(x_label, y, "IP 地址", 1, C_DIM);
    draw_text_cn(x_value, y, net.ip, 1, C_WHITE);
    y += 20;
    draw_text_cn(x_label, y, "子网掩码", 1, C_DIM);
    draw_text_cn(x_value, y, net.netmask, 1, C_WHITE);
    y += 20;
    draw_text_cn(x_label, y, "网关", 1, C_DIM);
    draw_text_cn(x_value, y, net.gw, 1, C_WHITE);
    y += 20;
    draw_text_cn(x_label, y, "DNS 服务器", 1, C_DIM);
    draw_text_cn(x_value, y, net.dns, 1, C_WHITE);
    y += 20;
    if (net.connected) {
        char rssi_buf[16];
        snprintf(rssi_buf, sizeof(rssi_buf), "%d dBm", net.rssi);
        draw_text_cn(x_label, y, "信号强度", 1, C_DIM);
        draw_text_cn(x_value, y, rssi_buf, 1, net.rssi >= -60 ? C_OK : C_WARN);
    }

    draw_button(BTN_X, BTN_BACK_Y, BTN_W, BTN_H, "返回", C_DIM);
    draw_text_cn(UI_EDGE_MARGIN, LCD_H - 18, "右滑返回传感器", 1, C_GRID);
}

static void draw_update_view(void)
{
    char local[32];
    char latest[32];
    char status[128];
    ota_state_t state = ota_update_get_state();

    ota_update_get_local_version(local, sizeof(local));
    draw_settings_top("固件更新");

    draw_text_cn(UI_EDGE_MARGIN, 76, "当前版本", 1, C_DIM);
    draw_text_cn(96, 76, local, 1, C_WHITE);

    draw_text_cn(UI_EDGE_MARGIN, 100, "最新版本", 1, C_DIM);
    if (ota_update_get_latest_version(latest, sizeof(latest))) {
        draw_text_cn(96, 100, latest, 1, C_ACCENT);
    } else {
        draw_text_cn(96, 100, "...", 1, C_WARN);
    }

    /* 状态文本：错误态用橙色醒目显示 */
    ota_update_get_status(status, sizeof(status));
    draw_wrapped_cn(UI_EDGE_MARGIN, 128, status, LCD_W - UI_EDGE_MARGIN * 2, 18,
                    state == OTA_STATE_FAILED ? C_WARN : C_WHITE);

    if (state == OTA_STATE_DOWNLOADING) {
        int pct = ota_update_get_progress();
        if (pct < 0) pct = 0;
        draw_progress(BTN_X, 166, BTN_W, 12, pct);
        /* 下载持续时间：整秒显示，随 10Hz UI 刷新每秒变化一次 */
        char time_buf[24];
        snprintf(time_buf, sizeof(time_buf), "用时 %d 秒",
                 ota_update_get_elapsed_s());
        int tw = text_width_cn(time_buf, 1);
        draw_text_cn(BTN_X + BTN_W - tw, 148, time_buf, 1, C_DIM);
    } else if (state == OTA_STATE_UPDATE_AVAILABLE) {
        draw_button(BTN_X, BTN_ACTION_Y, BTN_W, BTN_H, "更新", C_WARN);
    } else if (state == OTA_STATE_DOWNLOADED) {
        draw_button(BTN_X, BTN_ACTION_Y, BTN_W, BTN_H, "重启", C_OK);
    } else if (state == OTA_STATE_FAILED) {
        /* 下载/查询失败：显示重试按钮重新发起（重新查版本→下载） */
        draw_button(BTN_X, BTN_ACTION_Y, BTN_W, BTN_H, "重试", C_WARN);
    }

    draw_button(BTN_X, BTN_BACK_Y, BTN_W, BTN_H, "返回", C_DIM);
}

static void draw_settings(void)
{
    switch (s_view) {
        case SETTINGS_NETWORK:
            draw_network_info();
            break;
        case SETTINGS_UPDATE:
            draw_update_view();
            break;
        case SETTINGS_DISPLAY:
            draw_display_view();
            break;
        case SETTINGS_SYSTEM:
            draw_system_view();
            break;
        case SETTINGS_MENU:
        default:
            draw_settings_menu();
            break;
    }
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

static void draw_page0(const imu_sample_t *s, bool hid_mounted, int secs_to_blank)
{
    uint16_t *fb = lcd_fb();
    for (int i = 0; i < LCD_W * LCD_H; i++) fb[i] = C_BG;

    /* 顶栏（避开四角 10×10 圆弧：文字距边 ≥12px） */
    draw_text_cn(UI_EDGE_MARGIN, 8, "姿态传感器", 1, C_DIM);
    draw_text_cn(LCD_W - text_width_cn(hid_mounted ? "USB 已连接" : "USB 未连接", 1)
                 - UI_EDGE_MARGIN, 8,
                 hid_mounted ? "USB 已连接" : "USB 未连接", 1,
                 hid_mounted ? C_OK : C_WARN);

    fill_rect(0, 28, LCD_W, 1, C_GRID);

    /* 主区：旋转角度大数字 + 朝向示意 */
    draw_text_cn(UI_EDGE_MARGIN, 36, "旋转", 1, C_DIM);

    char buf[32];
    int deg = s->quad * 90;
    snprintf(buf, sizeof(buf), "%d", deg);
    draw_text_cn(UI_EDGE_MARGIN, 58, buf, C_WHITE, 2);

    draw_orientation_badge(LCD_W - 66, 40, s->quad, C_DIM);

    /* 屏幕形态 */
    draw_text_cn(UI_EDGE_MARGIN, 94,
                 (deg == 0 || deg == 180) ? "横屏" : "竖屏", 1, C_ACCENT);

    fill_rect(0, 114, LCD_W, 1, C_GRID);

    /* 角度 */
    snprintf(buf, sizeof(buf), "角度 %+07.1f", (double)s->roll);
    draw_text_cn(UI_EDGE_MARGIN, 122, buf, 1, C_WHITE);

    /* 加速度三轴 */
    snprintf(buf, sizeof(buf), "X 轴 %+.2f", (double)s->ax);
    draw_text_cn(UI_EDGE_MARGIN, 146, buf, 1, C_DIM);
    snprintf(buf, sizeof(buf), "Y 轴 %+.2f", (double)s->ay);
    draw_text_cn(UI_EDGE_MARGIN, 168, buf, 1, C_DIM);
    snprintf(buf, sizeof(buf), "Z 轴 %+.2f", (double)s->az);
    draw_text_cn(UI_EDGE_MARGIN, 190, buf, 1, C_DIM);

    fill_rect(0, 212, LCD_W, 1, C_GRID);

    /* 状态 */
    draw_text_cn(UI_EDGE_MARGIN, 220, "状态", 1, C_DIM);
    draw_text_cn(64, 220, s->stable ? "稳定" : "晃动", 1,
                 s->stable ? C_OK : C_WARN);

    /* 息屏倒计时（-1 = 长亮） */
    if (secs_to_blank < 0) {
        snprintf(buf, sizeof(buf), "息屏 常亮");
    } else {
        snprintf(buf, sizeof(buf), "息屏 %d 秒", secs_to_blank);
    }
    draw_text_cn(UI_EDGE_MARGIN, 244, buf, 1, C_DIM);
    draw_text_cn(96, 244, "触摸唤醒", 1, C_DIM);

    /* 底部：滑动提示 + 象限代号（x≥12 避开左下圆弧） */
    snprintf(buf, sizeof(buf), "方向 Q%d  %d°", s->quad, deg);
    draw_text_cn(UI_EDGE_MARGIN, LCD_H - 22, buf, 1, C_GRID);
    int hint_w = text_width_cn("左滑进入设置", 1);
    draw_text_cn(LCD_W - hint_w - UI_EDGE_MARGIN, LCD_H - 22,
                 "左滑进入设置", 1, C_GRID);
}

/* ---------------- 页面 0：时钟（默认页） ----------------
 * 数值用 7 段数码管字形自绘（DS-DIGIT 风格）：
 *   时：上行左对齐 x=12，右边距 ≥25% 屏宽，高 124；
 *   分：下行左边距 =30% 屏宽（x=72），右对齐至 228，高 124；
 *   两行行间距 12px（>10）。
 * 时间由 SNTP 同步（wifi_manager），未同步前显示 "--"。 */

/* 位序：bit0=a(顶) 1=b(右上) 2=c(右下) 3=d(底) 4=e(左下) 5=f(左上) 6=g(中) */
static void draw_7seg_digit(int x, int y, int h, char c, uint16_t color)
{
    int t = h / 7;
    if (t < 2) t = 2;
    int w = h * 55 / 100;       /* 数码管数字比点阵窄（DS-DIGIT 比例） */
    int half = h / 2;
    int v_len = half - t;
    int gy = y + half - t / 2;
    int by = y + h - t;

    int bits;
    switch (c) {
        case '0': bits = 63;  break;   /* a b c d e f     */
        case '1': bits = 6;   break;   /*     b c         */
        case '2': bits = 91;  break;   /* a b   d e   g   */
        case '3': bits = 79;  break;   /* a b c d   g     */
        case '4': bits = 102; break;   /*   b c   f g     */
        case '5': bits = 109; break;   /* a   c d f g     */
        case '6': bits = 125; break;   /* a   c d e f g   */
        case '7': bits = 7;   break;   /* a b c           */
        case '8': bits = 127; break;   /* 全段            */
        case '9': bits = 111; break;   /* a b c d f g     */
        case '-': bits = 64;  break;   /*     g           */
        default:  bits = 0;   break;
    }

    if (bits & 1)  fill_rect(x, y, w, t, color);                     /* a */
    if (bits & 2)  fill_rect(x + w - t, y + t, t, v_len, color);     /* b */
    if (bits & 4)  fill_rect(x + w - t, y + half, t, v_len, color);  /* c */
    if (bits & 8)  fill_rect(x, by, w, t, color);                    /* d */
    if (bits & 16) fill_rect(x, y + half, t, v_len, color);          /* e */
    if (bits & 32) fill_rect(x, y + t, t, v_len, color);             /* f */
    if (bits & 64) fill_rect(x, gy, w, t, color);                    /* g */
}

static void draw_7seg_pair(const char *s, int x, int y, int h, uint16_t color)
{
    int w = h * 55 / 100;
    int gap = h * 15 / 100;
    draw_7seg_digit(x, y, h, s[0], color);
    draw_7seg_digit(x + w + gap, y, h, s[1], color);
}

static void draw_clock_page(void)
{
    uint16_t *fb = lcd_fb();
    for (int i = 0; i < LCD_W * LCD_H; i++) fb[i] = C_CLOCK_BG;

    time_t now = time(NULL);
    struct tm tm_now;
    localtime_r(&now, &tm_now);
    bool synced = (tm_now.tm_year + 1900) >= 2024;

    char hh[8];
    char mm[8];
    if (synced) {
        snprintf(hh, sizeof(hh), "%02d", tm_now.tm_hour);
        snprintf(mm, sizeof(mm), "%02d", tm_now.tm_min);
    } else {
        snprintf(hh, sizeof(hh), "--");
        snprintf(mm, sizeof(mm), "--");
    }

    /* 时：上行左对齐，右边距 ≥25% 屏宽（60px） */
    draw_7seg_pair(hh, UI_EDGE_MARGIN, 12, 124, C_CLOCK_FG);
    /* 分：下行左边距 =30% 屏宽（x=72），右对齐至 228；行间距 12px */
    draw_7seg_pair(mm, LCD_W * 30 / 100, LCD_H - 12 - 124, 124, C_CLOCK_FG);
}

/* ---------------- 对外绘制/事件 ---------------- */
void ui_draw(const imu_sample_t *s, bool hid_mounted, int secs_to_blank)
{
    if (s_page == 0) {
        draw_clock_page();
    } else if (s_page == 1) {
        draw_page0(s, hid_mounted, secs_to_blank);
    } else {
        draw_settings();
    }
    lcd_flush();
}

void ui_on_swipe(bool left)
{
    if (left) {
        /* 链式翻页：0 时钟 -> 1 姿态 -> -1 设置 */
        if (s_page == 0) {
            s_page = 1;
        } else if (s_page == 1) {
            s_page = -1;
            s_view = SETTINGS_MENU;
            if (s_menu_scroll > menu_max_scroll()) {
                s_menu_scroll = menu_max_scroll();
            }
        }
    } else {
        if (s_page == -1) {
            s_page = 1;
        } else if (s_page == 1) {
            s_page = 0;
        }
    }
}

void ui_on_tap(uint16_t x, uint16_t y)
{
    if (s_page != -1) {
        return;
    }
    /* 诊断：CDC 日志可见实际点按坐标（touch 与显示是否对齐） */
    ESP_LOGI("ui", "tap (%u,%u) view=%d", x, y, (int)s_view);

    switch (s_view) {
        case SETTINGS_MENU:
            for (size_t i = 0; i < MENU_ITEM_COUNT; i++) {
                int by = menu_item_y((int)i);
                if (by < MENU_VIEW_TOP || by + BTN_H > MENU_VIEW_BOTTOM) {
                    continue;   /* 视口外的项不可点 */
                }
                if (hit_box(x, y, BTN_X, by, BTN_W, BTN_H)) {
                    switch (i) {
                        case 0: s_view = SETTINGS_NETWORK; break;
                        case 1:
                            s_view = SETTINGS_UPDATE;
                            ota_update_query_latest();
                            break;
                        case 2: s_view = SETTINGS_DISPLAY; break;
                        case 3: s_view = SETTINGS_SYSTEM; break;
                    }
                    break;
                }
            }
            if (hit_box_margin(x, y, BTN_X, BTN_BACK_Y, BTN_W, BTN_H, 8)) {
                s_page = 0;
            }
            break;

        case SETTINGS_NETWORK:
            if (hit_box_margin(x, y, BTN_X, BTN_BACK_Y, BTN_W, BTN_H, 8)) {
                s_view = SETTINGS_MENU;
            }
            break;

        case SETTINGS_DISPLAY: {
            /* 6 行选项整行可点：x 从左边距到屏宽-边距 */
            for (size_t i = 0; i < BLANK_OPT_COUNT; i++) {
                int ry = DISP_ROW_Y0 + (int)i * DISP_ROW_H;
                if (hit_box(x, y, 0, ry, LCD_W, DISP_ROW_H - 2)) {
                    screen_timeout_set_s(BLANK_OPTIONS[i]);
                    break;
                }
            }
            if (hit_box_margin(x, y, BTN_X, BTN_BACK_Y, BTN_W, BTN_H, 8)) {
                s_view = SETTINGS_MENU;
            }
            break;
        }

        case SETTINGS_SYSTEM:
            if (hit_box(x, y, BTN_X, BTN_REBOOT_Y, BTN_W, BTN_H)) {
                ESP_LOGI("ui", "reboot requested from SYSTEM page");
                esp_restart();
            } else if (hit_box(x, y, BTN_X, BTN_DL_Y, BTN_W, BTN_H)) {
                ESP_LOGI("ui", "reboot into download mode requested from SYSTEM page");
                enter_download_mode();
            } else if (hit_box_margin(x, y, BTN_X, BTN_BACK_Y, BTN_W, BTN_H, 8)) {
                s_view = SETTINGS_MENU;
            }
            break;

        case SETTINGS_UPDATE: {
            ota_state_t state = ota_update_get_state();
            if (state == OTA_STATE_UPDATE_AVAILABLE &&
                hit_box(x, y, BTN_X, BTN_ACTION_Y, BTN_W, BTN_H)) {
                ota_update_start_manual();
            } else if (state == OTA_STATE_DOWNLOADED &&
                       hit_box(x, y, BTN_X, BTN_ACTION_Y, BTN_W, BTN_H)) {
                ota_update_reboot();
            } else if (state == OTA_STATE_FAILED &&
                       hit_box(x, y, BTN_X, BTN_ACTION_Y, BTN_W, BTN_H)) {
                /* 失败后点 RETRY：重新查询并下载 */
                ota_update_start_manual();
            } else if (hit_box_margin(x, y, BTN_X, BTN_BACK_Y, BTN_W, BTN_H, 8)) {
                s_view = SETTINGS_MENU;
            }
            break;
        }
    }
}

int ui_page(void)
{
    return s_page;
}
