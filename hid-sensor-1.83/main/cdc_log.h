/*
 * cdc_log.h — 把 ESP-IDF 日志重定向到 TinyUSB CDC-ACM 调试串口
 */
#ifndef CDC_LOG_H
#define CDC_LOG_H

/*
 * 在 tinyusb_driver_install() 成功之后调用：
 *   1. 初始化 CDC-ACM 接口（复合设备的接口 0/1）
 *   2. 把 esp_log 的 vprintf 钩到 CDC
 *   3. 主机打开串口（DTR 拉起）时自动倾倒 8KB 环形日志缓冲，
 *      因此「插上→驱动初始化失败→之后才打开串口」的历史也能完整看到
 */
void cdc_log_init(void);

#endif /* CDC_LOG_H */
