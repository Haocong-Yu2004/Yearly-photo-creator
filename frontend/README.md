# Yearly Photo 前端

Vue 3 + TypeScript + Vite + Canvas 2D 实现的桌面工作台。桌面端由 pywebview 加载 `dist/index.html`；纯浏览器打开时会自动启用内置 Mock 后端与离线演示照片。

## 开发与构建

```powershell
cd frontend
npm install
npm run dev
```

开发地址：`http://127.0.0.1:5173/`

- 默认进入浏览器演示工程（61 张离线示例照片）。
- `http://127.0.0.1:5173/?empty=1` 可预览空状态。
- `npm run build` 执行 `vue-tsc -b && vite build`，输出到 `dist/`，资源基址为 `./`。
- `npm run preview` 可本地预览生产构建。

## 目录

- `src/components/`：顶栏、中央工作台、左侧胶片库、右侧三阶段面板（构图/年份/成品）、画幅比例、导出回执、裁剪、候选方案、帮助与反馈。
- `src/stores/editor.ts`：工程状态、撤销重做、样式试用、候选方案、裁剪、导入、保存与导出轮询。
- `src/engine/yearRenderer.ts`：Canvas 年份矢量/字体蒙版、渐变、逐位着色、斜面、投影、发光与描边。
- `src/engine/posterRenderer.ts`：照片墙覆盖裁剪、年份叠加与选中/裁剪覆盖层。
- `src/engine/layoutEngine.ts`：Mock 后端的错落列与等高行排版。
- `src/bridge/`：优先 `window.pywebview.api` 的兼容桥，及浏览器 Mock 降级。
- `src/styles/index.css` 与 `src/styles/studio.css`：基础控件样式与“编年工作台”界面主题。
- `src/mock/`：离线示例数据、浏览器文件导入与可实际下载的 Canvas 导出任务。
- `public/demo/`：随前端构建复制的 61 张离线演示照片。
- `scripts/visual-check.mjs`、`scripts/interaction-check.mjs`：Playwright 截图与交互检查脚本（需先启动 dev server）。

## 界面组织

- 左侧胶片库固定显示照片总数、上墙进度与缩略图，顺序跟随照片在最终海报中的上墙顺序；直接拖动缩略图即可交换位置。选中后在本区域出现锁定、裁剪、替换、移除操作。
- 中央只保留海报预览、缩放、全屏与重排候选入口，不再用底部横条挤占画布高度。
- 右侧按实际编辑顺序分为 `01 构图`（画幅比例与排版）、`02 年份`（样式与外观微调）、`03 成品`（分辨率、格式、质量与图层）。快捷键 `Alt+1 / 2 / 3` 可直接切换；折叠后可通过右侧竖栏图标返回任一阶段。

## 桥接兼容

桥接层优先等待并调用 `window.pywebview.api`，方法名遵循 `docs/ARCHITECTURE.md`。字符串 JSON 返回值会被解析，照片资源会依据 `bootstrap` 返回的 `origin/session/token` 补全。不存在 pywebview 时自动使用 `MockBridge`：

- `pick_photos` / `pick_folder` 使用浏览器文件选择器。
- `load_demo` 读取本地 `public/demo` 照片。
- `save_project` / `open_project` 使用浏览器本地存储与文件选择器。
- `start_export` 从当前工程快照实际合成并触发 JPG/PNG 下载，支持进度、取消；浏览器模式不能打开系统文件夹。

## 演示照片来源

`public/demo/01.jpg` 至 `61.jpg` 在制作阶段通过 Lorem Picsum 的固定种子地址获取，例如：

```text
https://picsum.photos/seed/yearly-photo-01/640/427.jpg
```

图片由 Lorem Picsum 提供，其图库来源为 Unsplash。固定 seed 只保证本次下载得到稳定的一组本地文件，构建后完全离线，不依赖网络。它们适合作为开发、排版验证和离线演示素材；若软件要公开或商业随包分发，应在发布前核对每张图的 Unsplash 授权与署名要求，或替换为自制、明确授权的演示照片。当前下载清单没有保存逐图摄影师与原始 Unsplash 链接，无法据此完成逐张署名。
