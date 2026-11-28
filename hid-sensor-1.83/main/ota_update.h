/*
 * ota_update.h — 通过 GitHub Releases 检查并下载 ESP32 固件
 */
#ifndef OTA_UPDATE_H
#define OTA_UPDATE_H

#include <stdbool.h>
#include <stddef.h>
#include "esp_err.h"

#define OTA_GITHUB_OWNER "fjkdashg"
#define OTA_GITHUB_REPO  "display-controler"
#define OTA_ASSET_NAME   "hid_sensor_183.bin"

esp_err_t ota_update_init(void);
void ota_update_trigger_check(void);
bool ota_update_is_busy(void);
void ota_update_get_status(char *buf, size_t len);

#endif /* OTA_UPDATE_H */
