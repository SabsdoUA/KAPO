"""HTTP bindings for single-item purchase requests behind the gateway."""

import json
from uuid import UUID

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.db import OperationalError
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem
from kapo_support.private_api import caller, idempotency_key

from . import cart, inspection, orders, points, reviews
from . import checkout as paid_checkout
from .models import Order


def _api(*methods, public=False):
    def make(view):
        @csrf_exempt
        def wrapped(request, *args, **kwargs):
            try:
                if request.method not in methods:
                    raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Unsupported request method.")
                context = caller(
                    request,
                    key=settings.COMMERCE_GATEWAY_KEY,
                    issuer="gateway",
                    audience="commerce",
                )
                if context.actor is None and not public:
                    raise ApiProblem(401, "AUTHENTICATION_REQUIRED", "Sign in to continue.")
                response = view(request, context.actor, *args, **kwargs)
            except ApiProblem as error:
                response = error.response()
            except OperationalError:
                response = ApiProblem(
                    503, "COMMERCE_UNAVAILABLE", "Orders are unavailable.", retryable=True
                ).response()
            response["Cache-Control"] = "no-store"
            return response

        return wrapped

    return make


def _body(request) -> dict:
    try:
        if request.content_type != "application/json" or len(request.body) > 32768:
            raise ValueError
        body = json.loads(request.body or b"{}")
        if not isinstance(body, dict):
            raise ValueError
        return body
    except (ValueError, RequestDataTooBig):
        raise ApiProblem(422, "INVALID_FIELDS", "Send a JSON object.") from None


@_api("GET")
def checkout(request, actor, listing_id):
    return JsonResponse(orders.checkout_options(actor, listing_id))


@_api("POST")
def checkout_quote(request, actor, listing_id):
    body = _body(request)
    return JsonResponse(
        orders.quote(actor, listing_id, str(body.get("carrier")), str(body.get("service")))
    )


@_api("GET")
def cart_view(request, actor):
    return JsonResponse(cart.cart_quote(actor))


@_api("PUT", "DELETE")
def cart_item(request, actor, listing_id):
    if request.method == "PUT":
        cart.add_item(actor, listing_id)
    else:
        cart.remove_item(actor, listing_id)
    return JsonResponse(cart.cart_quote(actor))


@_api("PUT")
def cart_item_delivery(request, actor, listing_id):
    body = _body(request)
    cart.choose_delivery(actor, listing_id, str(body.get("carrier")), str(body.get("service")))
    return JsonResponse(cart.cart_quote(actor))


@_api("POST")
def checkout_attempts(request, actor):
    attempt, created = paid_checkout.start(actor, idempotency_key(request), _body(request))
    return JsonResponse(paid_checkout.serialize(attempt), status=201 if created else 200)


@_api("GET")
def checkout_attempt(request, actor, attempt_id):
    attempt = paid_checkout.get(actor, attempt_id)
    if attempt.status == "unknown":
        attempt = paid_checkout.advance(attempt)
    return JsonResponse(paid_checkout.serialize(attempt))


@_api("GET")
def delivery_points(request, actor):
    carrier = request.GET.get("carrier", "")
    kind = request.GET.get("service", "")
    query = request.GET.get("q", "")[:60]
    if carrier not in {"packeta", "gls"} or kind not in {"pickup_point", "locker"}:
        raise ApiProblem(422, "INVALID_FIELDS", "Choose a carrier and point type.")
    try:
        items = points.search(carrier, kind, query)
    except points.PointsUnavailable:
        raise ApiProblem(
            503, "POINTS_UNAVAILABLE", "Pickup locations are unavailable.", retryable=True
        ) from None
    return JsonResponse(
        {
            "items": [{**row, "address": points.address(row)} for row in items],
            "source": points.source(carrier),
        }
    )


@_api("GET", "POST")
def order_collection(request, actor):
    if request.method == "GET":
        role = request.GET.get("role", "buyer")
        if role not in {"buyer", "seller"}:
            raise ApiProblem(422, "INVALID_FIELDS", "Choose buyer or seller.")
        return JsonResponse(
            {"items": [orders.serialize(row, actor) for row in orders.list_orders(actor, role)]}
        )
    key = idempotency_key(request)
    order, created = orders.create_order(actor, key, _body(request))
    return JsonResponse(orders.serialize(order, actor), status=201 if created else 200)


def _fresh(order_id, actor):
    order = Order.objects.filter(pk=order_id).first()
    if order is None or actor not in {order.buyer_id, order.seller_id}:
        raise ApiProblem(404, "ORDER_NOT_FOUND", "This order is unavailable.")
    return JsonResponse(orders.serialize(order, actor))


@_api("GET")
def order_detail(request, actor, order_id):
    return _fresh(order_id, actor)


@_api("POST")
def order_decision(request, actor, order_id):
    orders.decide(actor, order_id, _body(request))
    return _fresh(order_id, actor)


@_api("POST")
def order_cancel(request, actor, order_id):
    orders.cancel_order(actor, order_id)
    return _fresh(order_id, actor)


@_api("POST")
def order_receipt(request, actor, order_id):
    inspection.confirm_receipt(actor, order_id)
    return _fresh(order_id, actor)


@_api("POST")
def order_acceptance(request, actor, order_id):
    inspection.accept(actor, order_id)
    return _fresh(order_id, actor)


@_api("POST")
def order_dispute(request, actor, order_id):
    inspection.open_dispute(actor, order_id, _body(request))
    return _fresh(order_id, actor)


@_api("GET")
def ops_disputes(request, actor):
    rows = inspection.open_disputes(actor)
    return JsonResponse({"items": rows})


@_api("POST")
def ops_dispute_resolution(request, actor, order_id):
    inspection.resolve_dispute(actor, order_id, _body(request))
    return JsonResponse({"items": inspection.open_disputes(actor)})


@_api("POST")
def shipment_retry(request, actor, order_id):
    orders.retry_shipment(actor, order_id, _body(request))
    return _fresh(order_id, actor)


@_api("POST")
def shipment_handover(request, actor, order_id):
    orders.report_handover(actor, order_id)
    return _fresh(order_id, actor)


@_api("POST")
def shipment_refresh(request, actor, order_id):
    orders.refresh_tracking(actor, order_id)
    return _fresh(order_id, actor)


@_api("GET")
def shipment_label(request, actor, order_id: UUID):
    pdf = orders.label(actor, order_id)
    order = Order.objects.get(pk=order_id)
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{order.number}-label.pdf"'
    return response


@_api("POST")
def order_review(request, actor, order_id):
    idempotency_key(request)
    review, created = reviews.create_review(actor, order_id, _body(request))
    return JsonResponse(reviews.serialize(review), status=201 if created else 200)


@_api("GET")
def review_options(request, actor, user_id):
    return JsonResponse(reviews.review_options(actor, user_id))


@_api("POST")
def pickup_review(request, actor, user_id):
    idempotency_key(request)
    review, created = reviews.create_pickup_review(actor, user_id, _body(request))
    return JsonResponse(reviews.serialize(review), status=201 if created else 200)


@_api("GET", public=True)
def profile_reviews(request, actor, user_id):
    try:
        limit = int(request.GET.get("limit", "10"))
        if not 1 <= limit <= 50:
            raise ValueError
    except ValueError:
        raise ApiProblem(422, "INVALID_FIELDS", "Ask for 1 to 50 reviews.") from None
    return JsonResponse(reviews.page(user_id, request.GET.get("cursor", "")[:100], limit))
