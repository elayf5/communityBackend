import uuid

from .config import get_settings

_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


def create_upload_url(content_type: str) -> dict:
    """Return a short-lived presigned S3 PUT URL the browser uploads the image to directly."""
    settings = get_settings()
    key = f"products/{uuid.uuid4().hex}.{_EXT[content_type]}"
    headers = {"Content-Type": content_type}

    if not settings.s3_bucket:
        if settings.auth_mode == "dev":  # local development without AWS
            return {
                "upload_url": f"http://localhost:8000/dev-upload/{key}",
                "headers": headers,
                "public_url": f"http://localhost:8000/dev-upload/{key}",
                "key": key,
            }
        raise RuntimeError("S3_BUCKET is not configured")

    import boto3  # imported lazily so local dev and tests do not need AWS

    client = boto3.client("s3", region_name=settings.s3_region or None)
    url = client.generate_presigned_url(
        "put_object",
        Params={"Bucket": settings.s3_bucket, "Key": key, "ContentType": content_type},
        ExpiresIn=300,
    )
    base = settings.cdn_base_url.rstrip("/")
    return {
        "upload_url": url,
        "headers": headers,
        "public_url": f"{base}/{key}" if base else key,
        "key": key,
    }
