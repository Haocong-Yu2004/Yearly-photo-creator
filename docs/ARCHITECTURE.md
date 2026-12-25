# Yearly Photo 实现契约

## 目录

- `desktop.py`：pywebview 启动入口、文件对话框与后台任务。
- `yearly_photo/server.py`：仅监听 `127.0.0.1` 的静态与受限资源服务。
- `yearly_photo/api.py`：暴露给 WebView 的 `Api` 门面。
- `yearly_photo/engine/photo_library.py`：导入、方向校正、去重、缩略图、Lab 特征。
- `yearly_photo/engine/layout.py`：无缝分区排版与色彩排序。
- `yearly_photo/engine/year_art.py`：年份矢量形状、蒙版和材质渲染。
- `yearly_photo/engine/compose.py`：按工程快照从原图合成海报。
- `frontend/src/`：Vue 3 + TypeScript 界面与 Canvas 交互预览。
- `tests/`：Python 单元与端到端测试。

## 核心数据

所有坐标与尺寸按画布归一化到 `[0, 1]`。

```json
{
  "version": 1,
  "name": "2026 年度摄影",
  "canvas": {"width": 4096, "height": 4096, "aspect": "1:1"},
  "year": {
    "text": "2026", "x": 0.5, "y": 0.5, "width": 0.84, "height": 0.22,
    "styleId": "classic", "opacity": 1.0,
    "style": {"id": "classic", "glyph": "square", "fill": "gradient", "colors": ["#7894ad", "#c8b69f", "#e8c69e", "#fbe7d0"], "angle": 0, "opacity": 1.0, "stroke": 0, "tracking": 0, "weight": 1, "shadow": 1, "bevel": 1, "glow": 0}
  },
  "layout": {"mode": "mosaic", "avoidYear": true, "colorOrder": "warm-cool", "reverse": false, "seed": 2026},
  "photos": [{"id": "p_x", "name": "a.jpg", "path": "F:/...", "width": 4000, "height": 3000, "thumbUrl": "/res/...", "previewUrl": "/res/...", "warmth": -0.4, "brightness": 0.5, "saturation": 0.6, "aspect": 1.333, "palette": ["#..."], "isDuplicate": false}],
  "placements": [{"photoId": "p_x", "x": 0.0, "y": 0.0, "w": 0.12, "h": 0.24, "zone": "top", "locked": false, "crop": {"zoom": 1.0, "x": 0.5, "y": 0.5}, "visible": 0.84}],
  "export": {"format": "jpg", "quality": 95, "layer": "full"}
}
```

`crop` 中 `zoom >= 1`，`x/y` 是原图焦点在 `[0,1]` 内的位置；渲染时以该焦点为中心等比放大并裁切。`placements` 的绘制顺序即数组顺序，照片不得拉伸。

## 引擎接口

`photo_library.PhotoLibrary(cache_dir)`：

- `import_paths(paths: list[str]) -> {"photos": list[dict], "rejected": [{"path", "name", "reason"}], "duplicates": [{"id", "duplicateOf"}]}`
- 每个记录有 `id,name,path,width,height,aspect,warmth,brightness,saturation,lab,palette,capturedAt,hasAlpha`。
- 原图路径只读；缩略图写缓存，长边 192；预览长边 1280，按 ID 命名 `.jpg` 或 `.png`。
- 对 EXIF 方向、透明 PNG、坏图、中文路径、重复文件做稳健处理。

`layout.arrange(photos, canvas, year, options) -> {"placements": [...], "metrics": {...}}`：

- `photos` 至少含 `id,aspect,warmth,brightness,saturation`。
- `options = {"mode":"mosaic"|"rows","avoidYear":bool,"colorOrder":"warm-cool"|"cluster"|"brightness"|"time"|"random"|"manual","reverse":bool,"seed":int,"variant":0}`。
- `mosaic` 生成上下独立错落列并处理中央年份带；`rows` 横向等高行。
- `avoidYear=true` 时根据实际年份蒙版或可注入的 `mask_probe(x,y)` 计算可见面积；没有探针时用保守的按字形笔画估计。
- 每个有效照片至少使用一次；输出无缝、坐标严格覆盖 `[0,1]`，不越界。

`year_art.render_year_layer(width, height, year, *, quality="preview") -> RGBA PIL.Image`：

- `year` 遵循上面的结构，字体资源位于 `resources/fonts`。
- 支持 `glyph = square|rounded|sans|serif|slab|seven`，`fill = gradient|solid`，描边、透明度、渐变、斜面、投影与辉光。

`compose.render_poster(snapshot, output_size=None, layer="full", quality=95) -> bytes`：

- `layer = full|wall|year`；`full` 输出完整海报，`wall` 输出纯照片墙，`year` 输出透明年份。
- 始终从原图重新采样，sRGB，JPG 或 PNG。

## pywebview 桥

`window.pywebview.api` 暴露异步或同步方法：

- `bootstrap() -> {session, origin, presets, recentStyles, customStyles, styleUsage, project, appVersion}`；`recentStyles` 为样式编号列表，`project` 可为自动恢复副本。
- `pick_photos() / pick_folder() -> ImportResult`，每条照片附 `thumbUrl/previewUrl`。
- `load_demo(count=61) -> ImportResult`。
- `arrange(snapshot, variant=0) -> LayoutResult`。
- `save_project(snapshot, path=None) -> {path, savedAt}`；`open_project(path=None) -> {project}`。
- `save_style(style) -> list[YearStyle]`；`get_styles() -> {presets, custom}`。
- `autosave(snapshot) -> {ok, savedAt}`；`remember_style(styleId) -> {ok}`。
- `start_export(snapshot, options, path=None) -> {jobId}`；`export_status(jobId)`；`cancel_export(jobId)`。
- `pick_export_path(format) -> {path}`；`open_folder(path)`。
- `relocate_project(project) -> {project}`。

前端通过 `/res/<session>/<photoId>/<kind>?token=...` 读取图片；`kind = thumb|preview`。服务不得接受任意路径参数。
