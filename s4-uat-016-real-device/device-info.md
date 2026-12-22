# 设备与微信版本信息

## iOS

| 项 | 值 |
|---|---|
| 机型 | iPhone 17 Pro Max |
| 系统版本 | iOS 27.2.1 |
| 微信版本 | 8.0.81（真机 `com.tencent.xin` 实测，`pymobiledevice3 apps list` 读 CFBundleShortVersionString=8.0.81 / CFBundleVersion=8.0.81.35） |
| 文字大小档位 | 微信「我 → 设置 → 通用 → 字体大小」最大档 |
| fontSizeSetting 实测 | 25.5px（倍率 1.5 = 25.5 ÷ 17） |
| 截图分辨率 | 1320×2868（3×） |
| 采集方式 | 微信开发者工具预览码真机运行 + `pymobiledevice3 developer dvt screenshot`（DVT 真实屏幕捕获） |

## Android

| 项 | 值 |
|---|---|
| 机型 | HONOR 400（荣耀400，型号 DNN-AN00） |
| 系统版本 | Android 17（SDK 37） |
| 微信版本 | 8.0.77 |
| 文字大小档位 | 微信「我 → 设置 → 通用 → 字体大小」最大档 |
| fontSizeSetting 实测 | 26px（倍率 1.625 = 26 ÷ 16） |
| 系统 font_scale 实测 | 0.85（`adb shell settings get system font_scale`；小程序字号由微信 fontSizeSetting 决定，与系统 font_scale 独立） |
| 截图分辨率 | 1264×2736（560dpi） |
| 采集方式 | 微信开发者工具预览码真机运行 + `adb exec-out screencap -p`（真实屏幕捕获） |

## 采集口径

- 最大字号以小程序 `wx.getAppBaseInfo().fontSizeSetting` 实测值为准（iOS 25.5px / Android 26px），
  分别对应平台官方最大档，倍率 iOS 1.5、Android 1.625。
- 页间导航用小程序内置「检查采集导航」，采集后导航触发点透明隐藏，成片不含脚手架元素。
- 截图命名：`pages/<页名>.<android|ios>.max.png`，页名取 12 个页面路径末段。
