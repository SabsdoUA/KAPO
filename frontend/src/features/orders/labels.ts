import type { Locale } from '../../locales';
import type {
  Carrier,
  Handover,
  OrderStatus,
  RecipientField,
  Registration,
  Service,
} from './api';

type Pair = readonly [string, string];
const pick = (lang: Locale, [sk, en]: Pair) => (lang === 'sk' ? sk : en);

export const carrierName: Record<Carrier, string> = {
  packeta: 'Packeta',
  gls: 'GLS',
};

const services: Record<Carrier, Record<Service, Pair>> = {
  packeta: {
    pickup_point: ['Výdajné miesto Packeta', 'Packeta pickup point'],
    locker: ['Z-BOX Packeta', 'Packeta Z-BOX locker'],
    address: ['Kuriér Packeta na adresu', 'Packeta courier to address'],
  },
  gls: {
    pickup_point: ['GLS ParcelShop', 'GLS ParcelShop'],
    locker: ['GLS ParcelLocker', 'GLS ParcelLocker'],
    address: ['Kuriér GLS na adresu', 'GLS courier to address'],
  },
};

export const serviceLabel = (
  lang: Locale,
  carrier: Carrier,
  service: Service,
) => pick(lang, services[carrier]?.[service] ?? [service, service]);

export const fieldLabel: Record<RecipientField, Pair> = {
  first_name: ['Meno', 'First name'],
  last_name: ['Priezvisko', 'Last name'],
  phone: ['Telefón', 'Phone'],
  email: ['E-mail', 'Email'],
  street: ['Ulica', 'Street'],
  house_number: ['Číslo domu', 'House number'],
  city: ['Mesto', 'City'],
  postal_code: ['PSČ', 'Postal code'],
};

const fieldErrors: Record<string, Pair> = {
  required: ['Vyplň toto pole.', 'Fill in this field.'],
  too_long: ['Text je príliš dlhý.', 'This is too long.'],
  too_large: [
    'Hodnota presahuje limit zásielky.',
    'This exceeds the parcel limit.',
  ],
  invalid_email: ['Zadaj platný e-mail.', 'Enter a valid email address.'],
  invalid_phone: [
    'Zadaj slovenské mobilné číslo, napr. 0901 234 567.',
    'Enter a Slovak mobile number, e.g. 0901 234 567.',
  ],
  invalid_postal_code: [
    'Zadaj slovenské PSČ, napr. 811 01.',
    'Enter a Slovak postal code, e.g. 811 01.',
  ],
  invalid_tracking_number: [
    'Zadaj číslo zásielky z Packety, napr. Z1234567890.',
    'Enter the Packeta shipment number, e.g. Z1234567890.',
  ],
  invalid_house_number: [
    'Zadaj číslo domu, napr. 12 alebo 1234/5.',
    'Enter a house number, e.g. 12 or 1234/5.',
  ],
  unknown_point: [
    'Toto miesto už nie je dostupné. Vyber iné.',
    'This location is no longer available. Choose another.',
  ],
  unavailable: [
    'Tento spôsob doručenia už nie je dostupný.',
    'This delivery method is no longer available.',
  ],
};

export const fieldError = (lang: Locale, code: string | undefined) =>
  code ? pick(lang, fieldErrors[code] ?? fieldErrors.required!) : '';

const statuses: Record<OrderStatus, Pair> = {
  awaiting_seller: [
    'Čaká na potvrdenie predajcu',
    'Awaiting seller confirmation',
  ],
  accepted: ['Predajca prijal žiadosť', 'Accepted by the seller'],
  declined: ['Predajca žiadosť odmietol', 'Declined by the seller'],
  unavailable: [
    'Predmet už nie je dostupný',
    'The item is no longer available',
  ],
  cancelled: ['Predajca objednávku zrušil', 'Cancelled by the seller'],
};

export const statusLabel = (lang: Locale, status: OrderStatus) =>
  pick(lang, statuses[status]);

const registrations: Record<Registration, Pair> = {
  not_started: [
    'Zásielka ešte nie je zaregistrovaná',
    'Shipment not registered yet',
  ],
  submitting: [
    'Registrujeme zásielku u dopravcu…',
    'Registering the shipment with the carrier…',
  ],
  registered: [
    'Zásielka je zaregistrovaná u dopravcu',
    'Shipment registered with the carrier',
  ],
  failed: ['Dopravca zásielku odmietol', 'The carrier rejected the shipment'],
  unknown: [
    'Dopravca neodpovedal. Výsledok overíme pred ďalším pokusom.',
    'The carrier did not answer. We check the result before trying again.',
  ],
  cancelled: ['Zásielka bola zrušená', 'The shipment was cancelled'],
};

