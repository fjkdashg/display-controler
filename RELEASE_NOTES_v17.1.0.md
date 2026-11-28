# v17.1.0 发布说明

## 固件

- 新增左右滑动切页：默认首屏为编号 0；向左滑动进入 -1 设置页，向右滑动返回首屏。
- -1 设置页新增：
  - `NETWORK INFO`：显示固件当前 Wi-Fi 连接状态、SSID 与 IP（不显示密码）。
  - `UPDATE`：显示本机固件版本与 GitHub Releases 最新固件版本。
    - 版本不一致时显示 `UPDATE` 按钮，点击后开始 OTA 下载并实时显示进度百分比。
    - 下载完成后显示 `REBOOT` 按钮，点击后重启进入新固件。
- OTA 模块新增：异步版本查询、下载进度回调、手动重启接口；开机不再自动下载，只在设置页查询版本。
- CDC 的 `OTA`/`u` 命令保留原有“检查+下载+自动重启”行为。
- 分区方案仍为 `TWO_OTA_LARGE`；从 v16 升级仍需先全量烧录一次。

## Windows 端

- 托盘菜单新增 `WiFi同步`：读取当前 Windows 连接的 Wi-Fi 名称和密码，经 CDC 口写入设备 NVS 配置，不回显密码。
- `SensorAutoRotate.exe` 已重新打包，包含 pyserial 与 `serial.tools.list_ports`。

## 校验

- `hid_sensor_183.bin` SHA256: `D1E95B797CA4993CBCCF7E67B1D4E1F3F1260A5B7F855E27E84A499AE0899377`
- `hid_sensor_183_v17.1.0_full_flash.zip` SHA256: `6892B51709EF5A33D487F57D0928BF11834B24B4A35217A3E1BBA63E1DB6F516`
- `SensorAutoRotate.exe` SHA256: `3488930D93344103474ACC976C6BE81F84DCA24A2179B6ED42C9837561EA5F62`
