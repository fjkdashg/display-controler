/*
 * wifi_manager.h — Wi-Fi STA 连接与 NVS 凭据管理
 *
 * 凭据不写入源码/固件常量区，首次通过 CDC 口下发：
 *   WIFI <ssid> <password>
 * 之后保存在 NVS 命名空间 sensorota，开机自动连接。
 */
#ifndef WIFI_MANAGER_H
#define WIFI_MANAGER_H

#include <stdbool.h>
#include <stddef.h>
#include "esp_err.h"

esp_err_t wifi_manager_init(void);
bool wifi_manager_save_credentials(const char *ssid, const char *password);
bool wifi_manager_has_credentials(void);
bool wifi_manager_is_connected(void);
bool wifi_manager_wait_connected(uint32_t timeout_ms);
void wifi_manager_get_status(char *buf, size_t len);

#endif /* WIFI_MANAGER_H */
