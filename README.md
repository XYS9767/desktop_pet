# 白龙桌宠增强版 1.8.0

Windows 桌宠。内置白龙会看向桌面光标，点击不同部位会播放不同动作。键盘跟随可以在「桌宠设置」的行为选项里开关。

## 使用

- **眼神跟随**。移动鼠标时，能识别出双眼的角色画面会朝光标方向移动虹膜。原素材中的眨眼和遮挡沿用原画面。
- **点击反应**。单击头部会贴贴，点两侧翅膀会播放幼龙吐息，点身体会比心。拖动和双击继续沿用原来的操作。
- **逐键跟随**。白龙待机或处于后台工作状态时，按下哪个字母，对应的 QWERTY 键帽就会亮起。按住时保持，松开后回正。空格使用长键帽，数字、修饰键和功能键用临时键名显示。组合键可同时点亮。
- **打字节奏**。手部敲击由按键事件触发。长按产生的系统自动重复会合并为一次按住。开启跟随后，原有的自动敲笔记本工作画面也改为等待你的输入。
- 按键标识仅在内存中用于即时绘制，松开后的短暂余亮用于显示快速轻点。程序不保存输入文本或按键历史。

## 从源码运行

需要 Windows x64、Python 3.12，以及本项目的固定版本依赖。源码包含轻量角色素材，放在 `outputs/白龙桌宠素材`。声音、字体、素材授权声明在 `app` 和 `NOTICE.md` 中。

在 PowerShell 中进入此文件夹，再运行以下命令。两条环境变量设置将开发运行的数据隔离到临时目录，避免与已安装版本共用状态。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-enhanced.txt
$env:BAILONG_ISOLATED = '1'
$env:LOCALAPPDATA = Join-Path ([IO.Path]::GetTempPath()) ('bailong-dev-' + [guid]::NewGuid())
.\.venv\Scripts\python.exe app\enhanced.py
```

## 构建和验收

用独立、尚未存在的构建目录，提供之前已安装的 1.7.1 版本目录作为经校验的资源基线。路径应指向包含 `BailongEnhanced.exe` 和 `payload-manifest.json` 的文件夹。

```powershell
.\.venv\Scripts\python.exe build_typing_local.py --base 'C:\path\to\1.7.1-version' --output '.\build-1.8.0'
```

脚本构建冻结程序，补齐基线资源，检查载荷哈希，并在隔离目录做启动测试。程序输出位于 `build-1.8.0/dist/BailongEnhanced`。

光标跟随与眼部定位位于 `app/gaze.py`。键盘及交互主要代码位于 `app/typing_follow.py`、`app/desktop.py` 和 `app/desktop_settings.py`。授权和上游信息见 [NOTICE.md](NOTICE.md)。原工程自带的维护记录和备份版构建入口保留供追溯。
