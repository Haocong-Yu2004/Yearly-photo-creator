# Yearly Photo · 年度摄影拼图

Windows 11 本地桌面软件。导入 JPG / PNG 后，自动生成无缝错落的年度照片墙，并在中央叠加可编辑的立体年份。界面与全部原图处理均在本机完成，照片不会上传。

设计与需求依据见 [`Yearly Photo - 最终目标与实现方案.md`](./Yearly%20Photo%20-%20最终目标与实现方案.md)，实现契约见 [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md)。

## 直接使用

1. 解压 `dist/YearlyPhoto-Windows-x64.zip`。
2. 双击 `YearlyPhoto/YearlyPhoto.exe`。
3. 选择照片、导入整个文件夹，或点“载入 61 张示例”直接体验。
4. 调整年份样式、排版、裁剪或焦点，随后导出 JPG / PNG。

系统要求：Windows 10/11 x64，Microsoft Edge WebView2 Runtime。Windows 11 通常已自带；缺失时软件会给出官方安装地址。打包版本无需安装 Python、Node.js 或开发依赖。

## 已实现功能

- **编年工作台界面**：左侧深墨色胶片库按上墙顺序浏览照片；中央制图工作台专注预览；右侧按“01 构图 → 02 年份 → 03 成品”切换上下文面板。支持 `Alt+1 / 2 / 3` 直达，选中照片后在左侧就地锁定、裁剪、替换或移除，收起右侧面板后仍可从图标栏直接回到任一阶段。顶栏工程名旁提供铅笔按钮，也可从工程菜单重命名，名称会同步到工作台、工程保存和默认导出文件名。
- **导入与图库**：多选 JPG / JPEG / PNG、递归导入文件夹、拖放、坏图隔离、内容指纹重复检测、EXIF 方向校正、透明 PNG、中文路径。
- **自动排版**：错落竖向拼贴与等高行；上、中、下分区；使用真实年份蒙版主动避让；覆盖模式保留整面背景。冷暖渐变、反向、相似色聚类、明暗、时间与随机排序。
- **不断优化的色彩顺序**：从 320 px 分析图提取 Lab、冷暖、亮度、饱和度和代表色，不修改原图色彩。
- **年份外观**：八套预设“经典立体、简约渐变、极简纯白、圆润柔光、空心描边、香槟金属、复古印刷、电子时钟”。支持六种字形、渐变/纯色/空心、独立色标、角度、描边、字距、笔画分量、透明度、斜面、光泽、投影、外发光和逐位着色，并可保存“我的样式”。
- **编辑体验**：拖动交换、锁定、移除、裁剪缩放与焦点拖动、年份直接拖动与吸附、三套候选方案、试用样式时 Esc 取消、连续拖动合并为一次撤销、完整撤销重做。
- **工程文件**：`.yphoto` 保存布局、裁剪、焦点、锁定、样式快照与导出设置；原图移动后可重新定位；独立自动恢复副本。
- **高质量导出**：始终从原图重新采样合成，支持 JPG、PNG、2K/4K/6K/8K、40–100 质量、可选体积上限、完整海报/纯照片墙/透明年份层；后台任务显示进度并可取消，临时文件原子写入，不覆盖输入原图。
- **本地与安全**：pywebview + Edge WebView2 桌面窗口；资源服务只监听 `127.0.0.1` 的随机端口，以随机会话令牌和照片编号读取已授权文件，不接受客户端路径。

## 从源码运行

本机测试使用的 Python 为 3.10，Node.js 为 v24。系统若同时存在 Microsoft Store 的 `python` 占位程序，建议直接写完整解释器路径。

```powershell
# 依赖：pillow numpy opencv-python scipy pywebview，以及开发用 pytest pyinstaller
& 'C:\Program Files\Python310\python.exe' -m pip install -r requirements.txt

# 首次或前端源码变化后构建界面
Set-Location frontend
npm ci
npm run build
Set-Location ..

# 启动桌面软件
& 'C:\Program Files\Python310\python.exe' desktop.py
```

单独调试界面：

```powershell
Set-Location frontend
npm run dev
# 浏览器打开 http://127.0.0.1:5173/
# 空状态：http://127.0.0.1:5173/?empty=1
```

