from kapo_support.http import ApiProblem


def summary(item):
    publication = getattr(item, "alphapublication", None)
    methods = (
        ["pickup"]
        if publication is None
        else [name for name in ("pickup", "shipping") if getattr(publication, name)]
    )
    return dict(
        id=str(item.pk),
        revision_id=str(item.revision_id),
        version=1,
        title=item.title,
        price={"currency": "EUR", "amount_cents": item.cents},
        condition=publication.condition if publication else "used",
        location=item.location,
        image_url=item.image,
        seller={"id": str(item.seller_id), "display_name": item.seller},
        review_pending=False,
        purchase_eligible=False,
        fulfillment_options=methods,
    )


def error(code, status):
    return ApiProblem(status, code, code).response()
