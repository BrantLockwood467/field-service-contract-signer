"""Sign a completed field-service contract and publish its temporary download link."""

from __future__ import annotations

import base64
import json
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected ({code})")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    def __init__(self, api_key: str, base_url: str, opener=urlopen):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.opener = opener

    def _call(self, method: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(body).encode("utf-8")
        for attempt in range(4):
            request = Request(
                self.base_url + path,
                data=payload,
                method=method,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
            )
            try:
                response = self.opener(request, timeout=30)
                status = response.status
                raw = response.read()
            except HTTPError as error:
                status = error.code
                raw = error.read()
                if status == 429 and attempt < 3:
                    delay = int(error.headers.get("Retry-After", "0")) or 2**attempt
                    time.sleep(delay)
                    continue
            except URLError as error:
                raise RuntimeError(f"transport error: {error.reason}") from error

            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                error = envelope.get("error", {})
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            if status >= 500 and attempt < 3:
                time.sleep(2**attempt)
                continue
            return envelope.get("data", {})
        raise RuntimeError("request did not complete")

    def create_bucket(self, name: str) -> dict[str, Any]:
        return self._call("POST", "/v1/storage/bucket/create", {"name": name})

    def sign_pdf(self, pdf: bytes, cert_pem: str, key_pem: str) -> dict[str, Any]:
        return self._call(
            "POST",
            "/v1/pdf/sign",
            {
                "pdf": base64.b64encode(pdf).decode("ascii"),
                "cert_pem": cert_pem,
                "key_pem": key_pem,
                "reason": "Field-service contract completed",
                "location": "Field service",
            },
        )

    def presign(self, bucket: str, key: str, operation: str, token: str) -> dict[str, Any]:
        return self._call(
            "POST",
            f"/v1/storage/object/presign/{bucket}/{key}",
            {"op": operation, "expires_seconds": 900, "idempotency_key": token},
        )


@dataclass(frozen=True)
class WorkOrder:
    work_order_id: str
    technician: str
    dispatch_status: str
    photo_keys: tuple[str, ...]
    follow_up: str

    def ready_to_sign(self) -> bool:
        return self.dispatch_status == "completed" and bool(self.photo_keys) and bool(self.follow_up.strip())


@dataclass(frozen=True)
class SignedContract:
    work_order_id: str
    object_key: str
    download_url: str


def sign_work_order(client: InfraiClient, order: WorkOrder, pdf: bytes) -> SignedContract:
    if not order.ready_to_sign():
        raise ValueError("work order needs completed dispatch, a photo, and follow-up notes")
    bucket = os.environ.get("INFRAI_BUCKET", "field-contracts")
    client.create_bucket(bucket)
    signed = client.sign_pdf(
        pdf,
        os.environ["INFRAI_CERT_PEM"],
        os.environ["INFRAI_KEY_PEM"],
    )
    signed_pdf = base64.b64decode(signed["pdf"])
    object_key = f"{order.work_order_id}/{uuid.uuid4().hex}.pdf"
    upload = client.presign(bucket, object_key, "put", f"{order.work_order_id}-upload")
    upload_request = Request(
        upload["url"],
        data=signed_pdf,
        method="PUT",
        headers={"Content-Type": "application/pdf"},
    )
    with urlopen(upload_request, timeout=30):
        pass
    download = client.presign(bucket, object_key, "get", f"{order.work_order_id}-download")
    return SignedContract(order.work_order_id, object_key, download["url"])


def main() -> None:
    base_url = "https://api.infrai.cc"
    client = InfraiClient(
        os.environ["INFRAI_API_KEY"],
        os.environ.get("INFRAI_BASE_URL", base_url),
    )
    order = WorkOrder("WO-1042", "Mina Chen", "completed", ("arrival.jpg",), "Replace worn relay.")
    with open(os.environ["INFRAI_PDF_PATH"], "rb") as pdf_file:
        pdf = pdf_file.read()
    result = sign_work_order(client, order, pdf)
    print(json.dumps({"work_order_id": result.work_order_id, "download_url": result.download_url}))


if __name__ == "__main__":
    main()
