"""Review and export a photographed meeting slide using the upstream corner detector."""
import argparse
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from ppt_photo_corrector import detect_slide_corners, parse_corners


def process_image(source, aspect, corners, preview=False):
    with Image.open(source) as original:
        src = ImageOps.exif_transpose(original)
        if src.mode != "RGB":
            raise ValueError("Use an RGB original or a color-managed RGB copy.")
        profile = src.info.get("icc_profile")
        pixels = np.asarray(src)
    a, b = map(int, aspect.split(":"))
    q = corners
    if q is None:
        q = detect_slide_corners(cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR), a / b)
    q = np.array(q, dtype=np.float32)
    if not np.isfinite(q).all() or np.any(q < 0) or np.any(q > [src.width - 1, src.height - 1]):
        raise ValueError("A corner is outside the photo. Inspect the visible page edges.")
    if not cv2.isContourConvex(q) or cv2.contourArea(q, oriented=True) < 16:
        raise ValueError("The corners must form a clockwise, non-degenerate slide quadrilateral.")
    print("Corners TL, TR, BR, BL:", q.tolist())
    if preview:
        marked = pixels.copy()
        thickness = max(2, round(max(src.size) / 900))
        cv2.polylines(marked, [np.rint(q).astype(np.int32)], True, (255, 55, 0), thickness)
        result = Image.fromarray(marked)
    else:
        top, right, bottom, left = np.linalg.norm(q - np.roll(q, -1, axis=0), axis=1)
        scale = math.ceil(max(top / a, bottom / a, left / b, right / b))
        w, h = a * scale, b * scale
        dest = np.float32([[0, 0], [w-1, 0], [w-1, h-1], [0, h-1]])
        matrix = cv2.getPerspectiveTransform(q, dest)
        result = Image.fromarray(cv2.warpPerspective(pixels, matrix, (w, h), flags=cv2.INTER_CUBIC))
    return result, profile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preview", "export", "pdf"))
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--aspect", choices=("16:9", "4:3"), default="16:9")
    parser.add_argument("--corners", type=parse_corners, help="TL;TR;BR;BL in oriented original pixels")
    parser.add_argument("--rectify", action="store_true", help="Rectify original photos directly into a lossless PDF")
    args = parser.parse_args()
    if args.action == "pdf":
        from slide_pdf import export_pdf
        if args.output.suffix.lower() != ".pdf" or args.output.exists():
            parser.error("Choose a new PDF output path.")
        if args.corners is not None and (not args.rectify or args.source.is_dir()):
            parser.error("--corners requires a single source image and --rectify.")
        transform = None
        if args.rectify:
            def transform(path):
                return process_image(path, args.aspect, args.corners)
        try:
            export_pdf(args.source, args.output, transform)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        return
    if args.rectify:
        parser.error("--rectify is for PDF output.")
    suffix = args.output.suffix.lower()
    formats = {
        ".png": ("PNG", {}),
        ".jpg": ("JPEG", dict(quality=89, subsampling=0, optimize=True, progressive=True)),
        ".jpeg": ("JPEG", dict(quality=89, subsampling=0, optimize=True, progressive=True)),
        ".avif": ("AVIF", dict(quality=68, speed=7, subsampling="4:4:4", max_threads=3)),
        ".webp": ("WEBP", dict(lossless=True, method=4)),
    }
    if suffix not in formats or args.output.exists():
        parser.error("Choose a new PNG, JPEG, AVIF or WebP output path.")
    codec, options = formats[suffix]
    Image.init()
    if codec not in Image.SAVE:
        parser.error(f"This Pillow installation cannot write {codec}.")
    result, profile = process_image(args.source, args.aspect, args.corners, args.action == "preview")
    with args.output.open("xb") as stream:
        result.save(stream, format=codec, icc_profile=profile, **options)
    print(args.output, result.size)


if __name__ == "__main__":
    main()
