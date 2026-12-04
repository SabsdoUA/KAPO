"""Suggest one concrete next step when a search has no exact match.

The text is built from indexed facts about the nearest listings, never from a model, so it
cannot claim a listing that does not exist. Criteria are not changed here: the buyer keeps
every filter until they choose to relax one.
"""

from .models import ListingProjection


def _euros(cents):
    value = cents / 100
    return f"{value:,.0f}".replace(",", " ") if value == int(value) else f"{value:,.2f}"


def _days(days, sk):
    if days == 1:
        return "za posledný deň" if sk else "in the last day"
    if days == 7:
        return "za posledný týždeň" if sk else "in the last week"
    return f"za posledných {days} dní" if sk else f"in the last {days} days"


def refinement_hint(criteria, query, alternatives, locale):
    sk = locale == "sk"
    if not alternatives:
        filtered = any(
            value not in (None, "", [], {})
            for value in (
                criteria.price_min_cents,
                criteria.price_max_cents,
                criteria.geography,
                criteria.condition_set,
                criteria.published_within_days,
                criteria.brand,
                criteria.color,
                criteria.shipping,
                criteria.pickup,
                criteria.validated_attributes,
            )
        )
        if filtered:
            return (
                "Žiadna ponuka nespĺňa všetky podmienky ani po uvoľnení filtrov sa nenašla "
                "podobná. Skús všeobecnejší názov produktu."
                if sk
                else "No listing meets every condition and none comes close. "
                "Try a more general product name."
            )
        if query:
            return (
                f"Pre „{query}“ teraz nie je žiadna ponuka. Skús všeobecnejší alebo iný názov."
                if sk
                else f"Nothing matches “{query}” right now. Try a broader or different term."
            )
        return ""
    reasons = {}
    for pk, names in alternatives:
        for name in names:
            reasons.setdefault(name.split(" (")[0], []).append(pk)
    if "max_cents" in reasons and criteria.price_max_cents is not None:
        prices = ListingProjection.objects.filter(pk__in=reasons["max_cents"]).values_list(
            "price_cents", flat=True
        )
        if prices:
            cheapest, limit = min(prices), criteria.price_max_cents
            return (
                f"Do {_euros(limit)} € nie je nič. Najlacnejšia podobná ponuka stojí "
                f"{_euros(cheapest)} € – chceš zvýšiť limit na {_euros(cheapest)} €?"
                if sk
                else f"Nothing at or under €{_euros(limit)}. The cheapest close match costs "
                f"€{_euros(cheapest)} – raise your limit to €{_euros(cheapest)}?"
            )
    if "min_cents" in reasons and criteria.price_min_cents is not None:
        return (
            f"Podobné ponuky sú lacnejšie ako {_euros(criteria.price_min_cents)} € – "
            "chceš zrušiť dolnú hranicu ceny?"
            if sk
            else f"Close matches cost less than €{_euros(criteria.price_min_cents)} – "
            "remove the minimum price?"
        )
    if "published_within_days" in reasons and criteria.published_within_days:
        count = len(reasons["published_within_days"])
        span = _days(criteria.published_within_days, sk)
        return (
            f"{span.capitalize()} nepribudlo nič. Staršie zhody: {count} – "
            "chceš zrušiť obmedzenie dátumu?"
            if sk
            else f"Nothing new {span}. Older matches: {count} – remove the date limit?"
        )
    if "geography" in reasons and criteria.geography:
        places = (
            ListingProjection.objects.filter(pk__in=reasons["geography"])
            .exclude(geography="")
            .values_list("geography", flat=True)
            .distinct()[:3]
        )
        where = ", ".join(place.title() for place in places)
        return (
            f"V lokalite {criteria.geography.title()} nič nie je"
            + (f", podobné ponuky sú v: {where}" if where else "")
            + " – chceš hľadať všade?"
            if sk
            else f"Nothing in {criteria.geography.title()}"
            + (f"; close matches are in {where}" if where else "")
            + " – search everywhere?"
        )
    if "condition" in reasons and criteria.condition_set:
        return (
            "V požadovanom stave nič nie je, podobné ponuky sú v inom stave – "
            "chceš povoliť ľubovoľný stav?"
            if sk
            else "Nothing in that condition; close matches are in another condition – "
            "allow any condition?"
        )
    details = [name for name in reasons if name.startswith("detail: ")]
    if details:
        detail = details[0].removeprefix("detail: ")
        count = len(reasons[details[0]])
        return (
            f"Ponúk, ktoré zodpovedajú produktu, ale výslovne neuvádzajú „{detail}“: {count}. "
            "Over si to v popise alebo túto podmienku vynechaj."
            if sk
            else f"{count} listing(s) fit the product but do not state “{detail}”. "
            "Check the description, or drop that requirement."
        )
    return (
        "Žiadna ponuka nespĺňa všetky podmienky. Nižšie sú najbližšie alternatívy."
        if sk
        else "No listing meets every condition. The closest alternatives are below."
    )
