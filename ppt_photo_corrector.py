#!/usr/bin/env python3
"""Batch-correct photographed presentation slides.

The program detects the projected slide, rectifies its perspective, and removes
horizontal rolling-shutter/projector banding without blurring the slide text.
HEIC input is supported through pillow-heif or ImageMagick when available.
"""

from __future__ import annotations

import argparse
import itertools
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp", ".heic", ".heif"}


def read_image(path: Path) -> np.ndarray:
    """Read an image as BGR, including HEIC on macOS/Homebrew setups."""
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is not None:
        return image

    if path.suffix.lower() in {".heic", ".heif"}:
        try:
            import pillow_heif  # type: ignore
            from PIL import Image

            pillow_heif.register_heif_opener()
            rgb = np.asarray(Image.open(path).convert("RGB"))
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        except (ImportError, OSError):
            pass

        magick = shutil.which("magick")
        if magick:
            with tempfile.TemporaryDirectory(prefix="ppt_correct_") as directory:
                decoded = Path(directory) / "decoded.png"
                command = [magick, str(path), "-auto-orient", str(decoded)]
                subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                image = cv2.imread(str(decoded), cv2.IMREAD_COLOR)
                if image is not None:
                    return image

        raise RuntimeError(
            f"无法解码 HEIC：{path.name}。请安装 ImageMagick（brew install imagemagick）"
            "或 pillow-heif（pip install pillow-heif）。"
        )

    raise RuntimeError(f"OpenCV 无法读取：{path}")


def order_corners(points: np.ndarray) -> np.ndarray:
    """Return corners in top-left, top-right, bottom-right, bottom-left order."""
    points = np.asarray(points, dtype=np.float32).reshape(4, 2)
    center = points.mean(axis=0)
    angles = np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0])
    ordered = points[np.argsort(angles)]
    # The angle order starts near top-left in ordinary image coordinates, but
    # rotate explicitly to make this robust for strong perspective.
    start = np.argmin(ordered[:, 0] + ordered[:, 1])
    ordered = np.roll(ordered, -start, axis=0)
    if ordered[1, 0] < ordered[-1, 0]:
        ordered = ordered[[0, 3, 2, 1]]
    return ordered.astype(np.float32)


def quad_ratio(points: np.ndarray) -> float:
    tl, tr, br, bl = order_corners(points)
    width = (np.linalg.norm(tr - tl) + np.linalg.norm(br - bl)) / 2
    height = (np.linalg.norm(bl - tl) + np.linalg.norm(br - tr)) / 2
    return float(width / max(height, 1.0))


def best_quad_from_hull(hull: np.ndarray) -> np.ndarray | None:
    """Pick a large plausible four-point polygon from a convex hull."""
    perimeter = cv2.arcLength(hull, True)
    candidates: list[np.ndarray] = []
    for epsilon in (0.008, 0.012, 0.016, 0.022, 0.03, 0.045):
        polygon = cv2.approxPolyDP(hull, epsilon * perimeter, True).reshape(-1, 2)
        if len(polygon) == 4:
            candidates.append(polygon)
        elif 4 < len(polygon) <= 8:
            for indices in itertools.combinations(range(len(polygon)), 4):
                quad = polygon[list(indices)]
                if cv2.isContourConvex(quad.reshape(-1, 1, 2).astype(np.float32)):
                    candidates.append(quad)
    if not candidates:
        return None
    return max(candidates, key=lambda q: abs(cv2.contourArea(order_corners(q))))


