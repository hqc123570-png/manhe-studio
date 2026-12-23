# 漫核 MANHE Studio

**Android AI 漫剧创作与多轨剪辑工作台。**

当前版本：**v3.5.0** · versionCode **10** · 包名 `com.manhe.studio`

## 下载

- **[下载 v3.5.0 可安装 APK](https://aka.doubaocdn.com/s/Y0RIAD1KaC)** · 855,182,577 字节（约 815.54 MiB）
- **[下载 Android v3.5.0 源码快照](https://aka.doubaocdn.com/s/wz21B8fcbn)** · 4,693,670 字节（约 4.48 MiB）
- [版本说明](RELEASE_NOTES.md) · [源码与构建说明](android/SOURCE.md) · [APK 校验值](android/APK_SHA256.txt)

APK SHA-256：`358a988d2cf417bf5861e041981698044877681ad2dd6cb44587163ae49f0aee`

源码 SHA-256：`5d96f0a8b96b25becec610ec78ffa089c5ac6fe9ce1283d155f6a8b679dac842`

## 主要能力

- Word / TXT / Markdown 导入与文本粘贴，剧本拆解、角色和分镜规划。
- 可选 OpenAI 兼容剧本模型、Seedream 画面与 Seedance 真视频生成。
- 多轨剪辑：分割、修剪、变速、转场、字幕、花字、音效、配乐与混音。
- 进阶画面：11 类本地特效、关键帧、蒙版、色度抠像、画中画、画布与比例。
- 麦克风录音、拍摄入口、媒体导入和 Android 系统权限中心。
- Kokoro / MeloTTS / ZipVoice 离线语音接口，可调整 CPU 线程与 ZipVoice 推理步数。
- 540p / 720p / 1080p，24 / 30 fps，多档码率导出。

## 安装与使用

1. 下载 APK 并安装；系统如提示“允许安装未知应用”，只授权你信任的文件管理器或浏览器。
2. 上传剧本，选择画风并开始生成。
3. 在「模型与音色设置」中按需填写自己的模型 API Key。不要把真实 Key 提交到本仓库。
4. 在「剪辑」中打开独立工作台，或从已生成工程进入多轨编辑。

最低 Android 7.0（API 24）；包含 `arm64-v8a` 和 `armeabi-v7a` 原生库。大体积主要来自真实离线模型资源，不是垃圾字节填充。

## 模型与本地计算边界

本地高档位会增加真实 CPU 推理负载、ZipVoice 推理步数和镜头规划强度，但不等于本地视频扩散模型。没有可用 Seedance 真视频时，不应把静态分镜当作连续漫剧成片。

源码快照不包含模型权重、签名密钥、个人 API Key 或构建缓存。完整模型资源可从发布 APK 的 `assets/offline/` 提取；原生库位于 APK 的 `lib/`。

## 验证范围

发布包已通过 Java / D8 编译、ZIP CRC、8 个原生库检查、页对齐和 APK v2/v3 签名验证；浏览器端已抽查分类剪辑、参数保存和 720×1280 特效导出。真实 Ark 生成质量及 Android 真机权限流程仍应在目标设备上复核。

## License

MIT © 2026 MANHE Studio contributors