export const registrationLabel = (lang: Locale, value: Registration) =>
  pick(lang, registrations[value]);

const handovers: Record<Handover, Pair> = {
  not_ready: [
    'Odovzdanie: čaká na registráciu',
    'Handover: waiting for registration',
  ],
  awaiting_handover: [
    'Odovzdanie: čaká na odovzdanie dopravcovi',
    'Handover: waiting to be handed to the carrier',
  ],
  seller_reported: [
    'Odovzdanie: predajca nahlásil odovzdanie',
    'Handover: reported by the seller',
  ],
  carrier_confirmed: [
    'Odovzdanie: dopravca potvrdil prevzatie',
    'Handover: confirmed by the carrier',
  ],
};

export const handoverLabel = (lang: Locale, value: Handover) =>
  pick(lang, handovers[value]);

export function reasonLabel(lang: Locale, reason: string) {
  const reasons: Record<string, Pair> = {
    sold_to_another_buyer: [
      'Predajca prijal žiadosť iného kupujúceho.',
      'The seller accepted another buyer’s request.',
    ],
    item_unavailable: [
      'Predmet už nie je na predaj.',
      'The item is no longer for sale.',
    ],
    seller_cancelled: [
      'Predajca nemohol predmet odoslať. Predmet je znova v predaji.',
      'The seller could not ship the item. It is back on sale.',
    ],
    terms_changed: [
      'Inzerát sa medzitým zmenil.',
      'The listing changed in the meantime.',
    ],
  };
  return reasons[reason] ? pick(lang, reasons[reason]) : '';
}

