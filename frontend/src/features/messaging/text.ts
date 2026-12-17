import type { Locale } from '../../locales';

const sk = {
  title: 'Správy',
  search: 'Hľadať v správach',
  signInTitle: 'Prihlás sa a pozri si správy',
  signIn: 'Prihlásiť sa',
  loading: 'Načítavam…',
  retry: 'Skúsiť znova',
  empty: 'Zatiaľ tu nie sú žiadne rozhovory. Otvor inzerát a napíš predajcovi.',
  noMatches: 'Nič sa nenašlo.',
  choose: 'Vyber si rozhovor',
  chooseHint: 'Otvor chat zo zoznamu a pokračuj tam, kde ste skončili.',
  back: 'Späť na rozhovory',
  pinned: 'Pripnuté',
  muted: 'Upozornenia stlmené',
  profile: 'Profil používateľa',
  openProfile: (name: string) => `Zobraziť profil: ${name}`,
  pin: 'Pripnúť chat',
  unpin: 'Odopnúť chat',
  mute: 'Stlmiť upozornenia',
  unmute: 'Zapnúť upozornenia',
  block: 'Zablokovať používateľa',
  unblock: 'Odblokovať používateľa',
  blockTitle: (name: string) => `Zablokovať používateľa ${name}?`,
  blockBody:
    'Kým bude blokovanie aktívne, ani jeden z vás nebude môcť posielať nové správy. História rozhovoru zostane zachovaná a blokovanie môžeš kedykoľvek zrušiť.',
  blockConfirm: 'Zablokovať',
  cancel: 'Zrušiť',
  blockedNote:
    'Tohto používateľa si zablokoval. Na posielanie správ ho odblokuj.',
  official: 'Oficiálny chat KAPO',
  systemIntro:
    'Tu ti KAPO posiela dôležité správy, napríklad nové inzeráty pre tvoje uložené vyhľadávania.',
  systemOnly: 'Do tohto chatu píše iba KAPO.',
  buyer: 'Kupujúci',
  seller: 'Predajca',
  you: 'Ty',
  today: 'Dnes',
  yesterday: 'Včera',
  older: 'Načítať staršie správy',
  newChat:
    'Začni rozhovor. Opýtaj sa na stav, rozmery alebo osobný odber. Kontaktné údaje si radšej nechaj až na neskôr.',
  placeholder: 'Napíš správu…',
  send: 'Odoslať',
  attach: 'Priložiť fotku alebo súbor',
  stickers: 'Nálepky',
  removeFile: 'Odobrať súbor',
  dropHere: 'Pusti súbory sem',
  photo: 'Fotka',
  file: 'Súbor',
  sticker: 'Nálepka',
  sending: 'Odosiela sa',
  uploading: 'Nahráva sa',
  sent: 'Odoslané',
  delivered: 'Doručené',
  read: 'Prečítané',
  failed: 'Neodoslané',
  rejected: 'Zablokované',
  rejectedNote: (reasons: string) =>
    `Správa porušuje pravidlá KAPO${reasons ? ` (${reasons})` : ''}. Príjemca ju neuvidí.`,
  retrySend: 'Odoslať znova',
  discard: 'Zahodiť',
  download: 'Stiahnuť',
  close: 'Zavrieť',
  openListing: 'Zobraziť inzerát',
  orderDetail: 'Detail objednávky',
  unavailable: 'Tento rozhovor nie je dostupný.',
  matchTitle: 'Nový inzerát pre tvoje uložené vyhľadávanie',
  matchGone: 'Inzerát už nie je dostupný.',
  matchedBy: 'Zhoda s vyhľadávaním',
  savedSearch: 'Uložené vyhľadávanie',
  mySearches: 'Moje vyhľadávania',
  write: 'Napísať predajcovi',
  unread: (count: number) =>
    count === 1 ? '1 neprečítaná' : `${count} neprečítané`,
  requestSent: 'Poslal si žiadosť o kúpu.',
  requestFrom: (name: string) =>
    `${name || 'Kupujúci'} posiela žiadosť o kúpu.`,
  newRequest: (number: string) => `Nová žiadosť o kúpu ${number}`,
  hint: 'Enter odošle, Shift+Enter nový riadok',
  tooMany: 'Naraz môžeš poslať najviac 10 súborov.',
};