def detect_slide_corners(image: np.ndarray, target_ratio: float = 16 / 9) -> np.ndarray:
    """Detect the bright projected display and return corners at full resolution."""
    original_h, original_w = image.shape[:2]
    scale = min(1.0, 1800.0 / max(original_h, original_w))
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = small.shape[:2]
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    b, g, r = cv2.split(small)

    all_candidates: list[tuple[float, np.ndarray]] = []
    image_area = h * w
    for threshold in (130, 145, 160, 175):
        # Projected white usually has a blue cast. This rejects the red stage
        # and warm ceiling lights while still accepting nearly neutral slides.
        bright = hsv[:, :, 2] > threshold
        cool_or_neutral = (b.astype(np.float32) > r * 0.92) | (hsv[:, :, 1] < 38)
        mask = (bright & cool_or_neutral).astype(np.uint8) * 255
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (41, 21))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:3]:
            area_fraction = cv2.contourArea(contour) / image_area
            if area_fraction < 0.12:
                continue
            hull = cv2.convexHull(contour)
            quad = best_quad_from_hull(hull)
            if quad is None:
                continue
            quad = order_corners(quad)
            area = abs(cv2.contourArea(quad)) / image_area
            ratio = quad_ratio(quad)
            plausibility = np.exp(-0.45 * abs(np.log(max(ratio, 0.1) / target_ratio)))
            all_candidates.append((area * plausibility, quad))

    if not all_candidates:
        raise RuntimeError("未能自动检测到投影区域；请使用 --corners 手动指定四角。")

    quad = max(all_candidates, key=lambda item: item[0])[1]

    # If the bright region runs out of the left side of the photo, look for a
    # long internal left boundary. This handles adjacent LED/projector panels,
    # as in the supplied demo, where the actual PPT starts slightly in-frame.
    if min(quad[0, 0], quad[3, 0]) < 0.025 * w:
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 35, 110)
        lines = cv2.HoughLinesP(
            edges, 1, np.pi / 1800, threshold=70,
            minLineLength=int(0.28 * h), maxLineGap=int(0.09 * h),
        )
        replacements: list[tuple[float, np.ndarray]] = []
        if lines is not None:
            top_line = np.cross(np.append(quad[0], 1), np.append(quad[1], 1))
            bottom_line = np.cross(np.append(quad[3], 1), np.append(quad[2], 1))
            for x1, y1, x2, y2 in lines.reshape(-1, 4):
                dx, dy = x2 - x1, y2 - y1
                length = float(np.hypot(dx, dy))
                # A photographed screen side remains close to vertical. A tight
                # limit avoids long diagonal chart/grid lines inside the slide.
                if length == 0 or abs(dy) / length < 0.99:
                    continue
                if max(x1, x2) > 0.36 * w or min(x1, x2) < 0.035 * w:
                    continue
                side = np.cross([x1, y1, 1.0], [x2, y2, 1.0])
                tl_h = np.cross(top_line, side)
                bl_h = np.cross(bottom_line, side)
                if abs(tl_h[2]) < 1e-6 or abs(bl_h[2]) < 1e-6:
                    continue
                tl = tl_h[:2] / tl_h[2]
                bl = bl_h[:2] / bl_h[2]
                candidate = order_corners(np.array([tl, quad[1], quad[2], bl]))
                mean_x = float((tl[0] + bl[0]) / (2 * w))
                # Prefer the first strong vertical boundary. Using aspect ratio
                # too strongly here can select a chart frame that happens to
                # make the crop exactly 16:9.
                # The candidate list is already restricted to long, nearly
                # vertical lines, so the leftmost one is the screen/PPT edge.
                replacements.append((mean_x, candidate))
        if replacements:
            replacement = min(replacements, key=lambda item: item[0])[1]
            quad = replacement

    quad[:, 0] = np.clip(quad[:, 0], 0, w - 1)
    quad[:, 1] = np.clip(quad[:, 1], 0, h - 1)
    return quad / scale


def rectify(image: np.ndarray, corners: np.ndarray, aspect: float | None) -> np.ndarray:
    tl, tr, br, bl = order_corners(corners)
    measured_w = max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))
    measured_h = max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))
    if aspect is None:
        width, height = int(round(measured_w)), int(round(measured_h))
    else:
        # Keep roughly the same pixel count while enforcing the known PPT ratio.
        area = max(measured_w * measured_h, 1.0)
        width = int(round(np.sqrt(area * aspect)))
        height = int(round(width / aspect))
    width, height = max(width, 320), max(height, 180)
    destination = np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])
    transform = cv2.getPerspectiveTransform(np.float32([tl, tr, br, bl]), destination)
    return cv2.warpPerspective(image, transform, (width, height), flags=cv2.INTER_CUBIC)


def suppress_horizontal_banding(image: np.ndarray, strength: float = 0.9, sigma: float = 14.0) -> np.ndarray:
    """Remove a horizontally banded RGB field while preserving local text edges."""
    if strength <= 0:
        return image.copy()
    data = image.astype(np.float32)
    _, w = data.shape[:2]

    # First blur only along x. Text and narrow objects disappear from this
    # estimate, while projector scan bands (which extend horizontally) remain.
    # Keeping an x-dependent field also handles different phases/amplitudes in
    # adjacent LED or projector regions.
    horizontal_sigma = max(28.0, w / 75.0)
    broad_horizontal = cv2.GaussianBlur(data, (0, 1), sigmaX=horizontal_sigma, sigmaY=0)
    slow_background = cv2.GaussianBlur(broad_horizontal, (1, 0), sigmaX=0, sigmaY=sigma)
    band = broad_horizontal - slow_background

    # Robust per-channel caps keep genuine full-width rules and headers from
    # causing an excessive correction near their edges.
    for channel in range(3):
        values = band[:, :, channel]
        median = float(np.median(values))
        mad = float(np.median(np.abs(values - median))) + 1e-3
        limit = max(14.0, 8.0 * 1.4826 * mad)
        band[:, :, channel] = np.clip(values, -limit, limit)

    corrected = data - strength * band
    return np.clip(corrected, 0, 255).astype(np.uint8)


