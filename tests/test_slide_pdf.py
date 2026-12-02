from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image
from pypdf import PdfReader

from slide_pdf import export_pdf


class SlidePdfTests(unittest.TestCase):
    def test_original_streams_order_and_orientation(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            paths = [directory / "b.JPEG", directory / "a.jpg"]
            exif = Image.Exif()
            exif[274] = 6
            for path, color in zip(paths, ["red", "blue"]):
                Image.new("RGB", (28, 14), color).save(path, exif=exif)
            output = directory / "slides.pdf"
            export_pdf(directory, output)
            pages = PdfReader(output).pages
            self.assertEqual(len(pages), 2)
            for path, page in zip(reversed(paths), pages):
                image = page["/Resources"]["/XObject"]["/Slide"]
                self.assertEqual(image._data, path.read_bytes())
                self.assertEqual(tuple(page.mediabox), (0, 0, 480, 960))
            with self.assertRaises(FileExistsError):
                export_pdf(directory, output)

    def test_corrected_pixels(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            output = directory / "slides.pdf"
            expected = Image.new("RGB", (16, 9), (12, 87, 200))
            export_pdf(directory / "original.jpg", output, lambda _: (expected, None))
            image = PdfReader(output).pages[0]["/Resources"]["/XObject"]["/Slide"]
            self.assertEqual(image["/Filter"], "/FlateDecode")
            self.assertEqual(image.get_data(), expected.tobytes())
