import secrets
from pathlib import Path
from django.core.exceptions import ValidationError


def private_upload(instance, filename):
    society_id = getattr(instance, "society_id", instance.pk)
    return f"tenants/{society_id}/{instance._meta.model_name}/{secrets.token_hex(16)}{Path(filename).suffix.lower()}"


def validate_image(file):
    from PIL import Image, UnidentifiedImageError

    if Path(file.name).suffix.lower() not in {".png", ".jpg", ".jpeg"}:
        raise ValidationError("Use a .png, .jpg or .jpeg filename.")
    if file.size > 5 * 1024 * 1024:
        raise ValidationError("Images must be at most 5 MB.")
    try:
        with Image.open(file) as image:
            if (
                image.format not in {"PNG", "JPEG"}
                or image.width * image.height > 16_000_000
            ):
                raise ValidationError("Use a PNG or JPEG image up to 16 megapixels.")
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValidationError("Upload a valid PNG or JPEG image.") from exc
    finally:
        file.seek(0)


def validate_document(file):
    suffix = Path(file.name).suffix.lower()
    if file.size > 5 * 1024 * 1024 or suffix not in {".pdf", ".png", ".jpg", ".jpeg"}:
        raise ValidationError("Upload a PDF, PNG or JPEG up to 5 MB.")
    header = file.read(16)
    file.seek(0)
    if suffix == ".pdf":
        if not header.startswith(b"%PDF-"):
            raise ValidationError("File contents do not match PDF format.")
    else:
        validate_image(file)