浏览器中无 pywebview 时进入离线演示模式，可执行除原生文件对话框和打开文件夹外的交互与实际下载导出。

## 验证

```powershell
# Python：导入、排版、年份渲染、合成、桥接、工程与导出
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
& 'C:\Program Files\Python310\python.exe' -m pytest tests -q

# 前端类型检查与生产构建
Set-Location frontend
npm run build

# 浏览器交互：需先启动 npm run dev
node scripts/interaction-check.mjs
```

当前结果：Python `85 passed`；前端 `vue-tsc` 与 Vite 构建通过；浏览器交互脚本 `15` 项全部通过；1440×900 与 1024×768 视口无横向溢出；真实 pywebview 窗口与 PyInstaller 便携包均已在本机启动验证。

## 打包

```powershell
.\build.ps1
```

脚本依次运行后端测试、前端构建、PyInstaller 目录式收集，并生成 `dist/YearlyPhoto/YearlyPhoto.exe` 与 `dist/YearlyPhoto-Windows-x64.zip`。仅重新打包时可加 `-SkipTests`。

## 目录

| 路径 | 内容 |
|---|---|
| `desktop.py`、`yearly_photo/desktop.py` | 桌面入口、WebView2 检查、窗口与关闭保护 |
| `yearly_photo/api.py` | pywebview 桥：导入、排版、工程、样式、导出任务 |
| `yearly_photo/server.py` | 本地静态资源与受限照片资源服务 |
| `yearly_photo/engine/photo_library.py` | 图片导入、缓存、色彩分析 |
| `yearly_photo/engine/layout.py` | 拼贴、避让、等高行与色彩排序 |
| `yearly_photo/engine/year_art.py` | 年份轮廓、距离场材质、光影 |
| `yearly_photo/engine/compose.py` | 原图合成、分块内存控制与编码 |
| `yearly_photo/demo_gallery.py` | 无外部素材时的原创程序化备用示例 |
| `frontend/src/` | Vue 工作台、Canvas 渲染、历史记录与浏览器演示桥 |
| `resources/fonts/` | 可分发字体及各自 OFL 许可 |
| `tests/` | 85 项后端与桥接测试 |
| `frontend/screenshots/` | 界面验收截图 |

## 数据位置

正常运行时的缓存、自动恢复、样式与日志保存在 `%LOCALAPPDATA%\YearlyPhoto`。缓存只保存缩略图、分析图和派生元数据。退出软件后不会运行后台服务。

## 已知边界与发布提示

- 六种自有字形针对数字 `0–9` 设计；当前年份输入限定四位数字，符合年度海报用途。
- “主动避让”会按真实数字蒙版分配可见区域。极端宽高比或大量全景照片仍可能带来较高裁剪，界面会展示候选方案供比较。
- 首版不含 RAW / HEIC、云同步、账号、主体识别、AI 自动修图与摄影统计。
- 导出 8K 对内存与时间要求更高。实际耗时取决于原图数量、像素总量、画质与磁盘。
- **演示照片授权**：前端 `public/demo` 与便携包演示资源来自制作阶段下载的 Lorem Picsum（图库来源为 Unsplash）固定种子照片，用于开发、排版验证与离线演示。当前未保存逐图摄影师及原始链接；若计划公开、商业分发或大范围传播便携包，请在发布前核对每张图的 Unsplash 授权与署名要求，或替换为自制 / 明确授权的演示照片。`yearly_photo/demo_gallery.py` 保留了原创程序化图库作为可替换的备用生成器。
- **字体**：Archivo Black、Fredoka、Playfair Display、Alfa Slab One 均采用 SIL Open Font License，许可文件随 `resources/fonts` 分发。

## 浏览器演示与原生差异

- 原生模式调用 Python 引擎完成导入、排版、工程读写与原图导出；浏览器演示用 TypeScript 引擎近似复现，用于界面与交互验收。
- 预览 Canvas 与 Python 导出使用同一工程快照、同一布局坐标和同一套样式字段；两者分别用 Canvas 与 NumPy/OpenCV 实现材质，高分屏精细观感以最终导出为准。
- 原生文件对话框、`.yphoto` 真实文件、重新定位和后台取消任务由 Python 桥提供，浏览器演示不能打开系统文件夹。
