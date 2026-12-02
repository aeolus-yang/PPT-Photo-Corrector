"""Lossless PDF export for existing JPEGs and rectified slide pixels."""
from io import BytesIO
import zlib
from pathlib import Path

from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject, StreamObject


# Map a JPEG's EXIF orientation onto a PDF unit square (origin at bottom left).
ORIENTATIONS = {
    1: (1, 0, 0, 1, 0, 0), 2: (-1, 0, 0, 1, 1, 0),
    3: (-1, 0, 0, -1, 1, 1), 4: (1, 0, 0, -1, 0, 1),
    5: (0, -1, -1, 0, 1, 1), 6: (0, -1, 1, 0, 0, 1),
    7: (0, 1, 1, 0, 0, 0), 8: (0, 1, -1, 0, 1, 0),
}


def jpeg_page(path):
    data = path.read_bytes()
    with Image.open(BytesIO(data)) as image:
        if image.format != "JPEG" or image.mode not in ("RGB", "L") or image.bits != 8:
            raise ValueError(f"{path.name}: expected an 8-bit RGB or grayscale JPEG")
        image.load()
        return (image.size, image.mode, image.info.get("icc_profile"),
                image.getexif().get(274, 1), "/DCTDecode", data)


def export_pdf(source, output, rectify=None):
    suffixes = {".jpg", ".jpeg", ".png"} if rectify else {".jpg", ".jpeg"}
    if source.is_dir():
        inputs = sorted((p for p in source.iterdir() if p.is_file() and p.suffix.lower() in suffixes),
                        key=lambda p: (p.name.casefold(), p.name))
    else:
        inputs = [source]
    if not inputs:
        raise ValueError(f"No supported images in {source}")
    writer = PdfWriter()
    profiles = {}
    name = NameObject

    def stream(data, attrs):
        obj = StreamObject()
        obj.set_data(data)
        obj.update({name(k): v for k, v in attrs.items()})
        return writer._add_object(obj)

    for path in inputs:
        if rectify:
            image, profile = rectify(path)
            size, mode, orientation, codec = image.size, image.mode, 1, "/FlateDecode"
            data = zlib.compress(image.tobytes())
        else:
            size, mode, profile, orientation, codec, data = jpeg_page(path)
        width, height = size
        device = name("/DeviceGray" if mode == "L" else "/DeviceRGB")
        space = device
        if profile:
            key = (profile, mode)
            if key not in profiles:
                profiles[key] = stream(profile, {"/N": NumberObject(1 if mode == "L" else 3),
                                                 "/Alternate": device})
            space = ArrayObject([name("/ICCBased"), profiles[key]])
        picture = stream(data, {"/Type": name("/XObject"), "/Subtype": name("/Image"),
                                "/Width": NumberObject(width), "/Height": NumberObject(height),
                                "/BitsPerComponent": NumberObject(8), "/ColorSpace": space,
                                "/Filter": name(codec)})
        if orientation not in ORIENTATIONS:
            raise ValueError(f"{path.name}: invalid EXIF orientation {orientation}")
        if orientation >= 5:
            width, height = height, width
        scale = 960 / max(width, height)
        w, h = width * scale, height * scale
        page = writer.add_blank_page(width=w, height=h)
        a, b, c, d, e, f = ORIENTATIONS[orientation]
        commands = f"q\n{a*w:.8f} {b*h:.8f} {c*w:.8f} {d*h:.8f} {e*w:.8f} {f*h:.8f} cm\n/Slide Do\nQ\n"
        page[name("/Contents")] = stream(commands.encode("ascii"), {})
        page[name("/Resources")] = DictionaryObject({name("/XObject"): DictionaryObject({name("/Slide"): picture})})
    with output.open("xb") as dest:
        try:
            writer.write(dest)
        except BaseException:
            dest.close()
            output.unlink()
            raise
    print(f"{output}: {len(inputs)} pages")
