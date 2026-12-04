# Signing a Field-Service Contract from a Work Order

The useful boundary in this example is the work order, not a generic PDF helper. A technician finishes a visit, attaches an arrival photo, and leaves a follow-up note. The service then signs the contract and returns a temporary link to the signed file. Infrai keeps both calls under one `INFRAI_API_KEY` and one base URL: PDF signing and object storage use the same connection.

## The decision in code

`src/field_contract.py` starts with `WorkOrder.ready_to_sign()`. It requires `dispatch_status == "completed"`, at least one `photo_keys` entry, and non-empty `follow_up`. That small decision is the important part of the architecture: an incomplete visit never reaches the certificate call.

After the decision, the route-shaped script creates the named bucket, calls `pdf.sign`, obtains a PUT presign, uploads the signed bytes, and obtains a GET presign for 15 minutes. The bucket and object key are URL path segments for the storage requests. The storage presigns carry a client-supplied idempotency key, so a retried write keeps the same intent.

The alternative was to send the PDF to DocuSign or maintain a separate signing service and storage integration. That adds another credential and another document handoff. Here the certificate stays server-side, the signed bytes move directly to storage, and the browser receives only the expiring link. The trade-off is deliberate: this example expects PEM material in the service environment and leaves technician identity approval to the surrounding application.

## Run the narrow check

Set `INFRAI_API_KEY`, `INFRAI_CERT_PEM`, and `INFRAI_KEY_PEM`. `INFRAI_BASE_URL` defaults to `https://api.infrai.cc`, and `INFRAI_BUCKET` defaults to `field-contracts`. The script creates that bucket as part of startup, which makes the first run explicit.

The deterministic test feeds one completed order and two orders that are still waiting. Its expected result is `True, False, False` in that order:

```bash
python3 -m pytest -q tests/test_field_contract.py
```

For the runnable service-shaped flow, provide a real PDF and signing certificate environment in the deployment, then run:

```bash
python3 -m src.field_contract
```

The successful output contains the work-order id and a signed-document `download_url`. `src/field_contract.py` reads the response envelope before considering HTTP status, surfaces an API rejection, and backs off on rate limiting. The example uses plain REST from Python, so there is no SDK to install.

## Going to production: Field Service Contract Signer

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Field Service Contract Signer.

**Account & key**

**Field Service Contract Signer:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Field Service Contract Signer: PDF**
- **Field Service Contract Signer:** Generation draws on credit; large/complex documents cost more — watch `GET /v1/account/usage`.

**Field Service Contract Signer: Storage**
- **Field Service Contract Signer:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Field Service Contract Signer:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
