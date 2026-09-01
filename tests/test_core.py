import unittest

import cv2
import numpy as np

from ppt_photo_corrector import order_corners, rectify, suppress_horizontal_banding


class GeometryTests(unittest.TestCase):
    def test_order_corners(self) -> None:
        shuffled = np.float32([[90, 80], [10, 10], [15, 90], [100, 20]])
        ordered = order_corners(shuffled)
        expected = np.float32([[10, 10], [100, 20], [90, 80], [15, 90]])
        np.testing.assert_allclose(ordered, expected)

    def test_rectify_enforces_aspect_ratio(self) -> None:
        image = np.full((240, 360, 3), 180, np.uint8)
        corners = np.float32([[30, 20], [330, 45], [340, 220], [15, 205]])
        result = rectify(image, corners, 16 / 9)
        self.assertAlmostEqual(result.shape[1] / result.shape[0], 16 / 9, places=2)


class BandingTests(unittest.TestCase):
    @staticmethod
    def band_metric(image: np.ndarray, sigma: float = 14.0) -> float:
        data = image.astype(np.float32)
        broad = cv2.GaussianBlur(data, (0, 1), sigmaX=max(28, image.shape[1] / 75), sigmaY=0)
        baseline = cv2.GaussianBlur(broad, (1, 0), sigmaX=0, sigmaY=sigma)
        return float(np.mean(np.abs(broad - baseline)))

    def test_suppresses_synthetic_horizontal_banding(self) -> None:
        height, width = 360, 640
        y = np.arange(height, dtype=np.float32)[:, None, None]
        base = np.full((height, width, 3), 150, np.float32)
        color_amplitude = np.array([22, 15, 10], np.float32)[None, None, :]
        banded = np.clip(base + np.sin(2 * np.pi * y / 18) * color_amplitude, 0, 255).astype(np.uint8)
        corrected = suppress_horizontal_banding(banded, strength=1.0, sigma=14)
        self.assertLess(self.band_metric(corrected), self.band_metric(banded) * 0.25)


if __name__ == "__main__":
    unittest.main()
