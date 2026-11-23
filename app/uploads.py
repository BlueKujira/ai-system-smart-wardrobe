import base64
import binascii
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field
from app.schemas import InvalidInputError

class ImageUpload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image_base64: str = Field(min_length=4, max_length=1_500_000)

class ImageReceipt(BaseModel):
    image_id: UUID
    image_path: str = Field(pattern=r"^uploads/[a-f0-9]{32}\.jpg$")

def save_image(payload, root):
    try:
        data = base64.b64decode(payload.image_base64, validate=True)
        if len(data) > 1024 * 1024:
            raise InvalidInputError("Подготовленное изображение превышает 1 МБ")
        with Image.open(BytesIO(data)) as img:
            if img.format not in ("JPEG", "PNG") or img.width * img.height > 20_000_000:
                raise InvalidInputError("Нужен JPEG/PNG до 20 мегапикселей")
            img.load()
            img = img.convert("RGB")
            img.thumbnail((1280, 1280))
            encoded = BytesIO()
            img.save(encoded, format="JPEG", quality=85)
    except InvalidInputError:
        raise
    except (ValueError, OSError, binascii.Error, UnidentifiedImageError,
            Image.DecompressionBombError) as exc:
        raise InvalidInputError("Не удалось прочитать изображение") from exc
    image_id = uuid4()
    relative = "uploads/" + image_id.hex + ".jpg"
    destination = Path(root) / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(encoded.getvalue())
    return ImageReceipt(image_id=image_id, image_path=relative)