const en: typeof sk = {
  title: 'Messages',
  search: 'Search messages',
  signInTitle: 'Sign in to see your messages',
  signIn: 'Sign in',
  loading: 'Loading…',
  retry: 'Try again',
  empty: 'No conversations yet. Open a listing and message the seller.',
  noMatches: 'Nothing found.',
  choose: 'Choose a conversation',
  chooseHint: 'Open a chat from the list and pick up where you left off.',
  back: 'Back to conversations',
  pinned: 'Pinned',
  muted: 'Notifications muted',
  profile: 'User profile',
  openProfile: (name: string) => `View profile: ${name}`,
  pin: 'Pin chat',
  unpin: 'Unpin chat',
  mute: 'Mute notifications',
  unmute: 'Unmute notifications',
  block: 'Block user',
  unblock: 'Unblock user',
  blockTitle: (name: string) => `Block ${name}?`,
  blockBody:
    'While the block is active, neither of you can send new messages. The chat history stays, and you can unblock at any time.',
  blockConfirm: 'Block',
  cancel: 'Cancel',
  blockedNote: 'You blocked this user. Unblock them to send messages.',
  official: 'Official KAPO chat',
  systemIntro:
    'KAPO sends you important messages here, such as new listings for your saved searches.',
  systemOnly: 'Only KAPO writes in this chat.',
  buyer: 'Buyer',
  seller: 'Seller',
  you: 'You',
  today: 'Today',
  yesterday: 'Yesterday',
  older: 'Load earlier messages',
  newChat:
    'Start the conversation. Ask about condition, size or pickup. Keep contact details for later.',
  placeholder: 'Write a message…',
  send: 'Send',
  attach: 'Attach a photo or file',
  stickers: 'Stickers',
  removeFile: 'Remove file',
  dropHere: 'Drop files here',
  photo: 'Photo',
  file: 'File',
  sticker: 'Sticker',
  sending: 'Sending',
  uploading: 'Uploading',
  sent: 'Sent',
  delivered: 'Delivered',
  read: 'Read',
  failed: 'Not sent',
  rejected: 'Blocked',
  rejectedNote: (reasons: string) =>
    `This message breaks KAPO rules${reasons ? ` (${reasons})` : ''}. The recipient will not see it.`,
  retrySend: 'Send again',
  discard: 'Discard',
  download: 'Download',
  close: 'Close',
  openListing: 'View listing',
  orderDetail: 'Order details',
  unavailable: 'This conversation is unavailable.',
  matchTitle: 'New listing for your saved search',
  matchGone: 'This listing is no longer available.',
  matchedBy: 'Matched your search',
  savedSearch: 'Saved search',
  mySearches: 'My searches',
  write: 'Message the seller',
  unread: (count: number) => `${count} unread`,
  requestSent: 'You sent a purchase request.',
  requestFrom: (name: string) =>
    `${name || 'A buyer'} sent a purchase request.`,
  newRequest: (number: string) => `New purchase request ${number}`,
  hint: 'Enter sends, Shift+Enter adds a line',
  tooMany: 'You can send up to 10 files at once.',
};

export type ChatText = typeof sk;
export const chatText = (lang: Locale): ChatText => (lang === 'sk' ? sk : en);

