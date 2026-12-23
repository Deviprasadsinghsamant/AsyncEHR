"""Short-lived report renderer. No credentials, files, shell or remote fetches."""

import base64
import io
import json
import sys
import warnings

from PIL import Image, ImageOps

MAX_PIXELS = 12_000_000
MAX_SIDE = 2400
MAX_TOTAL = 3_000_000


def render(data):
    pages = []
    total = 0

    def add(image):
        nonlocal total
        if image.width * image.height > MAX_PIXELS or min(image.size) < 10:
            raise ValueError("Unsupported dimensions")
        image.thumbnail((MAX_SIDE, MAX_SIDE))
        clean = Image.new("RGB", image.size, "white")
        if image.mode in ("RGBA", "LA") or "transparency" in image.info:
            rgba = image.convert("RGBA")
            clean.paste(rgba, mask=rgba.getchannel("A"))
        else:
            clean.paste(image.convert("RGB"))
        out = io.BytesIO()
        clean.save(out, format="JPEG", quality=93, subsampling=0)
        total += out.tell()
        if total > MAX_TOTAL:
            raise ValueError("Page data too large")
        pages.append(base64.b64encode(out.getvalue()).decode("ascii"))

    if data.startswith(b"%PDF-"):
        import pypdfium2 as pdf

        with pdf.PdfDocument(data) as doc:
            if not 1 <= len(doc) <= 5:
                raise ValueError("Page count")
            for i in range(len(doc)):
                page = doc[i]
                w, h = page.get_size()
                if min(w, h) < 10 or max(w, h) > 5000:
                    raise ValueError("Unsupported page size")
                bitmap = page.render(
                    scale=min(2.5, MAX_SIDE / max(w, h)), draw_annots=True
                )
                add(bitmap.to_pil())
                bitmap.close()
                page.close()
        kind = "PDF"
    else:
        Image.MAX_IMAGE_PIXELS = MAX_PIXELS
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG")) as image:
            if (
                getattr(image, "is_animated", False)
                or image.width * image.height > MAX_PIXELS
            ):
                raise ValueError("Unsupported image")
            kind = image.format
            image.verify()
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG")) as image:
            image.load()
            add(ImageOps.exif_transpose(image))
    return {"kind": kind, "pages": pages}


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (384 * 1024**2, 384 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    try:
        json.dump(render(sys.stdin.buffer.read(4 * 1024**2 + 1)), sys.stdout)
    except Exception:
        sys.exit(2)
