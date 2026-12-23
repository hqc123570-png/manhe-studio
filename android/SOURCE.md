# Android 源码快照

[下载 manhe-android-v3.5-source.zip](https://aka.doubaocdn.com/s/wz21B8fcbn)

- 文件数：36
- 大小：4,693,670 字节
- SHA-256：`5d96f0a8b96b25becec610ec78ffa089c5ac6fe9ce1283d155f6a8b679dac842`

压缩包根目录为 `manhe-android/`，包含 AndroidManifest、Java 原生代码、前端 JavaScript/CSS/HTML、应用图标、配乐与音效，以及 `README.md`、`BUILDING.md`、`THIRD_PARTY.md`。

为避免污染 Git 历史，不包含以下本地材料：

- `keystore.jks` 与任何签名密码
- API Key、测试服务和构建缓存
- APK 二进制
- `assets/offline/` 中的模型权重与参考音频

完整 APK 的 `assets/offline/` 与 `lib/` 可用于恢复模型和原生库。自行构建必须使用自己的签名密钥；与发布包签名不同的 APK 可能需要卸载旧版后才能安装。
