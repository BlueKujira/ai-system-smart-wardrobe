from io import BytesIO
import warnings
from PIL import Image, ImageOps
from frontend.api_client import ApiClientError

def prepare_image(data):
    if not data or len(data) > 5*1024*1024:
        raise ApiClientError("input", "Выберите JPEG или PNG размером до 5 МБ.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as source:
                if source.format not in ("JPEG","PNG") or source.width * source.height > 20_000_000:
                    raise ValueError("Unsupported image")
                source.load()
                image = ImageOps.exif_transpose(source).convert("RGB")
                image.thumbnail((1280,1280))
                while True:
                    buf = BytesIO()
                    image.save(buf,format="JPEG",quality=85)
                    encoded = buf.getvalue()
                    if len(encoded) <= 1024*1024:
                        return encoded
                    image.thumbnail((max(1,image.width//2),max(1,image.height//2)))
    except (OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ApiClientError("input", "Не удалось прочитать фотографию. Нужен JPEG/PNG до 20 мегапикселей.") from exc
