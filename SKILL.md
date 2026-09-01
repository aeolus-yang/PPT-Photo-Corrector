---
name: ppt-photo-corrector
description: Correct perspective distortion and horizontal projector or rolling-shutter flicker in photographed presentation slides. Use when a user wants side-angle PPT, projector-screen, whiteboard-like slide photos rectified into readable front views; do not use for general photo retouching.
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
