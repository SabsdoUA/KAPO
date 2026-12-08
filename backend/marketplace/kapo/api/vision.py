"""Return a bounded derivative only for an authenticated draft owner and version."""

import base64
from io import BytesIO

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem, require_version
from kapo_support.private_api import caller
from PIL import Image

from .. import drafts, media
from ..models import DraftUploadState


@csrf_exempt
def listing_photo(request, draft_id, image_id, version):
    try:
        ctx = caller(
            request, key=settings.MARKETPLACE_AI_KEY, issuer="ai-search", audience="marketplace"
        )
        if request.method != "GET":
            raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a GET request.")
        if ctx.actor is None:
            raise ApiProblem(403, "NOT_AUTHORIZED", "The draft owner is required.")
        draft = drafts.get_draft(ctx.actor, draft_id)
        require_version(str(version), draft.draft_version)
        upload = draft.uploads.filter(pk=image_id, state=DraftUploadState.VALIDATED).first()
        if upload is None:
            raise ApiProblem(404, "IMAGE_NOT_FOUND", "This photo is unavailable.")
        from ..media_store import configured_store

        data = configured_store().read_derivative(media.derivative_key(upload))
        with Image.open(BytesIO(data)) as source:
            source.thumbnail((768, 768))
            output = BytesIO()
            source.convert("RGB").save(output, "JPEG", quality=80, optimize=True)
        if output.tell() > 250000:
            raise OSError
        encoded = base64.b64encode(output.getvalue()).decode("ascii")
        return JsonResponse(
            {"image": "data:image/jpeg;base64," + encoded}, headers={"Cache-Control": "no-store"}
        )
    except ApiProblem as error:
        return error.response()
    except (OSError, media.StorageUnavailable):
        return ApiProblem(503, "IMAGE_UNAVAILABLE", "Try again later.", retryable=True).response()