const errors: Record<string, [string, string]> = {
  FILE_TOO_LARGE: [
    'Súbor je väčší ako 10 MB.',
    'The file is larger than 10 MB.',
  ],
  EMPTY_FILE: ['Súbor je prázdny.', 'The file is empty.'],
  INVALID_PHOTO: [
    'Fotku sa nepodarilo prečítať.',
    'The photo could not be read.',
  ],
  PHOTO_TOO_LARGE: [
    'Fotka má príliš veľké rozlíšenie.',
    'The photo resolution is too large.',
  ],
  UNSUPPORTED_FILE: [
    'Tento typ súboru sa nedá poslať. Pošli fotku, PDF, text alebo dokument Office.',
    'This file type cannot be sent. Send a photo, PDF, text or Office document.',
  ],
  MACROS_NOT_ALLOWED: [
    'Dokumenty s makrami sa nedajú poslať.',
    'Documents with macros cannot be sent.',
  ],
  TOO_MANY_UPLOADS: [
    'Najprv odošli alebo odober čakajúce súbory.',
    'Send or remove the waiting files first.',
  ],
  RATE_LIMITED: [
    'Posielaš správy príliš rýchlo. Chvíľu počkaj.',
    'You are sending messages too quickly. Wait a moment.',
  ],
  ATTACHMENT_UNAVAILABLE: [
    'Súbor treba nahrať znova.',
    'The file needs to be uploaded again.',
  ],
  OWN_LISTING: [
    'Svojmu vlastnému inzerátu nemôžeš písať.',
    'You cannot message yourself about your own listing.',
  ],
  LISTING_UNAVAILABLE: [
    'Inzerát už nie je dostupný, nový rozhovor sa nedá začať.',
    'The listing is no longer available, so a new chat cannot start.',
  ],
  LISTING_NOT_FOUND: [
    'Inzerát už nie je dostupný.',
    'The listing is no longer available.',
  ],
  USER_BLOCKED: [
    'Správu nie je možné doručiť, pretože medzi vami je aktívne blokovanie.',
    'The message cannot be delivered because a block is active between you.',
  ],
  CONVERSATION_NOT_FOUND: [
    'Tento rozhovor nie je dostupný.',
    'This conversation is unavailable.',
  ],
  AUTHENTICATION_REQUIRED: ['Prihlás sa znova.', 'Please sign in again.'],
  MODERATION_UNAVAILABLE: [
    'Správu sa teraz nepodarilo skontrolovať, takže nebola doručená. Skús ju odoslať znova.',
    'The message could not be checked right now, so it was not delivered. Try sending it again.',
  ],
  NETWORK: [
    'Nie si pripojený. Skontroluj internet a skús znova.',
    'You appear to be offline. Check the connection and retry.',
  ],
};

export function chatError(lang: Locale, code: string) {
  const pair = errors[code];
  if (pair) return lang === 'sk' ? pair[0] : pair[1];
  return lang === 'sk'
    ? 'Niečo sa nepodarilo. Skús to znova.'
    : 'Something went wrong. Please try again.';
}

/* Sticker codes accepted by Messaging, drawn from the system emoji font. */
export const STICKERS: [string, string, [string, string]][] = [
  ['hello', '👋', ['Ahoj', 'Hello']],
  ['thanks', '🙏', ['Ďakujem', 'Thanks']],
  ['deal', '🤝', ['Dohodnuté', 'Deal']],
  ['question', '🤔', ['Otázka', 'Question']],
  ['love', '😍', ['Páči sa mi', 'Love it']],
  ['wait', '⏳', ['Moment', 'One moment']],
  ['party', '🎉', ['Paráda', 'Great']],
  ['box', '📦', ['Balík', 'Parcel']],
  ['sad', '😢', ['Škoda', 'Too bad']],
  ['laugh', '😂', ['Haha', 'Haha']],
  ['cool', '😎', ['Super', 'Cool']],
  ['sleep', '😴', ['Dobrú noc', 'Good night']],
];
export const stickerGlyph = (code: string | null) =>
  STICKERS.find(([name]) => name === code)?.[1] ?? '💬';
export const stickerLabel = (lang: Locale, code: string | null) => {
  const label = STICKERS.find(([name]) => name === code)?.[2];
  return label ? label[lang === 'sk' ? 0 : 1] : '';
};

export function initials(name: string) {
  const parts = name
    .trim()
    .split(/[\s._-]+/)
    .filter(Boolean);
  return (
    (parts[0]?.[0] ?? '?') + (parts.length > 1 ? (parts[1]?.[0] ?? '') : '')
  ).toUpperCase();
}

export function fileSize(lang: Locale, bytes: number) {
  const format = new Intl.NumberFormat(lang === 'sk' ? 'sk-SK' : 'en-IE', {
    maximumFractionDigits: 1,
  });
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${format.format(bytes / 1024)} kB`;
  return `${format.format(bytes / 1024 / 1024)} MB`;
}

/* Moderation rule codes, as the sender of a blocked message sees them. */
const violations: Record<string, [string, string]> = {
  drugs: ['drogy', 'drugs'],
  weapons: ['zbrane', 'weapons'],
  hazardous: ['nebezpečné látky', 'hazardous substances'],
  illicit_goods: [
    'kradnutý alebo falošný tovar',
    'stolen or counterfeit goods',
  ],
  fraud_services: ['podvod', 'fraud'],
};
export const violationLabels = (lang: Locale, codes: string[]) =>
  codes
    .map((code) => violations[code]?.[lang === 'sk' ? 0 : 1])
    .filter(Boolean)
    .join(', ');
