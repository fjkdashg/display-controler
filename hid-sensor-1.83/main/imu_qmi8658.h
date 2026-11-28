#pragma once

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    float ax, ay, az;   /* g，已低通 */
    float gx, gy, gz;   /* dps */
    float roll;         /* 绕板面法线的重力方向角，0..360，单位度 */
    int   quad;         /* 0/1/2/3 -> 0°/90°/180°/270° */
    bool  stable;       /* 连续 STABLE_FRAMES 帧同象限 */
} imu_sample_t;

bool imu_init(void);
bool imu_read(imu_sample_t *out);

#ifdef __cplusplus
}
#endif
