/*
 * ota_update.c — 从 GitHub Releases 检查并应用 ESP32 固件更新
 *
 * 流程：
 *   1. 等待 Wi-Fi 连接；
 *   2. GET https://api.github.com/repos/<owner>/<repo>/releases/latest；
 *   3. 解析 tag_name，与 esp_app_get_description()->version 比较；
 *   4. 若有新版本，找到名为 OTA_ASSET_NAME 的 release asset；
 *   5. esp_https_ota() 下载并写入另一个 app 分区，成功后重启。
 *
 * 证书校验使用 mbedTLS certificate bundle，不放宽 TLS 校验。
 */
#include "ota_update.h"
#include "wifi_manager.h"

#include "esp_app_desc.h"
#include "esp_https_ota.h"
#include "esp_http_client.h"
#include "esp_crt_bundle.h"
#include "esp_log.h"
#include "esp_system.h"

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define OTA_API_URL  "https://api.github.com/repos/" OTA_GITHUB_OWNER "/" OTA_GITHUB_REPO "/releases/latest"
#define OTA_UA       "display-auto-rotate-esp32/1.0"
#define OTA_BUF_SIZE 32768

static const char *TAG = "ota";

static volatile bool s_busy = false;
static char s_status[128] = "idle";
static char s_http_buf[OTA_BUF_SIZE];

typedef struct {
    int major;
    int minor;
    int patch;
} ota_version_t;

typedef struct {
    char tag[32];
    char url[512];
} release_info_t;

/* ---------------- 小工具 ---------------- */
static void set_status(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(s_status, sizeof(s_status), fmt, ap);
    va_end(ap);
}

static int parse_number(const char **p)
{
    int n = 0;
    while (**p >= '0' && **p <= '9') {
        n = n * 10 + (**p - '0');
        (*p)++;
    }
    return n;
}

static ota_version_t parse_version(const char *s)
{
    ota_version_t v = { 0, 0, 0 };
    if (!s) {
        return v;
    }

    while (*s && !(*s >= '0' && *s <= '9')) {
        s++;
    }
    v.major = parse_number(&s);
    if (*s == '.') {
        s++;
        v.minor = parse_number(&s);
    }
    if (*s == '.') {
        s++;
        v.patch = parse_number(&s);
    }
    return v;
}

static int version_compare(ota_version_t a, ota_version_t b)
{
    if (a.major != b.major) {
        return a.major > b.major ? 1 : -1;
    }
    if (a.minor != b.minor) {
        return a.minor > b.minor ? 1 : -1;
    }
    if (a.patch != b.patch) {
        return a.patch > b.patch ? 1 : -1;
    }
    return 0;
}

static const char *current_version(void)
{
    const esp_app_desc_t *desc = esp_app_get_description();
    return (desc && desc->version[0]) ? desc->version : "0.0.0";
}

static esp_err_t http_event_handler(esp_http_client_event_t *evt)
{
    (void)evt;
    return ESP_OK;
}

/* ---------------- 轻量 JSON 字符串提取（避免额外组件依赖） ---------------- */
static const char *skip_json_ws(const char *p)
{
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') {
        p++;
    }
    return p;
}

static const char *find_json_key(const char *json, const char *key)
{
    char needle[64];
    snprintf(needle, sizeof(needle), "\"%s\"", key);
    return strstr(json, needle);
}

static bool json_get_string(const char *json, const char *key,
                            char *out, size_t out_len)
{
    if (out_len == 0) {
        return false;
    }
    const char *p = find_json_key(json, key);
    if (!p) {
        return false;
    }
    p = strchr(p, ':');
    if (!p) {
        return false;
    }
    p = skip_json_ws(p + 1);
    if (*p != '"') {
        return false;
    }
    p++;

    size_t n = 0;
    while (*p && *p != '"') {
        char c = *p;
        if (c == '\\' && p[1]) {
            p++;
            switch (*p) {
                case 'n': c = '\n'; break;
                case 't': c = '\t'; break;
                case 'r': c = '\r'; break;
                default:  c = *p; break;
            }
        }
        if (n + 1 < out_len) {
            out[n++] = c;
        }
        p++;
    }
    out[n] = '\0';
    return true;
}

static const char *matching_json_brace(const char *p)
{
    int depth = 0;
    bool in_string = false;
    bool escaped = false;

    for (; *p; p++) {
        char c = *p;
        if (in_string) {
            if (escaped) {
                escaped = false;
            } else if (c == '\\') {
                escaped = true;
            } else if (c == '"') {
                in_string = false;
            }
            continue;
        }
        if (c == '"') {
            in_string = true;
        } else if (c == '{') {
            depth++;
        } else if (c == '}') {
            depth--;
            if (depth == 0) {
                return p;
            }
        }
    }
    return NULL;
}

static bool find_asset_url(const char *json, char *url, size_t url_len)
{
    const char *p = find_json_key(json, "assets");
    if (!p) {
        return false;
    }
    p = strchr(p, '[');
    if (!p) {
        return false;
    }

    char obj[2048];
    while ((p = strchr(p, '{')) != NULL) {
        const char *end = matching_json_brace(p);
        if (!end) {
            return false;
        }
        size_t obj_len = (size_t)(end - p + 1);
        if (obj_len >= sizeof(obj)) {
            obj_len = sizeof(obj) - 1;
        }
        memcpy(obj, p, obj_len);
        obj[obj_len] = '\0';

        char name[128];
        if (json_get_string(obj, "name", name, sizeof(name)) &&
            strcmp(name, OTA_ASSET_NAME) == 0) {
            return json_get_string(obj, "browser_download_url", url, url_len);
        }
        p = end + 1;
        if (*p == ']') {
            break;
        }
    }
    return false;
}

