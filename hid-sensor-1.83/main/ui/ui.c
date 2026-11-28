/*
 * ui.c — UI 页面状态、分发与触摸导航
 */
#include "ui_internal.h"
#include "lcd_st7789.h"

int            ui_s_page          = 0;
settings_view_t ui_s_view          = SETTINGS_MENU;
int            ui_s_menu_scroll   = 0;
int            ui_s_network_scroll = 0;

void ui_draw(const imu_sample_t *s, bool hid_mounted, int secs_to_blank)
{
    if (ui_s_page == 0) {
        ui_draw_page_clock();
    } else if (ui_s_page == 1) {
        ui_draw_page_sensor(s, hid_mounted, secs_to_blank);
    } else {
        ui_draw_settings();
    }
    lcd_flush();
}

void ui_on_swipe(bool left)
{
    if (left) {
        if (ui_s_page == 0) {
            ui_s_page = 1;
        } else if (ui_s_page == 1) {
            ui_s_page = -1;
            ui_s_view = SETTINGS_MENU;
            ui_settings_menu_clamp_scroll();
        }
    } else {
        if (ui_s_page == -1) {
            ui_s_page = 1;
        } else if (ui_s_page == 1) {
            ui_s_page = 0;
        }
    }
}

void ui_on_tap(uint16_t x, uint16_t y)
{
    if (ui_s_page != -1) {
        return;
    }
    ui_settings_on_tap(x, y);
}

bool ui_scroll_by(int dy)
{
    if (ui_s_page != -1) {
        return false;
    }
    if (ui_s_view == SETTINGS_MENU) {
        return ui_settings_menu_scroll_by(dy);
    }
    if (ui_s_view == SETTINGS_NETWORK) {
        return ui_settings_network_scroll_by(dy);
    }
    return false;
}

int ui_page(void)
{
    return ui_s_page;
}