export function errorMessage(lang: Locale, code: string) {
  const messages: Record<string, Pair> = {
    NETWORK: [
      'Spojenie zlyhalo. Skontroluj pripojenie a skús znova.',
      'Connection failed. Check your connection and try again.',
    ],
    AUTHENTICATION_REQUIRED: ['Prihlás sa a pokračuj.', 'Sign in to continue.'],
    LISTING_UNAVAILABLE: [
      'Tento predmet už nie je dostupný.',
      'This item is no longer available.',
    ],
    DELIVERY_UNAVAILABLE: [
      'Tento spôsob doručenia už nie je dostupný.',
      'This delivery method is no longer available.',
    ],
    POINTS_UNAVAILABLE: [
      'Výdajné miesta sa nepodarilo načítať. Skús znova.',
      'Pickup locations could not be loaded. Try again.',
    ],
    ITEM_NOT_AVAILABLE: [
      'Predmet už nie je dostupný, žiadosť sa nedá prijať.',
      'The item is no longer available, so the request cannot be accepted.',
    ],
    ALREADY_DECIDED: [
      'Žiadosť už bola vybavená.',
      'This request was already answered.',
    ],
    NOT_SELLER: [
      'O žiadosti rozhoduje iba predajca.',
      'Only the seller can answer this request.',
    ],
    ORDER_NOT_FOUND: [
      'Objednávka nie je dostupná.',
      'This order is unavailable.',
    ],
    MARKETPLACE_UNAVAILABLE: [
      'Predmet sa nepodarilo rezervovať. Skús znova.',
      'The item could not be reserved. Try again.',
    ],
    LABEL_NOT_READY: [
      'Dopravca ešte nevrátil štítok.',
      'The carrier has not returned a label yet.',
    ],
    TRACK_IN_PACKETA: [
      'Stav zásielky sleduj na stránke Packeta.',
      'Track this parcel on the Packeta website.',
    ],
    TRACKING_UNAVAILABLE: [
      'Dopravca neodpovedal. Skús to neskôr.',
      'The carrier did not answer. Try later.',
    ],
    NOT_CANCELLABLE: [
      'Zrušiť sa dá iba prijatá objednávka.',
      'Only an accepted order can be cancelled.',
    ],
    ALREADY_HANDED_OVER: [
      'Balík už bol odovzdaný dopravcovi, objednávku nemožno zrušiť.',
      'The parcel was already handed to the carrier, so the order cannot be cancelled.',
    ],
    CARRIER_REFUSED_CANCEL: [
      'Dopravca už nepovoľuje zrušiť túto zásielku.',
      'The carrier no longer allows cancelling this shipment.',
    ],
    CARRIER_UNAVAILABLE: [
      'Dopravca neodpovedal. Skús to o chvíľu.',
      'The carrier did not answer. Try again shortly.',
    ],
    CARRIER_BUSY: [
      'Dopravca ešte spracúva zásielku. Skús to o chvíľu.',
      'The carrier is still processing the shipment. Try again shortly.',
    ],
    TERMS_CHANGED: [
      'Cena, doručenie alebo dostupnosť sa zmenili. Skontroluj novú sumu a potvrď ju znova.',
      'A price, delivery or availability changed. Check the new total and confirm again.',
    ],
    PAYMENTS_UNAVAILABLE: [
      'Platba online zatiaľ nie je dostupná.',
      'Online payment is not available yet.',
    ],
    REQUEST_ALREADY_SENT: [
      'Na jeden z predmetov už máš otvorenú žiadosť o kúpu.',
      'You already have an open purchase request for one of these items.',
    ],
    ITEM_UNAVAILABLE: [
      'Niektorý predmet si medzitým kúpil niekto iný. Nič sme nestrhli.',
      'Someone else bought one of the items meanwhile. Nothing was charged.',
    ],
    PAYMENT_CARD_DECLINED: [
      'Platba bola zamietnutá. Nič sme nestrhli a predmety sú znova voľné.',
      'The payment was declined. Nothing was charged and the items are free again.',
    ],
    PAYMENT_NOT_TAKEN: [
      'Platba neprebehla. Nič sme nestrhli.',
      'The payment did not go through. Nothing was charged.',
    ],
    NOT_SHIPPED: [
      'Predajca ešte zásielku neodoslal.',
      'The seller has not sent the parcel yet.',
    ],
    NOT_RECEIVED: [
      'Najprv potvrď, že si tovar prevzal.',
      'First confirm that you received the item.',
    ],
    DISPUTE_OPEN: [
      'Reklamácia ešte nie je vybavená.',
      'The dispute is still open.',
    ],
    INSPECTION_CLOSED: [
      'Lehota na kontrolu už uplynula.',
      'The inspection period has ended.',
    ],
    NOT_PROTECTED: [
      'Táto objednávka nemá chránenú platbu.',
      'This order has no protected payment.',
    ],
    NOT_AUTHORIZED: [
      'Na túto akciu nemáš oprávnenie.',
      'You are not allowed to do this.',
    ],
    DISPUTE_RESOLVED: [
      'Reklamácia už bola vybavená.',
      'This dispute was already resolved.',
    ],
    INVALID_FIELDS: [
      'Skontroluj označené polia.',
      'Check the highlighted fields.',
    ],
    NOT_ACCEPTED: [
      'Predajca túto objednávku ešte neprijal.',
      'The seller has not accepted this order yet.',
    ],
    ORDER_NOT_COMPLETED: [
      'Hodnotiť môžeš až dokončený nákup.',
      'You can review only a completed purchase.',
    ],
    ALREADY_REVIEWED: [
      'Tento nákup si už ohodnotil.',
      'You have already reviewed this purchase.',
    ],
    PICKUP_NOT_CONFIRMED: [
      'Potvrď, že si si predmet osobne prevzal.',
      'Confirm that you picked up the item in person.',
    ],
    PICKUP_NOT_ELIGIBLE: [
      'Hodnotiť môžeš len osobný odber, ktorý si s predajcom dohodol v správach.',
      'You can only review an in-person pickup you arranged with this seller in Messages.',
    ],
    MESSAGING_UNAVAILABLE: [
      'Správy sú teraz nedostupné. Skús to o chvíľu.',
      'Messages are unavailable right now. Try again shortly.',
    ],
  };
  return pick(
    lang,
    messages[code] ?? [
      'Požiadavku sa nepodarilo dokončiť. Skús znova.',
      'Could not complete the request. Try again.',
    ],
  );
}

/** A copy of an error map without the named fields. */
export function without(record: Record<string, string>, ...names: string[]) {
  const copy = { ...record };
  for (const name of names) delete copy[name];
  return copy;
}