/* ---------------- GitHub Releases 查询 ---------------- */
static bool fetch_latest_release(release_info_t *out)
{
    esp_http_client_config_t config = {
        .url = OTA_API_URL,
        .event_handler = http_event_handler,
        .crt_bundle_attach = esp_crt_bundle_attach,
        .user_agent = OTA_UA,
        .timeout_ms = 10000,
    };

    esp_http_client_handle_t client = esp_http_client_init(&config);
    if (!client) {
        return false;
    }

    esp_http_client_set_header(client, "Accept", "application/vnd.github+json");
    esp_err_t err = esp_http_client_open(client, 0);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "GitHub API open failed: %s", esp_err_to_name(err));
        esp_http_client_cleanup(client);
        return false;
    }

    int content_len = esp_http_client_fetch_headers(client);
    int status = esp_http_client_get_status_code(client);
    if (status != 200) {
        ESP_LOGE(TAG, "GitHub API HTTP %d (len=%d)", status, content_len);
        esp_http_client_close(client);
        esp_http_client_cleanup(client);
        return false;
    }

    int read_len = esp_http_client_read_response(client, s_http_buf, sizeof(s_http_buf) - 1);
    esp_http_client_close(client);
    esp_http_client_cleanup(client);

    if (read_len <= 0) {
        ESP_LOGE(TAG, "GitHub API empty response (%d)", read_len);
        return false;
    }
    s_http_buf[read_len] = '\0';

    if (!json_get_string(s_http_buf, "tag_name", out->tag, sizeof(out->tag))) {
        ESP_LOGE(TAG, "release has no tag_name");
        return false;
    }

    if (!find_asset_url(s_http_buf, out->url, sizeof(out->url))) {
        ESP_LOGE(TAG, "release %s has no asset named '%s'", out->tag, OTA_ASSET_NAME);
        return false;
    }

    ESP_LOGI(TAG, "latest release: %s", out->tag);
    return true;
}

/* ---------------- OTA 任务 ---------------- */
static void ota_task(void *arg)
{
    (void)arg;

    set_status("waiting for Wi-Fi");
    if (!wifi_manager_wait_connected(30000)) {
        ESP_LOGW(TAG, "Wi-Fi not connected, skip OTA check");
        set_status("Wi-Fi not connected");
        goto done;
    }

    release_info_t info;
    memset(&info, 0, sizeof(info));
    set_status("checking GitHub Releases");
    if (!fetch_latest_release(&info)) {
        set_status("check failed");
        goto done;
    }

    const char *cur = current_version();
    ota_version_t remote = parse_version(info.tag);
    ota_version_t now = parse_version(cur);
    ESP_LOGI(TAG, "current=%s remote=%s", cur, info.tag);

    if (version_compare(remote, now) <= 0) {
        ESP_LOGI(TAG, "firmware is up to date");
        set_status("up-to-date (%s)", cur);
        goto done;
    }

    set_status("downloading %s", info.tag);
    ESP_LOGI(TAG, "downloading %s", info.url);

    esp_http_client_config_t http_config = {
        .url = info.url,
        .event_handler = http_event_handler,
        .crt_bundle_attach = esp_crt_bundle_attach,
        .user_agent = OTA_UA,
        .timeout_ms = 20000,
    };
    esp_https_ota_config_t ota_config = {
        .http_config = &http_config,
    };

    esp_err_t err = esp_https_ota(&ota_config);
    if (err == ESP_OK) {
        ESP_LOGI(TAG, "OTA OK, rebooting into %s", info.tag);
        set_status("updated to %s, rebooting", info.tag);
        vTaskDelay(pdMS_TO_TICKS(500));
        esp_restart();
    }

    ESP_LOGE(TAG, "OTA failed: %s", esp_err_to_name(err));
    set_status("OTA failed: %s", esp_err_to_name(err));

done:
    s_busy = false;
    vTaskDelete(NULL);
}

static void ota_auto_task(void *arg)
{
    (void)arg;

    if (wifi_manager_wait_connected(60000)) {
        ESP_LOGI(TAG, "Wi-Fi ready, checking GitHub Releases");
        ota_update_trigger_check();
    } else {
        ESP_LOGW(TAG, "Wi-Fi not ready within 60s, skip automatic OTA check");
        set_status("Wi-Fi not connected");
    }
    vTaskDelete(NULL);
}

/* ---------------- 公共接口 ---------------- */
esp_err_t ota_update_init(void)
{
    BaseType_t ok = xTaskCreate(ota_auto_task, "ota_boot", 4096, NULL, 5, NULL);
    return ok == pdPASS ? ESP_OK : ESP_FAIL;
}

void ota_update_trigger_check(void)
{
    if (s_busy) {
        ESP_LOGW(TAG, "OTA already running");
        return;
    }
    s_busy = true;
    BaseType_t ok = xTaskCreate(ota_task, "ota_work", 12288, NULL, 5, NULL);
    if (ok != pdPASS) {
        s_busy = false;
        ESP_LOGE(TAG, "create OTA task failed");
    }
}

bool ota_update_is_busy(void)
{
    return s_busy;
}

void ota_update_get_status(char *buf, size_t len)
{
    strncpy(buf, s_status, len - 1);
    buf[len - 1] = '\0';
}