def parse_corners(value: str) -> np.ndarray:
    try:
        points = [[float(number) for number in pair.split(",")] for pair in value.split(";")]
        if len(points) != 4 or any(len(point) != 2 for point in points):
            raise ValueError
        return order_corners(np.array(points, dtype=np.float32))
    except ValueError as error:
        raise argparse.ArgumentTypeError("格式应为 x1,y1;x2,y2;x3,y3;x4,y4") from error


def draw_debug(image: np.ndarray, corners: np.ndarray) -> np.ndarray:
    result = image.copy()
    points = np.rint(order_corners(corners)).astype(np.int32)
    cv2.polylines(result, [points], True, (0, 255, 0), max(3, image.shape[1] // 900), cv2.LINE_AA)
    labels = ("TL", "TR", "BR", "BL")
    for label, point in zip(labels, points):
        cv2.circle(result, tuple(point), 10, (0, 0, 255), -1, cv2.LINE_AA)
        cv2.putText(result, label, tuple(point + (12, -12)), cv2.FONT_HERSHEY_SIMPLEX,
                    1.0, (0, 0, 255), 3, cv2.LINE_AA)
    return result


def output_name(source: Path) -> str:
    return f"{source.stem}_corrected.jpg"


def parse_aspect(value: str) -> tuple[float | None, float]:
    """Return output aspect and the ratio used to guide automatic detection."""
    if value.lower() == "auto":
        return None, 16 / 9
    try:
        left, right = value.split(":", 1)
        aspect = float(left) / float(right)
        if aspect <= 0:
            raise ValueError
        return aspect, aspect
    except (ValueError, ZeroDivisionError) as error:
        raise ValueError("宽高比应为 16:9 这样的比例，或 auto") from error


def process_image_file(
    source: Path,
    output_dir: Path,
    *,
    aspect_value: str = "16:9",
    flicker_strength: float = 1.05,
    band_sigma: float = 14.0,
    debug: bool = False,
    corners: np.ndarray | None = None,
) -> tuple[Path, Path | None, np.ndarray]:
    """Process one image and return output, optional debug path, and corners."""
    source = Path(source)
    output_dir = Path(output_dir)
    aspect, detect_ratio = parse_aspect(aspect_value)
    image = read_image(source)
    detected = corners if corners is not None else detect_slide_corners(image, detect_ratio)
    warped = rectify(image, detected, aspect)
    corrected = suppress_horizontal_banding(warped, flicker_strength, band_sigma)

    output_dir.mkdir(parents=True, exist_ok=True)
    destination = output_dir / output_name(source)
    if not cv2.imwrite(str(destination), corrected, [cv2.IMWRITE_JPEG_QUALITY, 95]):
        raise RuntimeError(f"写入失败：{destination}")

    debug_path: Path | None = None
    if debug:
        debug_path = output_dir / f"{source.stem}_corners.jpg"
        if not cv2.imwrite(str(debug_path), draw_debug(image, detected), [cv2.IMWRITE_JPEG_QUALITY, 90]):
            raise RuntimeError(f"写入失败：{debug_path}")
    return destination, debug_path, detected


def main() -> int:
    parser = argparse.ArgumentParser(description="批量矫正侧拍 PPT 的透视畸变和投影频闪条纹")
    parser.add_argument("inputs", nargs="*", type=Path, help="输入图片；省略时处理当前目录全部图片")
    parser.add_argument("-o", "--output-dir", type=Path, default=Path("corrected"), help="输出目录")
    parser.add_argument("--corners", type=parse_corners, help="手动四角：左上,右上,右下,左下（原图像素）")
    parser.add_argument("--aspect", default="16:9", help="输出宽高比，如 16:9；使用 auto 则按检测结果")
    parser.add_argument("--flicker-strength", type=float, default=1.05, help="频闪抑制强度，0~1.5；0 表示关闭")
    parser.add_argument("--band-sigma", type=float, default=14.0, help="条纹基线尺度，通常 8~25")
    parser.add_argument("--debug", action="store_true", help="保存检测四角标注图")
    args = parser.parse_args()

    try:
        parse_aspect(args.aspect)
    except ValueError as error:
        parser.error(str(error))

    inputs = args.inputs
    if not inputs:
        inputs = sorted(
            path for path in Path.cwd().iterdir()
            if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES and "_corrected" not in path.stem
        )
    if not inputs:
        parser.error("当前目录没有找到支持的图片")

    failures = 0
    for source in inputs:
        try:
            destination, _, corners = process_image_file(
                source,
                args.output_dir,
                aspect_value=args.aspect,
                flicker_strength=args.flicker_strength,
                band_sigma=args.band_sigma,
                debug=args.debug,
                corners=args.corners,
            )
            coords = "; ".join(f"({x:.0f},{y:.0f})" for x, y in order_corners(corners))
            print(f"OK  {source.name} -> {destination}  corners: {coords}")
        except Exception as error:  # Continue processing the remaining batch.
            failures += 1
            print(f"ERR {source}: {error}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
