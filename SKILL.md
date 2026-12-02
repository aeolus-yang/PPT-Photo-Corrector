---
name: ppt-photo-corrector
description: Rectify photographed presentation slides, correct projector flicker, and export slides directly to a lossless PDF. Use for side-angle meeting photos, full-resolution slide exports, or merging corrected JPEG slides in filename order.
---

# PPT Photo Corrector

Use the bundled `ppt_photo_corrector.py` for deterministic local processing. It detects the projected slide, rectifies perspective, and estimates an x-varying horizontal RGB banding field. Processing stays local and writes new files rather than overwriting inputs.

The repository also includes `ppt_photo_corrector_gui.py` for human-operated Windows and macOS drag-and-drop use. Agents should use the CLI directly because it is deterministic and does not require GUI interaction.

## Run

Resolve the script beside this `SKILL.md` and pass explicit input paths when the user identified particular files:

```bash
python3 /absolute/path/to/this-skill/ppt_photo_corrector.py /absolute/path/to/photo.jpg --debug
```

For a user-requested folder batch, set that folder as the working directory and omit inputs. Output goes to `corrected/` unless `--output-dir` is set.

Before processing, verify that `numpy` and `cv2` import. For HEIC/HEIF, the script first tries OpenCV, then `pillow-heif`, then ImageMagick. Do not install missing software without the user's authorization when installation requires external access or changes their environment.

## Choose options

- Default to `--aspect 16:9` for ordinary modern PPT slides.
- Use `--aspect 4:3` when the source presentation is visibly 4:3.
- Use `--aspect auto` only when forcing a presentation ratio would be inappropriate.
- Keep the default flicker correction initially. Increase `--flicker-strength` toward `1.2` when bands remain; reduce it toward `0.7` if genuine horizontal rules show halos. Use `0` to perform perspective correction only.
- Adjust `--band-sigma` within roughly `8` to `25` when the band period differs substantially from the default.

## Verify and recover

For a new camera position or visual layout, use `--debug` and inspect `<stem>_corners.jpg`. The green quadrilateral should follow the four outer PPT boundaries, not chart frames or text boxes. Also inspect the corrected image for complete content, readable text, a plausible aspect ratio, and reduced bands.

If automatic corners are wrong, derive coordinates in the original image and rerun in top-left, top-right, bottom-right, bottom-left order:

```bash
python3 /absolute/path/to/this-skill/ppt_photo_corrector.py photo.jpg \
  --corners "420,600;5100,850;5250,3500;360,3650"
```

When several photos share a fixed camera position and framing, a verified manual corner set may be reused. Do not reuse it if the camera or screen boundary moved.

Report output paths and any images that failed. Mention manual corners or non-default correction settings so the result is reproducible. Do not upload, publish, or commit meeting photos unless the user explicitly requests that separate action.

## 会议屏幕保真模式

For meeting-screen photos whose text, charts, and colors must be preserved, use `meeting_slide.py` beside this file. Install Pillow alongside the upstream OpenCV and NumPy dependencies. Use an original-resolution JPEG or RGB PNG when available. Read the embedded orientation before specifying coordinates.

1. Run `python meeting_slide.py preview photo.jpg corners.png`. Compare all four sides with the slide canvas. Watch for a bezel, participant column, screen-sharing strip, or cropped footnote. For a partly off-camera slide, disclose the missing area.
2. If needed, obtain four points on the slide edges from the original oriented image. Coordinates always use original pixels in top-left, top-right, bottom-right, bottom-left order. Rerun the preview with `--corners "x1,y1;x2,y2;x3,y3;x4,y4"`. Inspect the projected edges and choose a small inward margin only when a visible bezel remains. Reuse points only for identical framing.
3. Run `python meeting_slide.py export photo.jpg result.jpg --aspect 16:9`, passing the same verified corners. Use `--aspect 4:3` when indicated by the deck. If the ratio is unknown, report the chosen assumption. The script resamples once at full source resolution, embeds the source ICC profile when present, and preserves on-slide watermarks. Inspect all four edges, circular logos, fine print, and the first and last rows.
4. Deliver only the checked slide image to its owner. Keep meeting photos, coordinates from real sessions, and derived images out of public examples.

For size-sensitive delivery, use the same verified corners and choose the output suffix. Use .jpg for office sharing (quality 89, 4:4:4), .avif for a smaller copy (quality 68, 4:4:4), and .webp for lossless compression. PNG also preserves the rectified pixels exactly. For a byte limit, measure the actual encoded file. Reopen the result and inspect red numerals and the smallest footnote at 100%. Compare against the actual supplied source size and label any separate camera original explicitly.

## 直接导出无损 PDF

已有校正 JPG 时，运行 `python meeting_slide.py pdf "成品目录" "演示文稿.pdf"`。也可传入单个 JPG。目录按文件名升序（忽略大小写）读取本层 JPG/JPEG，每图一页。JPEG 原始数据直接嵌入，按 EXIF 方向显示，保留分辨率和 ICC 色彩配置。

要从原照片直接生成 PDF，运行 `python meeting_slide.py pdf "照片目录" "演示文稿.pdf" --rectify --aspect 16:9`。此模式对目录本层的 RGB JPG/JPEG/PNG 逐张找角并校正，将校正后的 RGB 像素无损压缩到 PDF 中。先检查不同构图的四角预览，并逐页检查生成结果。单张照片可加 `--corners` 指定校正方向后的原图坐标。已经导出的 JPG 应直接合并，避免重复透视校正。
