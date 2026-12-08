"""S3 adapter for the Marketplace photo store."""

import base64
import os

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from .media import MAX_BYTES, InvalidPhoto, StorageUnavailable

ORIGINALS = "kapo-originals"
DERIVATIVES = "kapo-derivatives"


class S3MediaStore:
    """Sign the exact object key, MIME, length and SHA-256 for a bounded PUT."""

    def __init__(
        self, *, endpoint: str, upload_endpoint: str, access_key: str, secret_key: str
    ) -> None:
        config = Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=3,
            read_timeout=10,
            retries={"max_attempts": 1},
            request_checksum_calculation="when_required",
        )
        options = {
            "region_name": "us-east-1",
            "aws_access_key_id": access_key,
            "aws_secret_access_key": secret_key,
            "config": config,
        }
        self.objects = boto3.client("s3", endpoint_url=endpoint, **options)
        self.signer = boto3.client("s3", endpoint_url=upload_endpoint, **options)

    def sign_upload(self, key, *, mime, size, checksum, ttl):
        return self.signer.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": ORIGINALS,
                "Key": key,
                "ContentLength": size,
                "ContentType": mime,
                "ChecksumSHA256": base64.b64encode(bytes.fromhex(checksum)).decode("ascii"),
            },
            ExpiresIn=ttl,
        )

    def read_original(self, key, *, size):
        try:
            result = self.objects.get_object(Bucket=ORIGINALS, Key=key)
            body = result["Body"]
            try:
                if result["ContentLength"] != size:
                    raise InvalidPhoto("Uploaded length differs from the grant")
                return result["ContentType"], body.read(size + 1)
            finally:
                body.close()
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in {"NoSuchKey", "404"}:
                raise InvalidPhoto("The uploaded object is missing") from None
            raise StorageUnavailable("Object storage is unavailable") from None
        except (BotoCoreError, OSError):
            raise StorageUnavailable("Object storage is unavailable") from None

    def write_derivative(self, key, data):
        try:
            self.objects.put_object(
                Bucket=DERIVATIVES, Key=key, Body=data, ContentType="image/jpeg"
            )
        except (ClientError, BotoCoreError, OSError):
            raise StorageUnavailable("Object storage is unavailable") from None

    def read_derivative(self, key):
        try:
            result = self.objects.get_object(Bucket=DERIVATIVES, Key=key)
            with result["Body"] as body:
                length = result["ContentLength"]
                if result["ContentType"] != "image/jpeg" or not 0 < length <= MAX_BYTES:
                    raise StorageUnavailable("Invalid image derivative")
                data = body.read(length + 1)
                if len(data) != length:
                    raise StorageUnavailable("Incomplete image derivative")
                return data
        except (ClientError, BotoCoreError, OSError):
            raise StorageUnavailable("Object storage is unavailable") from None

    def delete_upload(self, key, derivative):
        try:
            if key:
                self.objects.delete_object(Bucket=ORIGINALS, Key=key)
            if derivative:
                self.objects.delete_object(Bucket=DERIVATIVES, Key=derivative)
        except (ClientError, BotoCoreError, OSError):
            raise StorageUnavailable("Object storage is unavailable") from None

    def backup_uploads(self, keys):
        for bucket, index in ((ORIGINALS, 0), (DERIVATIVES, 1)):
            for key in sorted({pair[index] for pair in keys if pair[index]}):
                data = self._backup_object(bucket, key)
                if data is not None:
                    yield f"{bucket}/{key}", data

    def _backup_object(self, bucket, key):
        try:
            result = self.objects.get_object(Bucket=bucket, Key=key)
            with result["Body"] as body:
                data = body.read(MAX_BYTES + 1)
            if len(data) != result["ContentLength"] or len(data) > MAX_BYTES:
                raise StorageUnavailable("Cannot back up the complete catalog photo")
            return data
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in {"NoSuchKey", "404"}:
                return None
            raise StorageUnavailable("Object storage is unavailable") from None
        except (BotoCoreError, OSError):
            raise StorageUnavailable("Object storage is unavailable") from None


def configured_store():
    endpoint = os.environ.get("S3_ENDPOINT")
    upload_endpoint = os.environ.get("MARKETPLACE_S3_UPLOAD_ENDPOINT")
    access_key = os.environ.get("S3_ACCESS_KEY")
    secret_key = os.environ.get("S3_SECRET_KEY")
    if not (endpoint and upload_endpoint and access_key and secret_key):
        raise StorageUnavailable("Marketplace object storage is not configured")
    return S3MediaStore(
        endpoint=endpoint,
        upload_endpoint=upload_endpoint,
        access_key=access_key,
        secret_key=secret_key,
    )
