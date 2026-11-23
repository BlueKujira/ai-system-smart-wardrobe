import warnings
from pathlib import Path
import numpy as np
from PIL import Image, UnidentifiedImageError
from app.schemas import InvalidInputError

MAX_FILE_BYTES = 5 * 1024 * 1024

def validate_image_file(path):
    path = Path(path)
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            raise InvalidInputError("Изображение не найдено или превышает 5 МБ")
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as image:
                if image.format not in ("JPEG", "PNG") or image.width * image.height > 20_000_000:
                    raise InvalidInputError("Нужен JPEG/PNG до 20 мегапикселей")
                image.verify()
    except InvalidInputError:
        raise
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as exc:
        raise InvalidInputError("Не удалось прочитать JPEG/PNG") from exc
    return path

def load_and_preprocess(image_path, image_size):
    path = validate_image_file(image_path)
    try:
        with Image.open(path) as image:
            image = image.convert("RGB").resize((image_size, image_size))
            arr = np.asarray(image, dtype=np.float32) / 255.0
        return arr.reshape(1, image_size, image_size, 3)
    except (OSError, ValueError) as exc:
        raise InvalidInputError("Ошибка обработки изображения") from exc
