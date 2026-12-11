import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { startNewListing } from './newListingShortcut';
import { useQuery } from '@tanstack/react-query';
import { useCategories } from './api/catalog';
import type {
  ListingFields,
  ModerationCase,
  PriceAdvice,
} from './api/generated';
import {
  assistDraft,
  createDraft,
  readDraft,
  removeDraftPhoto,
  saveDraft,
  submitDraft,
  SupplyError,
  supplyRequest,
  uploadDraftPhoto,
  type SupplyDraft,
} from './api/supply';
import { FREE_CATEGORY_ID, taxonomyCategories } from './categoryTaxonomy';
import type { Lang } from './HomeChrome';
import { Glyph } from '../components/Glyph';
import { LanguageLabel } from './presentation';

const policyLabels: Record<Lang, Record<string, string>> = {
  en: {
    drugs: 'Illegal or controlled drugs',
    weapons: 'Firearms, ammunition or prohibited weapons',
    hazardous: 'Explosives or prohibited hazardous substances',
    illicit_goods: 'Stolen or counterfeit goods',
    fraud_services: 'Fraud or prohibited services',
    other: 'Other prohibited content',
  },
  sk: {
    drugs: 'Nelegálne alebo regulované drogy',
    weapons: 'Strelné zbrane, strelivo alebo zakázané zbrane',
    hazardous: 'Výbušniny alebo zakázané nebezpečné látky',
    illicit_goods: 'Kradnutý alebo falšovaný tovar',
    fraud_services: 'Podvod alebo zakázané služby',
    other: 'Iný zakázaný obsah',
  },
};

type ProhibitedRule =
  | 'controlled_drugs'
  | 'weapons'
  | 'explosives'
  | 'stolen_or_counterfeit'
  | 'forged_documents';

// Reasons shown with a prohibited-item decision. A law-based rule cites only
// provisions verified in the official Slovak collection of laws (slov-lex.sk);
// every other rule is presented as KAPO's own platform rule.
const prohibitedRules: Record<
  Lang,
  Record<ProhibitedRule, { reason: string; law?: string }>
> = {
  en: {
    controlled_drugs: {
      reason:
        'narcotic and psychotropic substances (for example cannabis, cocaine or MDMA) may only be handled with a permit from the Ministry of Health. Offering or selling them is a criminal offence in Slovakia.',
      law: 'Act No. 139/1998 Coll. on narcotic and psychotropic substances, § 4(1), (3) and (4) and Annex 1 (list of narcotic and psychotropic substances, including plants of the genus Cannabis); Criminal Code No. 300/2005 Coll., § 173(1) in conjunction with § 135b(2), under which trafficking includes offering and selling.',
    },
    weapons: {
      reason: 'real working firearms and live ammunition cannot be sold.',
    },
    explosives: {
      reason: 'explosives and dangerous substances cannot be sold.',
    },
    stolen_or_counterfeit: {
      reason: 'stolen and counterfeit goods cannot be sold.',
    },
    forged_documents: {
      reason:
        'forged identity documents and fraudulent services cannot be offered.',
    },
  },
  sk: {
    controlled_drugs: {
      reason:
        's omamnými a psychotropnými látkami (napríklad konopa, kokaín alebo MDMA) možno zaobchádzať len na základe povolenia ministerstva zdravotníctva. Ich ponuka alebo predaj je na Slovensku trestný čin.',
      law: 'Zákon č. 139/1998 Z. z. o omamných látkach, psychotropných látkach a prípravkoch, § 4 ods. 1, 3 a 4 a príloha č. 1 (zoznam omamných a psychotropných látok vrátane rastlín rodu Cannabis); Trestný zákon č. 300/2005 Z. z., § 173 ods. 1 v spojení s § 135b ods. 2, podľa ktorého obchodovanie zahŕňa aj ponuku a predaj.',
    },
    weapons: {
      reason: 'funkčné strelné zbrane a ostré strelivo sa nesmú predávať.',
    },
    explosives: {
      reason: 'výbušniny a nebezpečné látky sa nesmú predávať.',
    },
    stolen_or_counterfeit: {
      reason: 'kradnutý a falšovaný tovar sa nesmie predávať.',
    },
    forged_documents: {
      reason: 'falšované doklady a podvodné služby sa nesmú ponúkať.',
    },
  },
};

const copy = {
  en: {
    heading: 'Create listing',
    editHeading: 'Edit listing',
    back: 'My listings',
    item: 'Details',
    sale: 'Price and handover',
    missing: 'Complete this field.',
    invalid: 'Check this value.',
    titleExample: 'e.g. Bosch GSR 12V cordless drill',
    descriptionExample:
      'Condition, size, age, any defects and what is included.',
    photoGuide:
      'Up to 10 photos, the first one is the cover. JPEG, PNG or WebP up to 10 MB. You can also drag them here.',
    cover: 'Cover',
    remove: 'Remove photo',
    removeFailed: 'Could not remove the photo. Try again.',
    photoLimit: 'You can add up to 10 photos.',
    photoSkipped:
      'Some files were skipped. Use JPEG, PNG or WebP photos up to 10 MB.',
    uploading: 'Uploading',
    optional: 'optional',
    publish: 'Publish',
    publishAgain: 'Publish again',
    publishChanges: 'Publish changes',
    submitting: 'Publishing…',
    more: 'Create another listing',
    myListings: 'My listings',
    drafts: 'Saved drafts',
    start: 'New draft',
    untitled: 'Untitled draft',
    loading: 'Loading your listing…',
    openFailed: 'Could not open the listing. Try again.',
    editMissing: 'This listing is no longer available.',
    saveFailed: 'Could not save your changes. Select Save draft to retry.',
    submitFailed: 'Could not publish the listing. Try again.',
    refreshFailed: 'Could not load the latest version. Try again.',
    categoryFailed: 'Could not load categories.',
    categoriesLoading: 'Loading categories…',
    retry: 'Try again',
    priceError: 'Enter a price such as 25 or 25.90.',
    clearError: 'Enter a value for the field you cleared before saving.',
    photoInvalid: 'Choose a JPEG, PNG or WebP photo up to 10 MB.',
    uploadFailed:
      'A photo could not be uploaded. Select the missing photo again.',
    reviewFailed: 'Could not check the review status.',
    deliveryMethod: 'Handover',
    title: 'Title',
    description: 'Description',
    category: 'Category',
    pick: 'Choose a category',
    itemHint: 'A clear title and honest description help buyers decide.',
    saleHint: 'Set your price and how the buyer gets the item.',
    conditionRequired: 'Choose the item’s condition.',
    pickAttribute: 'Choose',
    yes: 'Yes',
    no: 'No',
    location: 'Location',
    locationExample: 'Town or city',
    price: 'Price',
    freePrice: 'Items in this category are given away for free.',
    condition: 'Condition',
    used: 'Used',
    fresh: 'New',
    shipping: 'Delivery',
    pickup: 'Local pickup',
    photos: 'Photos',
    upload: 'Add photos',
    addMore: 'Add',
    pendingPhoto: 'Checking…',
    rejectedPhoto: 'Rejected',
    save: 'Save draft',
    saved: 'Draft saved',
    savedShort: 'Draft saved',
    unsaved: 'Unsaved changes',
    notSaved: 'Draft not saved',
    saving: 'Saving…',
    conflict:
      'This draft changed elsewhere. Load its latest version to continue with the values entered here.',
    refresh: 'Load latest version',
    submitted: 'Submitted for moderation.',
    pending: 'Checking…',
    pendingTitle: 'Checking your listing',
    pendingBody: 'This usually takes a few seconds.',
    approvedTitle: 'Your listing is live',
    rejectedTitle: 'Your listing needs changes',
    rejectedBody: 'Edit the details and publish again.',
    moderationUnavailable:
      'We could not check this listing. Your draft is saved — publish again to retry.',
    prohibitedTitle: 'The listing was not published',
    prohibitedBody: 'Selling this type of item is prohibited on KAPO.',
    reasonLabel: 'Reason',
    legalBasisLabel: 'Legal basis',
    platformRuleLabel: 'KAPO platform rule',
    prohibitedFacts: (terms: string[]) =>
      `The decision is based on the text of your listing (${terms.map((term) => `“${term}”`).join(', ')}).`,
    prohibitedAutomated: (date: string) =>
      `The decision was made automatically on ${date} and applies to every attempt to publish this item.`,
    prohibitedRedress:
      'If you think the decision is wrong, you can contest it in court.',
    prohibitedRepeat:
      'This content has already been assessed as a prohibited item, so it was not published.',
    public: 'View listing',
    waitPhotos: 'Wait until your photos are checked.',
    addPhoto: 'Add at least one photo.',
    photoCheckFailed: 'Could not check the photos.',
    refreshPhotos: 'Refresh photos',
    suggestPrice: 'Suggest a price',
    aiWorking: 'Thinking…',
    aiNoPrice: 'Not enough similar listings to suggest a price yet.',
    aiUnavailable: 'Suggestions are unavailable right now.',
    aiFailed: 'Could not get suggestions. Try again.',
    aiLimit: 'Too many requests. Try again in a moment.',
    aiStale: 'The draft changed during the check. Try again.',
    lowEvidence: 'Based on your price — few similar listings so far.',
    missingCount: (count: number) =>
      count === 1
        ? '1 required field is missing'
        : `${count} required fields are missing`,
  },
  sk: {
    heading: 'Vytvoriť inzerát',
    editHeading: 'Upraviť inzerát',
    back: 'Moje inzeráty',
    item: 'Podrobnosti',
    sale: 'Cena a odovzdanie',
    missing: 'Vyplň toto pole.',
    invalid: 'Skontroluj túto hodnotu.',
    titleExample: 'Napr. aku vŕtačka Bosch GSR 12V',
    descriptionExample:
      'Stav, veľkosť, vek, prípadné chyby a čo je súčasťou balenia.',
    photoGuide:
      'Najviac 10 fotiek, prvá bude titulná. JPEG, PNG alebo WebP do 10 MB. Môžeš ich sem aj pretiahnuť.',
    cover: 'Titulná',
    remove: 'Odstrániť fotku',
    removeFailed: 'Fotku sa nepodarilo odstrániť. Skús to znova.',
    photoLimit: 'Môžeš pridať najviac 10 fotiek.',
    photoSkipped:
      'Niektoré súbory sme preskočili. Použi fotky JPEG, PNG alebo WebP do 10 MB.',
    uploading: 'Nahráva sa',
    optional: 'nepovinné',
    publish: 'Zverejniť',
    publishAgain: 'Zverejniť znova',
    publishChanges: 'Zverejniť zmeny',
    submitting: 'Zverejňuje sa…',
    more: 'Vytvoriť ďalší inzerát',
    myListings: 'Moje inzeráty',
    drafts: 'Uložené koncepty',
    start: 'Nový koncept',
    untitled: 'Koncept bez názvu',
    loading: 'Načítava sa inzerát…',
    openFailed: 'Inzerát sa nepodarilo otvoriť. Skús to znova.',
    editMissing: 'Tento inzerát už nie je dostupný.',
    saveFailed:
      'Zmeny sa nepodarilo uložiť. Vyber Uložiť koncept a skús to znova.',
    submitFailed: 'Inzerát sa nepodarilo zverejniť. Skús to znova.',
    refreshFailed: 'Aktuálnu verziu sa nepodarilo načítať. Skús to znova.',
    categoryFailed: 'Kategórie sa nepodarilo načítať.',
    categoriesLoading: 'Načítavajú sa kategórie…',
    retry: 'Skúsiť znova',
    priceError: 'Zadaj cenu, napríklad 25 alebo 25,90.',
    clearError: 'Pred uložením vyplň pole, ktoré si vymazal.',
    photoInvalid: 'Vyber fotku vo formáte JPEG, PNG alebo WebP do 10 MB.',
    uploadFailed: 'Fotku sa nepodarilo nahrať. Vyber chýbajúcu fotku znova.',
    reviewFailed: 'Stav kontroly sa nepodarilo načítať.',
    deliveryMethod: 'Odovzdanie',
    title: 'Názov',
    description: 'Opis',
    category: 'Kategória',
    pick: 'Vyber kategóriu',
    itemHint: 'Jasný názov a pravdivý opis pomôžu kupujúcim rozhodnúť sa.',
    saleHint: 'Nastav cenu a spôsob, akým kupujúci predmet získa.',
    conditionRequired: 'Vyber stav predmetu.',
    pickAttribute: 'Vyber',
    yes: 'Áno',
    no: 'Nie',
    location: 'Lokalita',
    locationExample: 'Mesto alebo obec',
    price: 'Cena',
    freePrice: 'V tejto kategórii daruješ predmet zadarmo.',
    condition: 'Stav',
    used: 'Použité',
    fresh: 'Nové',
    shipping: 'Doručenie',
    pickup: 'Osobný odber',
    photos: 'Fotografie',
    upload: 'Pridať fotky',
    addMore: 'Pridať',
    pendingPhoto: 'Kontroluje sa…',
    rejectedPhoto: 'Zamietnutá',
    save: 'Uložiť koncept',
    saved: 'Koncept je uložený',
    savedShort: 'Koncept je uložený',
    unsaved: 'Neuložené zmeny',
    notSaved: 'Koncept ešte nie je uložený',
    saving: 'Ukladá sa…',
    conflict:
      'Koncept sa medzitým zmenil. Načítaj aktuálnu verziu a pokračuj so zadanými hodnotami.',
    refresh: 'Načítať aktuálnu verziu',
    submitted: 'Odoslané na moderovanie.',
    pending: 'Kontroluje sa…',
    pendingTitle: 'Kontrolujeme tvoj inzerát',
    pendingBody: 'Zvyčajne to trvá niekoľko sekúnd.',
    approvedTitle: 'Inzerát je zverejnený',
    rejectedTitle: 'Inzerát potrebuje úpravy',
    rejectedBody: 'Uprav údaje a zverejni ho znova.',
    moderationUnavailable:
      'Inzerát sa nepodarilo skontrolovať. Koncept je uložený — zverejni ho znova.',
    prohibitedTitle: 'Inzerát nebol zverejnený',
    prohibitedBody: 'Predaj tohto druhu tovaru je na KAPO zakázaný.',
    reasonLabel: 'Dôvod',
    legalBasisLabel: 'Právny základ',
    platformRuleLabel: 'Pravidlo platformy KAPO',
    prohibitedFacts: (terms: string[]) =>
      `Rozhodnutie vychádza z textu tvojho inzerátu (${terms.map((term) => `„${term}“`).join(', ')}).`,
    prohibitedAutomated: (date: string) =>
      `Rozhodnutie bolo prijaté automaticky ${date} a platí pre každý pokus o zverejnenie tohto tovaru.`,
    prohibitedRedress:
      'Ak považuješ rozhodnutie za nesprávne, môžeš ho napadnúť na súde.',
    prohibitedRepeat:
      'Tento obsah už bol posúdený ako zakázaný tovar, preto nebol zverejnený.',
    public: 'Zobraziť inzerát',
    waitPhotos: 'Počkaj, kým sa fotky skontrolujú.',
    addPhoto: 'Pridaj aspoň jednu fotku.',
    photoCheckFailed: 'Stav fotiek sa nepodarilo načítať.',
    refreshPhotos: 'Obnoviť fotky',
    suggestPrice: 'Navrhnúť cenu',
    aiWorking: 'Premýšľam…',
    aiNoPrice: 'Na návrh ceny zatiaľ nie je dosť podobných ponúk.',
    aiUnavailable: 'Návrhy sú momentálne nedostupné.',
    aiFailed: 'Návrh sa nepodarilo získať. Skús to znova.',
    aiLimit: 'Príliš veľa požiadaviek. Skús to o chvíľu.',
    aiStale: 'Koncept sa počas kontroly zmenil. Skús to znova.',
    lowEvidence: 'Vychádza z tvojej ceny — podobných ponúk je zatiaľ málo.',
    missingCount: (count: number) =>
      count === 1
        ? 'Chýba 1 povinný údaj'
        : count < 5
          ? `Chýbajú ${count} povinné údaje`
          : `Chýba ${count} povinných údajov`,
  },
};

type Rule = { type: string; required: boolean };
const attributeLabels: Record<string, Record<Lang, string>> = {
  adjustable: { en: 'Adjustable', sk: 'Nastaviteľný' },
  brand: { en: 'Brand', sk: 'Značka' },
  color: { en: 'Color', sk: 'Farba' },
  material: { en: 'Material', sk: 'Materiál' },
  model: { en: 'Model', sk: 'Model' },
  size: { en: 'Size', sk: 'Veľkosť' },
  width_cm: { en: 'Width (cm)', sk: 'Šírka (cm)' },
};

function attributeLabel(name: string, lang: Lang) {
  const label = name.replaceAll('_', ' ');
  return (
    attributeLabels[name]?.[lang] ??
    label.charAt(0).toUpperCase() + label.slice(1)
  );
}

function validAttribute(value: unknown, rule: Rule) {
  if (value === undefined) return true;
  switch (rule.type) {
    case 'string':
      return typeof value === 'string' && value.trim().length > 0;
    case 'integer':
      return Number.isInteger(value);
    case 'boolean':
      return typeof value === 'boolean';
    default:
      return Number.isFinite(value);
  }
}

const pricePattern = /^(?:\d{1,12})(?:[.,]\d{1,2})?$/;
const textFields = ['title', 'description', 'location'] as const;
const photoTypes = ['image/jpeg', 'image/png', 'image/webp'];
const maxPhotos = 10;
const titleMax = 180;
const descriptionMax = 5000;

function draftFields(fields: ListingFields): ListingFields {
  const clean = { ...fields };
  for (const field of textFields) {
    const value = clean[field]?.trim();
    if (value) clean[field] = value;
    else delete clean[field];
  }
  return clean;
}

function fieldFingerprint(fields: unknown) {
  return JSON.stringify(fields, (_key, value: unknown) => {
    if (!value || typeof value !== 'object' || Array.isArray(value))
      return value;
    return Object.fromEntries(
      Object.entries(value).sort(([left], [right]) =>
        left.localeCompare(right),
      ),
    );
  });
}

function mergeDraftFields(
  original: ListingFields,
  local: ListingFields,
  latest: ListingFields,
): ListingFields {
  const normalized = draftFields(local);
  const keys = Object.keys(local) as (keyof ListingFields)[];
  const changed = keys.filter(
    (key) =>
      fieldFingerprint(normalized[key]) !== fieldFingerprint(original[key]),
  );
  const categoryFields = [
    'category_id',
    'attributes',
    'fulfillment_options',
  ] as const;
  const useLocalCategory =
    latest.category_id !== original.category_id &&
    categoryFields.some((key) => changed.includes(key));
  const retained = keys.filter(
    (key) =>
      changed.includes(key) ||
      (useLocalCategory && categoryFields.some((field) => field === key)),
  );
  return {
    ...latest,
    ...Object.fromEntries(retained.map((key) => [key, local[key]])),
  };
}

async function saveWithPhotoRefresh(
  draft: SupplyDraft,
  fields: ListingFields,
  confirmed: string[],
) {
  try {
    return await saveDraft(draft, fields, confirmed);
  } catch (error) {
    if (!(error instanceof SupplyError) || error.status !== 412) throw error;
    const latest = await readDraft(draft.id);
    if (
      fieldFingerprint(latest.proposed_fields) !==
        fieldFingerprint(draft.proposed_fields) ||
      JSON.stringify(latest.confirmed_fields) !==
        JSON.stringify(draft.confirmed_fields) ||
      latest.moderation?.revision_id !== draft.moderation?.revision_id
    )
      throw error;
    return saveDraft(latest, fields, confirmed);
  }
}

function attributeRules(value: Record<string, unknown> | undefined) {
  return Object.entries(value ?? {}).filter(
    (entry): entry is [string, Rule] => {
      const rule = entry[1];
      return Boolean(
        rule &&
        typeof rule === 'object' &&
        'type' in rule &&
        'required' in rule,
      );
    },
  );
}

function formatPrice(cents: number, lang: Lang) {
  return new Intl.NumberFormat(lang === 'sk' ? 'sk-SK' : 'en-IE', {
    style: 'currency',
    currency: 'EUR',
    minimumFractionDigits: cents % 100 ? 2 : 0,
  }).format(cents / 100);
}

function priceText(cents: number, lang: Lang) {
  const text = (cents / 100).toFixed(cents % 100 ? 2 : 0);
  return lang === 'sk' ? text.replace('.', ',') : text;
}

export function MarketplaceSellPage({
  lang,
  newDraftOperation,
  onBack,
}: {
  lang: Lang;
  newDraftOperation: string;
  onBack: () => void;
}) {
  return (
    <article className="sell-page">
      <DraftEditor
        key={newDraftOperation}
        newDraftOperation={newDraftOperation}
        lang={lang}
        onBack={onBack}
      />
    </article>
  );
}

/** The listing editor in edit mode: the existing draft with its photos. */
export function EditListingPage({
  lang,
  id,
  onBack,
}: {
  lang: Lang;
  id: string;
  onBack: () => void;
}) {
  const t = copy[lang];
  const draft = useQuery({
    queryKey: ['listing-edit', id],
    queryFn: () => readDraft(id),
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });
  return (
    <article className="sell-page">
      {draft.data ? (
        <DraftEditor
          key={draft.data.id}
          initial={draft.data}
          lang={lang}
          editing
          onBack={onBack}
        />
      ) : (
        <>
          <h1>{t.editHeading}</h1>
          {draft.isPending ? (
            <p role="status">{t.loading}</p>
          ) : (
            <>
              <p role="alert">
                {draft.error instanceof SupplyError &&
                draft.error.status === 404
                  ? t.editMissing
                  : t.openFailed}
              </p>
              <button type="button" onClick={onBack}>
                {t.back}
              </button>
            </>
          )}
        </>
      )}
    </article>
  );
}

type AssistState = {
  unavailable: boolean;
  attributes: { attribute: string; value: unknown }[];
  pricing: PriceAdvice[];
};

function DraftEditor({
  initial,
  newDraftOperation,
  lang,
  editing = false,
  onBack,
}: {
  initial?: SupplyDraft;
  newDraftOperation?: string;
  lang: Lang;
  editing?: boolean;
  onBack: () => void;
}) {
  const t = copy[lang];
  const categories = useCategories();
  const navigate = useNavigate();
  const [draft, setDraft] = useState<SupplyDraft>(
    initial ?? {
      id: '',
      version: 0,
      photos: [],
      proposed_fields: {},
      confirmed_fields: [],
      missing_required: [],
      pricing_advice: [],
      updated_at: '',
      confirmation_hash: '',
    },
  );
  const [localPhotos, setLocalPhotos] = useState<
    { id: string; file: File; derivative_url: string; state: 'local' }[]
  >([]);
  const [removedPhotos, setRemovedPhotos] = useState<string[]>([]);
  const previewUrls = useRef(new Set<string>());
  useEffect(() => {
    const urls = previewUrls.current;
    return () => {
      for (const url of urls) URL.revokeObjectURL(url);
      urls.clear();
    };
  }, []);
  const photos = [
    ...draft.photos.filter((photo) => !removedPhotos.includes(photo.id)),
    ...localPhotos,
  ];
  const [fields, setFields] = useState<ListingFields>(
    initial?.proposed_fields ?? {},
  );
  const [price, setPrice] = useState(
    initial?.proposed_fields.price
      ? priceText(initial.proposed_fields.price.amount_cents, lang)
      : '',
  );
  const [operation, setOperation] = useState<'save' | 'submit' | 'refresh'>();
  const busy = operation !== undefined;
  const [upload, setUpload] = useState<{ current: number; total: number }>();
  const [photoError, setPhotoError] = useState('');
  const [dragging, setDragging] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [attempted, setAttempted] = useState(false);
  const [focusInvalid, setFocusInvalid] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const [error, setError] = useState('');
  // Kept as a flag so the notice follows a later language switch.
  const [repeatBlocked, setRepeatBlocked] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [photoCheckFailed, setPhotoCheckFailed] = useState(false);
  const [assist, setAssist] = useState<AssistState>();
  const [assisting, setAssisting] = useState(false);
  const [assistError, setAssistError] = useState('');
  const saving = busy;
  const busyRef = useRef(false);
  const submitKey = useRef(crypto.randomUUID());
  const selected = categories.data?.find(
    (category) => category.id === fields.category_id,
  );
  const rules = attributeRules(selected?.attributes);
  const free = fields.category_id === FREE_CATEGORY_ID;
  const taxonomy = taxonomyCategories(categories.data, lang);
  useEffect(() => {
    headingRef.current?.focus();
  }, []);
  const dirty =
    fieldFingerprint(draftFields(fields)) !==
      fieldFingerprint(draft.proposed_fields) ||
    localPhotos.length > 0 ||
    removedPhotos.length > 0;
  const invalidPrice =
    (price !== '' || fields.price !== undefined) && !pricePattern.test(price);
  const clearedField = textFields.find(
    (field) => draft.proposed_fields[field] && !fields[field]?.trim(),
  );
  const invalidAttribute = rules.find(
    ([name, rule]) => !validAttribute(fields.attributes?.[name], rule),
  )?.[0];
  const pendingPhotos = photos.some((photo) => photo.state === 'pending');
  const review = useQuery({
    queryKey: ['listing-review', draft.moderation?.revision_id],
    enabled: Boolean(draft.moderation),
    queryFn: async () => {
      const active = draft.moderation!;
      const marketplace = (await readDraft(draft.id)).moderation;
      if (
        marketplace?.revision_id === active.revision_id &&
        marketplace.status === 'unavailable'
      ) {
        return {
          status: marketplace.status,
          detailsUnavailable: false,
        } as const;
      }
      const result = await supplyRequest<ModerationCase>(active.url).catch(
        () => null,
      );
      return {
        ...result,
        detailsUnavailable: !result,
        status:
          marketplace?.revision_id === active.revision_id
            ? marketplace.status
            : active.status,
      };
    },
    refetchInterval: (query) =>
      !query.state.data?.detailsUnavailable &&
      ['approved', 'rejected', 'prohibited', 'unavailable'].includes(
        query.state.data?.status ?? '',
      )
        ? false
        : 3000,
    refetchIntervalInBackground: true,
    retry: false,
  });

  function clearFieldErrors(...keys: string[]) {
    setFieldErrors((previous) =>
      Object.fromEntries(
        Object.entries(previous).filter(
          ([field]) =>
            !keys.some((key) => field === key || field.startsWith(key + '.')),
        ),
      ),
    );
  }

  function showFieldErrors(errors: Record<string, string>) {
    setFieldErrors(errors);
    setFocusInvalid(true);
  }

  useEffect(() => {
    if (!focusInvalid || saving) return;
    const target = formRef.current?.querySelector<HTMLElement>(
      '[aria-invalid="true"]',
    );
    target?.focus({ preventScroll: true });
    (target?.closest('.le-field, .le-card') ?? target)?.scrollIntoView({
      block: 'center',
      behavior: 'smooth',
    });
    setFocusInvalid(false);
  }, [focusInvalid, saving]);

  function update(patch: Partial<ListingFields>, ...changedFields: string[]) {
    clearFieldErrors(
      ...(changedFields.length ? changedFields : Object.keys(patch)),
    );
    setFields((previous) => ({ ...previous, ...patch }));
    submitKey.current = crypto.randomUUID();
  }

  async function action(
    kind: NonNullable<typeof operation>,
    work: () => Promise<void>,
    failure: string,
  ) {
    if (busyRef.current) return;
    busyRef.current = true;
    setOperation(kind);
    setError('');
    setPhotoError('');
    setRepeatBlocked(false);
    try {
      await work();
    } catch (issue) {
      if (issue instanceof SupplyError && issue.status === 412) {
        setConflict(true);
        setError(t.conflict);
      } else if (
        issue instanceof SupplyError &&
        issue.code === 'LISTING_PROHIBITED'
      ) {
        setError('');
        setRepeatBlocked(true);
      } else if (issue instanceof SupplyError && issue.fields.length) {
        showFieldErrors(
          Object.fromEntries(issue.fields.map((field) => [field, t.invalid])),
        );
      } else {
        setError(failure);
      }
    } finally {
      busyRef.current = false;
      setOperation(undefined);
    }
  }

  async function persist(confirmed: string[] = []) {
    let current = draft.id ? draft : await createDraft(newDraftOperation);
    setDraft(current);
    for (const id of removedPhotos) {
      if (current.photos.some((photo) => photo.id === id)) {
        current = await removeDraftPhoto(current, id);
        setDraft(current);
      }
      setRemovedPhotos((ids) => ids.filter((photoId) => photoId !== id));
    }
    try {
      for (const [index, photo] of localPhotos.entries()) {
        setUpload({ current: index + 1, total: localPhotos.length });
        try {
          await uploadDraftPhoto(current.id, photo.file);
        } catch (issue) {
          setPhotoError(
            issue instanceof SupplyError && issue.code === 'INVALID_UPLOAD'
              ? t.photoInvalid
              : issue instanceof SupplyError && issue.code === 'PHOTO_LIMIT'
                ? t.photoLimit
                : t.uploadFailed,
          );
          throw issue;
        }
        releasePreview(photo.derivative_url);
        setLocalPhotos((items) => items.filter((item) => item.id !== photo.id));
      }
    } finally {
      setUpload(undefined);
      if (localPhotos.length) {
        current = await readDraft(current.id);
        setDraft(current);
      }
    }
    const next = await saveWithPhotoRefresh(
      current,
      draftFields(fields),
      confirmed,
    );
    setDraft(next);
    return next;
  }

  function releasePreview(url: string) {
    URL.revokeObjectURL(url);
    previewUrls.current.delete(url);
  }

  useEffect(() => {
    if (!pendingPhotos || saving || conflict || photoCheckFailed) return;
    let running = true;
    const timer = window.setTimeout(() => {
      void readDraft(draft.id)
        .then((next) => {
          if (running) setDraft(next);
        })
        .catch(() => {
          if (running) setPhotoCheckFailed(true);
        });
    }, 1800);
    return () => {
      running = false;
      window.clearTimeout(timer);
    };
  }, [draft, pendingPhotos, saving, conflict, photoCheckFailed]);

  const moderationStatus = review.data?.status ?? draft.moderation?.status;
  const inReview =
    moderationStatus === 'pending' || moderationStatus === 'review_required';
  const cover = photos.find(
    (photo) => photo.state === 'validated' || photo.state === 'local',
  );
  // Offered before a category is chosen; the category then narrows the modes.
  const fulfillment = (
    selected?.fulfillment_options ?? ['pickup', 'shipping']
  ).filter((mode) => mode === 'pickup' || mode === 'shipping');
  const photoRoom = maxPhotos - photos.length;
  const photoLocked = saving || conflict;

  function saveError() {
    if (invalidPrice) {
      showFieldErrors({ price: t.priceError });
      return true;
    }
    if (clearedField) {
      showFieldErrors({ [clearedField]: t.clearError });
      return true;
    }
    if (invalidAttribute) {
      showFieldErrors({ [`attributes.${invalidAttribute}`]: t.invalid });
      return true;
    }
    return false;
  }

  function requiredErrors() {
    const errors: Record<string, string> = {};
    if (pendingPhotos || !cover) {
      errors.photos = pendingPhotos ? t.waitPhotos : t.addPhoto;
    }
    for (const field of textFields) {
      if (!fields[field]?.trim()) errors[field] = t.missing;
    }
    if (!selected)
      errors.category_id = categories.isError ? t.categoryFailed : t.missing;
    if (!fields.condition) errors.condition = t.conditionRequired;
    if (!fields.price || invalidPrice)
      errors.price = invalidPrice ? t.priceError : t.missing;
    if (!fulfillment.some((mode) => fields.fulfillment_options?.includes(mode)))
      errors.fulfillment_options = t.missing;
    for (const [name, rule] of rules) {
      const value = fields.attributes?.[name];
      const key = `attributes.${name}`;
      if (rule.required && (value === undefined || value === ''))
        errors[key] = t.missing;
      else if (!validAttribute(value, rule)) errors[key] = t.invalid;
    }
    return errors;
  }

  function submit() {
    if (busyRef.current || conflict || inReview) return;
    setAttempted(true);
    const errors = requiredErrors();
    if (Object.keys(errors).length) {
      showFieldErrors(errors);
      return;
    }
    setFieldErrors({});
    void action(
      'submit',
      async () => {
        const confirmed = [
          'price',
          ...Object.keys(fields.attributes ?? {}).map(
            (key) => `attributes.${key}`,
          ),
        ];
        let current = await persist(confirmed);
        // Newly uploaded photos are checked asynchronously before moderation.
        for (
          let checks = 0;
          checks < 5 &&
          current.photos.some((photo) => photo.state === 'pending');
          checks++
        ) {
          await new Promise((resolve) => window.setTimeout(resolve, 1000));
          current = await readDraft(current.id);
          setDraft(current);
        }
        if (current.missing_required.length) {
          showFieldErrors(
            Object.fromEntries(
              current.missing_required.map((field) => [
                field,
                field === 'photos' ? t.addPhoto : t.missing,
              ]),
            ),
          );
          return;
        }
        const result = await submitDraft(current, submitKey.current);
        submitKey.current = crypto.randomUUID();
        setDraft({
          ...current,
          moderation: {
            revision_id: result.id,
            status: 'pending',
            url: result.status_url,
          },
        });
        formRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' });
      },
      t.submitFailed,
    );
  }

  function uploadFiles(selection: File[]) {
    if (!selection.length || photoLocked) return;
    const valid = selection.filter(
      (file) =>
        photoTypes.includes(file.type) &&
        file.size > 0 &&
        file.size <= 10 * 1024 * 1024,
    );
    const files = valid.slice(0, Math.max(photoRoom, 0));
    const notice =
      photoRoom <= 0 || valid.length > files.length
        ? t.photoLimit
        : valid.length < selection.length
          ? t.photoSkipped
          : '';
    if (!files.length) {
      setPhotoError(notice || t.photoInvalid);
      return;
    }
    clearFieldErrors('photos');
    submitKey.current = crypto.randomUUID();
    const additions = files.map((file) => {
      const url = URL.createObjectURL(file);
      previewUrls.current.add(url);
      return {
        id: crypto.randomUUID(),
        file,
        derivative_url: url,
        state: 'local' as const,
      };
    });
    setLocalPhotos((items) => [...items, ...additions]);
    setPhotoError(notice);
  }

  function chooseCategory(id: string) {
    const category = categories.data?.find((item) => item.id === id);
    const nextRules = attributeRules(category?.attributes);
    const attributes = Object.fromEntries(
      nextRules
        .filter(
          ([name, rule]) =>
            rules.some(
              ([previous, definition]) =>
                previous === name && definition.type === rule.type,
            ) && fields.attributes?.[name] !== undefined,
        )
        .map(([name]) => [name, fields.attributes?.[name]]),
    );
    if (id === FREE_CATEGORY_ID) setPrice('0');
    update({
      category_id: id,
      ...(id === FREE_CATEGORY_ID && {
        price: { currency: 'EUR', amount_cents: 0 },
      }),
      attributes,
      fulfillment_options: (fields.fulfillment_options ?? []).filter((mode) =>
        category?.fulfillment_options.includes(mode),
      ),
    });
  }

  function setAttribute(name: string, value: unknown) {
    const field = `attributes.${name}`;
    const attributes = { ...fields.attributes };
    if (value === undefined) delete attributes[name];
    else attributes[name] = value;
    update({ attributes }, field, 'attributes');
  }

  function changePrice(raw: string) {
    setPrice(raw);
    clearFieldErrors('price');
    if (pricePattern.test(raw)) {
      update({
        price: {
          currency: 'EUR',
          amount_cents: Math.round(Number(raw.replace(',', '.')) * 100),
        },
      });
    } else {
      if (!raw && !draft.proposed_fields.price) {
        setFields((current) => {
          const next = { ...current };
          delete next.price;
          return next;
        });
      }
    }
  }

  const assistMessage = [fields.title?.trim(), fields.description?.trim()]
    .filter(Boolean)
    .join('\n\n')
    .slice(0, 5000);

  async function askAssistant() {
    if (busyRef.current || assisting || conflict || !assistMessage) return;
    if (saveError()) return;
    setAssisting(true);
    setAssistError('');
    try {
      const answer = await assistDraft(
        {
          ...draft,
          photos: draft.photos.filter(
            (photo) => !removedPhotos.includes(photo.id),
          ),
        },
        assistMessage,
        lang,
        draftFields(fields),
      );
      setAssist({
        unavailable: !answer.assistant?.analysis_available,
        attributes: answer.assistant?.attributes ?? [],
        pricing: answer.pricing_advice ?? [],
      });
    } catch (issue) {
      setAssistError(
        issue instanceof SupplyError && issue.status === 412
          ? t.aiStale
          : issue instanceof SupplyError && issue.status === 429
            ? t.aiLimit
            : t.aiFailed,
      );
    } finally {
      setAssisting(false);
    }
  }

  function attributeDisplay(value: unknown) {
    if (typeof value === 'boolean') return value ? t.yes : t.no;
    return String(value);
  }

  const attributeSuggestions = (assist?.attributes ?? []).filter((suggestion) =>
    rules.some(([name]) => name === suggestion.attribute),
  );
  const priceStrategies = assist?.pricing.flatMap((advice) =>
    advice.strategies.map((strategy) => ({
      ...strategy,
      low: advice.confidence === 'low',
    })),
  );

  function validation(field: string, hint?: string) {
    const invalid = Boolean(fieldErrors[field]);
    return {
      'aria-invalid': invalid || undefined,
      'aria-describedby':
        [hint, invalid ? `listing-error-${field}` : undefined]
          .filter(Boolean)
          .join(' ') || undefined,
    };
  }

  function fieldError(field: string) {
    return (
      fieldErrors[field] && (
        <p className="le-error" id={`listing-error-${field}`}>
          {fieldErrors[field]}
        </p>
      )
    );
  }

  function mark() {
    return (
      <span className="le-required" aria-hidden="true">
        {' '}
        *
      </span>
    );
  }

  function counter(length: number, max: number) {
    if (length < max * 0.8) return null;
    return (
      <span className="le-meta" aria-hidden="true">
        {length}/{max}
      </span>
    );
  }

  function navigateFromEditor(destination: () => void) {
    if (!busyRef.current) destination();
  }

  const missingCount = Object.keys(requiredErrors()).length;
  const selectedCategory = taxonomy.some(
    (item) => item.category && item.category.id === fields.category_id,
  );
  const saveState =
    operation === 'submit'
      ? t.submitting
      : operation === 'save'
        ? t.saving
        : dirty || conflict
          ? t.unsaved
          : draft.id
            ? t.savedShort
            : t.notSaved;
  const publishLabel =
    operation === 'submit'
      ? t.submitting
      : inReview
        ? t.pending
        : moderationStatus === 'rejected' || moderationStatus === 'unavailable'
          ? t.publishAgain
          : moderationStatus === 'approved'
            ? t.publishChanges
            : t.publish;

  let moderationCard: ReactNode = null;
  if (draft.moderation && moderationStatus) {
    const tone =
      moderationStatus === 'approved'
        ? 'ok'
        : moderationStatus === 'rejected' ||
            moderationStatus === 'prohibited' ||
            moderationStatus === 'unavailable'
          ? 'error'
          : 'info';
    const prohibition =
      moderationStatus === 'prohibited' &&
      review.data &&
      'prohibition' in review.data
        ? review.data.prohibition
        : undefined;
    const rule = prohibition ? prohibitedRules[lang][prohibition.rule] : null;
    const prohibitedNotice = (
      <>
        <p>{t.prohibitedBody}</p>
        {rule && prohibition && (
          <>
            <p>
              <strong>{t.reasonLabel}:</strong>{' '}
              {prohibition.basis === 'platform'
                ? `${t.platformRuleLabel} — ${rule.reason}`
                : rule.reason}
            </p>
            {prohibition.basis === 'law' && rule.law && (
              <p>
                <strong>{t.legalBasisLabel}:</strong> {rule.law}
              </p>
            )}
            {prohibition.matched.length > 0 && (
              <p>{t.prohibitedFacts(prohibition.matched)}</p>
            )}
            {prohibition.automated && (
              <p>
                {t.prohibitedAutomated(
                  new Date(prohibition.decided_at).toLocaleString(
                    lang === 'sk' ? 'sk-SK' : 'en-GB',
                    { dateStyle: 'medium', timeStyle: 'short' },
                  ),
                )}
              </p>
            )}
            <p>{t.prohibitedRedress}</p>
          </>
        )}
      </>
    );
    const reason =
      (moderationStatus === 'rejected' ||
        moderationStatus === 'review_required') &&
      review.data &&
      'reason' in review.data &&
      review.data.reason;
    moderationCard = (
      <section className="le-status" data-tone={tone} aria-live="polite">
        <span className="le-status-icon" aria-hidden="true">
          {tone === 'info' ? (
            <span className="spinner" />
          ) : (
            <Glyph name={tone === 'ok' ? 'check' : 'close'} />
          )}
        </span>
        <div className="le-status-body">
          <h2>
            {inReview
              ? t.pendingTitle
              : moderationStatus === 'approved'
                ? t.approvedTitle
                : moderationStatus === 'rejected'
                  ? t.rejectedTitle
                  : moderationStatus === 'prohibited'
                    ? t.prohibitedTitle
                    : t.moderationUnavailable}
          </h2>
          {inReview && <p>{t.pendingBody}</p>}
          {moderationStatus === 'rejected' && <p>{t.rejectedBody}</p>}
          {moderationStatus === 'prohibited' && prohibitedNotice}
          {reason && <p>{reason}</p>}
          {moderationStatus === 'rejected' &&
            review.data &&
            'violations' in review.data &&
            Boolean(review.data.violations?.length) && (
              <ul>
                {review.data.violations?.map((code, index) => (
                  <li key={index}>{policyLabels[lang][code] ?? code}</li>
                ))}
              </ul>
            )}
          {moderationStatus !== 'pending' &&
            moderationStatus !== 'approved' &&
            moderationStatus !== 'prohibited' &&
            review.data &&
            'suggested_changes' in review.data &&
            Boolean(review.data.suggested_changes?.length) && (
              <ul>
                {review.data.suggested_changes?.map((change, index) => (
                  <li key={index}>{change}</li>
                ))}
              </ul>
            )}
          {(review.isError ||
            (moderationStatus !== 'pending' &&
              moderationStatus !== 'approved' &&
              review.data &&
              'detailsUnavailable' in review.data &&
              review.data.detailsUnavailable)) && (
            <p role="alert">
              {t.reviewFailed}{' '}
              <button
                className="le-link"
                type="button"
                onClick={() => void review.refetch()}
              >
                {t.retry}
              </button>
            </p>
          )}
        </div>
        <div className="le-status-actions">
          {moderationStatus === 'approved' && (
            <Link
              className="button button-primary button-lg"
              to={`/listings/${draft.id}`}
            >
              {t.public}
            </Link>
          )}
          {!inReview && (
            <button
              className="button button-lg"
              type="button"
              disabled={saving}
              onClick={() =>
                navigateFromEditor(() => navigate(startNewListing()))
              }
            >
              {t.more}
            </button>
          )}
        </div>
      </section>
    );
  }

  return (
    <form
      className="listing-editor"
      ref={formRef}
      onSubmit={(event) => event.preventDefault()}
      noValidate
      aria-busy={assisting}
    >
      <header className="le-header">
        <h1 ref={headingRef} tabIndex={-1}>
          <LanguageLabel
            lang={lang}
            sk={editing ? copy.sk.editHeading : copy.sk.heading}
            en={editing ? copy.en.editHeading : copy.en.heading}
          />
        </h1>
        <button
          className="le-back"
          type="button"
          disabled={saving}
          onClick={() => navigateFromEditor(onBack)}
        >
          <span aria-hidden="true">←</span> {t.back}
        </button>
      </header>

      {moderationCard}

      <fieldset className="le-fieldset" disabled={busy}>
        <div className="le-form">
          <section
            className="le-col le-media"
            aria-labelledby="listing-photos"
            data-dragging={dragging || undefined}
            onDragOver={(event) => {
              if (photoLocked || photoRoom <= 0) return;
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={(event) => {
              if (!event.currentTarget.contains(event.relatedTarget as Node))
                setDragging(false);
            }}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              uploadFiles(Array.from(event.dataTransfer.files));
            }}
          >
            <div className="le-label-row">
              <h2 id="listing-photos" className="le-label">
                {t.photos}
                {mark()}
              </h2>
              {photos.length > 0 && (
                <span className="le-meta">
                  {photos.length}/{maxPhotos}
                </span>
              )}
            </div>
            <div className="le-media-body">
              <div
                className="le-gallery"
                data-empty={photos.length === 0 || undefined}
              >
                {photos.map((photo, index) => (
                  <div
                    className="le-thumb"
                    data-state={photo.state}
                    key={photo.id}
                    style={
                      index === 0 && photo.derivative_url
                        ? ({
                            '--le-photo': `url("${photo.derivative_url.replace(/["\\\s]/g, encodeURIComponent)}")`,
                          } as CSSProperties)
                        : undefined
                    }
                  >
                    {photo.derivative_url ? (
                      <img
                        src={photo.derivative_url}
                        alt={`${t.photos} ${index + 1}`}
                      />
                    ) : (
                      <span className="le-thumb-state">
                        {photo.state === 'rejected' ? (
                          t.rejectedPhoto
                        ) : (
                          <>
                            <span className="spinner" aria-hidden="true" />
                            {t.pendingPhoto}
                          </>
                        )}
                      </span>
                    )}
                    {photo.id === cover?.id && (
                      <span className="le-cover">{t.cover}</span>
                    )}
                    <button
                      className="le-thumb-remove"
                      type="button"
                      aria-label={`${t.remove} ${index + 1}`}
                      title={t.remove}
                      disabled={photoLocked}
                      onClick={() => {
                        if (photo.state === 'local') {
                          releasePreview(photo.derivative_url);
                          setLocalPhotos((items) =>
                            items.filter((item) => item.id !== photo.id),
                          );
                        } else {
                          setRemovedPhotos((ids) => [...ids, photo.id]);
                        }
                        clearFieldErrors('photos');
                        submitKey.current = crypto.randomUUID();
                        requestAnimationFrame(() =>
                          document
                            .getElementById('listing-photo-input')
                            ?.focus(),
                        );
                      }}
                    >
                      <Glyph name="close" />
                    </button>
                  </div>
                ))}
                {photoRoom > 0 && (
                  <label className="le-drop">
                    <input
                      id="listing-photo-input"
                      aria-label={t.upload}
                      {...validation('photos', 'listing-photo-guide')}
                      type="file"
                      accept={photoTypes.join(',')}
                      multiple
                      disabled={photoLocked}
                      onChange={(event) => {
                        const files = Array.from(event.target.files ?? []);
                        event.target.value = '';
                        uploadFiles(files);
                      }}
                    />
                    <span className="le-drop-face" aria-hidden="true">
                      {upload ? (
                        <>
                          <span className="spinner" />
                          <span>
                            {upload.current}/{upload.total}
                          </span>
                        </>
                      ) : (
                        <>
                          <Glyph name={photos.length ? 'plus' : 'camera'} />
                          <strong>
                            {photos.length ? t.addMore : t.upload}
                          </strong>
                        </>
                      )}
                    </span>
                  </label>
                )}
              </div>
              {upload && (
                <div className="le-upload-progress">
                  <span>
                    {t.uploading} {upload.current}/{upload.total}
                  </span>
                  <progress
                    value={upload.current - 1}
                    max={upload.total}
                    aria-label={t.uploading}
                  />
                </div>
              )}
              {fieldError('photos')}
              {photoError && (
                <p className="le-error" role="alert">
                  {photoError}
                </p>
              )}
              {photoCheckFailed && (
                <p className="le-error" role="alert">
                  {t.photoCheckFailed}{' '}
                  <button
                    className="le-link"
                    type="button"
                    disabled={saving}
                    onClick={() =>
                      void action(
                        'refresh',
                        async () => {
                          setDraft(await readDraft(draft.id));
                          setPhotoCheckFailed(false);
                        },
                        t.photoCheckFailed,
                      )
                    }
                  >
                    {t.refreshPhotos}
                  </button>
                </p>
              )}
              <p id="listing-photo-guide" className="le-hint">
                {t.photoGuide}
              </p>
            </div>
          </section>

          <section className="le-col le-details" aria-label={t.item}>
            <div className="le-grid">
              <div className="le-field le-span">
                <div className="le-label-row">
                  <label htmlFor="listing-title">
                    {t.title}
                    {mark()}
                  </label>
                  {counter(fields.title?.length ?? 0, titleMax)}
                </div>
                <input
                  id="listing-title"
                  {...validation('title')}
                  required
                  maxLength={titleMax}
                  autoComplete="off"
                  placeholder={t.titleExample}
                  value={fields.title ?? ''}
                  onChange={(e) => update({ title: e.target.value })}
                />
                {fieldError('title')}
              </div>
              <div className="le-field le-span">
                <label htmlFor="listing-category">
                  {t.category}
                  {mark()}
                </label>
                <select
                  id="listing-category"
                  {...validation('category_id')}
                  required
                  disabled={categories.isPending}
                  value={selectedCategory ? fields.category_id : ''}
                  onChange={(e) => chooseCategory(e.target.value)}
                >
                  <option value="" disabled>
                    {categories.isPending ? t.categoriesLoading : t.pick}
                  </option>
                  {taxonomy.map(({ image, label, category }) =>
                    category ? (
                      <option key={image} value={category.id}>
                        {label}
                      </option>
                    ) : null,
                  )}
                </select>
                {fieldError('category_id')}
                {categories.isError && (
                  <p role="alert" className="le-error">
                    {t.categoryFailed}{' '}
                    <button
                      className="le-link"
                      type="button"
                      onClick={() => void categories.refetch()}
                    >
                      {t.retry}
                    </button>
                  </p>
                )}
              </div>
              <fieldset className="le-field">
                <legend>
                  {t.condition}
                  {mark()}
                </legend>
                <div className="le-segments">
                  {(['new', 'used'] as const).map((condition) => (
                    <label className="le-segment" key={condition}>
                      <input
                        type="radio"
                        name="condition"
                        id={`listing-condition-${condition}`}
                        value={condition}
                        required
                        checked={fields.condition === condition}
                        {...validation('condition')}
                        onChange={() => update({ condition })}
                      />
                      <span>{condition === 'used' ? t.used : t.fresh}</span>
                    </label>
                  ))}
                </div>
                {fieldError('condition')}
              </fieldset>
              {fulfillment.length > 0 && (
                <fieldset className="le-field">
                  <legend>
                    {t.deliveryMethod}
                    {mark()}
                  </legend>
                  <div className="le-segments le-segments-multi">
                    {fulfillment.map((mode, index) => (
                      <label className="le-segment" key={mode}>
                        <input
                          type="checkbox"
                          id={`listing-fulfillment-${mode}`}
                          {...(index === 0
                            ? validation('fulfillment_options')
                            : {})}
                          checked={
                            fields.fulfillment_options?.includes(mode) ?? false
                          }
                          onChange={(e) => {
                            const current = fields.fulfillment_options ?? [];
                            update({
                              fulfillment_options: e.target.checked
                                ? [...current, mode]
                                : current.filter((value) => value !== mode),
                            });
                          }}
                        />
                        <span>
                          <Glyph name="check" />
                          {mode === 'pickup' ? t.pickup : t.shipping}
                        </span>
                      </label>
                    ))}
                  </div>
                  {fieldError('fulfillment_options')}
                </fieldset>
              )}
              {rules.length > 0 && (
                <>
                  {rules.map(([name, rule], index) => {
                    const field = `attributes.${name}`;
                    const id = `listing-${field}`;
                    const error =
                      fieldErrors.attributes && index === 0
                        ? 'attributes'
                        : field;
                    const value = String(fields.attributes?.[name] ?? '');
                    return (
                      <div className="le-field" key={name}>
                        <label htmlFor={id}>
                          {attributeLabel(name, lang)}
                          {rule.required ? (
                            mark()
                          ) : (
                            <span className="le-optional"> · {t.optional}</span>
                          )}
                        </label>
                        {rule.type === 'boolean' ? (
                          <select
                            id={id}
                            {...validation(error)}
                            required={rule.required}
                            value={value}
                            onChange={(e) =>
                              setAttribute(
                                name,
                                e.target.value
                                  ? e.target.value === 'true'
                                  : undefined,
                              )
                            }
                          >
                            <option value="">{t.pickAttribute}</option>
                            <option value="true">{t.yes}</option>
                            <option value="false">{t.no}</option>
                          </select>
                        ) : (
                          <input
                            id={id}
                            {...validation(error)}
                            required={rule.required}
                            type={rule.type === 'string' ? 'text' : 'number'}
                            inputMode={
                              rule.type === 'integer'
                                ? 'numeric'
                                : rule.type === 'string'
                                  ? undefined
                                  : 'decimal'
                            }
                            maxLength={rule.type === 'string' ? 180 : undefined}
                            step={rule.type === 'integer' ? '1' : 'any'}
                            value={value}
                            onChange={(e) => {
                              const raw = e.target.value;
                              setAttribute(
                                name,
                                !raw
                                  ? undefined
                                  : rule.type === 'string'
                                    ? raw
                                    : Number(raw),
                              );
                            }}
                          />
                        )}
                        {fieldError(error)}
                      </div>
                    );
                  })}
                  {attributeSuggestions.length > 0 && (
                    <div className="le-suggest" aria-live="polite">
                      {attributeSuggestions.map((suggestion) => {
                        const used =
                          fields.attributes?.[suggestion.attribute] ===
                          suggestion.value;
                        return (
                          <button
                            key={suggestion.attribute}
                            type="button"
                            className="le-pill"
                            aria-pressed={used}
                            disabled={used}
                            onClick={() =>
                              setAttribute(
                                suggestion.attribute,
                                suggestion.value,
                              )
                            }
                          >
                            {used ? (
                              <Glyph name="check" />
                            ) : (
                              <Glyph name="plus" />
                            )}
                            {attributeLabel(suggestion.attribute, lang)}:{' '}
                            {attributeDisplay(suggestion.value)}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </>
              )}
            </div>
            <div className="le-field le-description">
              <div className="le-label-row">
                <label htmlFor="listing-description">
                  {t.description}
                  {mark()}
                </label>
                {counter(fields.description?.length ?? 0, descriptionMax)}
              </div>
              <textarea
                id="listing-description"
                {...validation('description')}
                required
                maxLength={descriptionMax}
                rows={4}
                placeholder={t.descriptionExample}
                value={fields.description ?? ''}
                onChange={(e) => update({ description: e.target.value })}
              />
              {fieldError('description')}
            </div>
            <div className="le-grid">
              <div className="le-field">
                <div className="le-label-row">
                  <label htmlFor={free ? undefined : 'listing-price'}>
                    {t.price}
                    {mark()}
                  </label>
                  {assistMessage && !free && (
                    <button
                      className="le-link le-ai-link"
                      type="button"
                      disabled={assisting || saving || conflict}
                      onClick={() => void askAssistant()}
                    >
                      {assisting && (
                        <span className="spinner" aria-hidden="true" />
                      )}
                      {assisting ? t.aiWorking : t.suggestPrice}
                    </button>
                  )}
                </div>
                {free ? (
                  <p className="le-free-price">
                    <strong>{formatPrice(0, lang)}</strong>
                    <span className="le-hint">{t.freePrice}</span>
                  </p>
                ) : (
                  <div className="le-affix">
                    <input
                      id="listing-price"
                      {...validation('price')}
                      required
                      inputMode="decimal"
                      autoComplete="off"
                      placeholder="0"
                      value={price}
                      onChange={(e) => changePrice(e.target.value.trim())}
                      onBlur={() => {
                        if (fields.price && pricePattern.test(price))
                          setPrice(priceText(fields.price.amount_cents, lang));
                        else if (price && !pricePattern.test(price))
                          setFieldErrors((previous) => ({
                            ...previous,
                            price: t.priceError,
                          }));
                      }}
                    />
                    <span aria-hidden="true">€</span>
                  </div>
                )}
                {fieldError('price')}
              </div>
              <div className="le-field">
                <label htmlFor="listing-location">
                  {t.location}
                  {mark()}
                </label>
                <input
                  id="listing-location"
                  {...validation('location')}
                  required
                  maxLength={100}
                  autoComplete="address-level2"
                  placeholder={t.locationExample}
                  value={fields.location ?? ''}
                  onChange={(e) => update({ location: e.target.value })}
                />
                {fieldError('location')}
              </div>
              <div aria-live="polite" className="le-ai-result le-span">
                {assistError && (
                  <p className="le-error" role="alert">
                    {assistError}
                  </p>
                )}
                {assist && !assistError && !priceStrategies?.length && (
                  <p className="le-hint">
                    {assist.unavailable ? t.aiUnavailable : t.aiNoPrice}
                  </p>
                )}
                {!free && priceStrategies && priceStrategies.length > 0 && (
                  <div className="le-price-options">
                    {priceStrategies.map((option) => (
                      <button
                        key={option.label}
                        type="button"
                        className="le-price-option"
                        aria-pressed={
                          fields.price?.amount_cents ===
                          option.price.amount_cents
                        }
                        title={option.rationale}
                        onClick={() =>
                          changePrice(
                            priceText(option.price.amount_cents, lang),
                          )
                        }
                      >
                        <span>{option.label}</span>
                        <strong>
                          {formatPrice(option.price.amount_cents, lang)}
                        </strong>
                      </button>
                    ))}
                  </div>
                )}
                {priceStrategies?.some((option) => option.low) && (
                  <p className="le-hint">{t.lowEvidence}</p>
                )}
              </div>
            </div>
          </section>
        </div>
      </fieldset>

      <footer className="le-footer">
        {(error || repeatBlocked) && (
          <p className="le-error" role="alert">
            {error || t.prohibitedRepeat}
          </p>
        )}
        {Object.keys(fieldErrors).some(
          (field) =>
            ![
              'photos',
              'title',
              'description',
              'category_id',
              'condition',
              'location',
              'price',
              'fulfillment_options',
              'attributes',
            ].includes(field) &&
            !rules.some(([name]) => `attributes.${name}` === field),
        ) && (
          <p className="le-error" role="alert">
            {t.invalid}
          </p>
        )}
        <div className="le-footer-row">
          <p
            className="le-footer-status"
            data-error={(attempted && missingCount > 0) || undefined}
            role="status"
          >
            {attempted && missingCount > 0 && !saving
              ? t.missingCount(missingCount)
              : saveState}
          </p>
          <div className="le-footer-actions">
            {conflict ? (
              <button
                className="button button-lg"
                type="button"
                disabled={busy}
                onClick={() =>
                  void action(
                    'refresh',
                    async () => {
                      const latest = await readDraft(draft.id);
                      const merged = mergeDraftFields(
                        draft.proposed_fields,
                        fields,
                        latest.proposed_fields,
                      );
                      if (!invalidPrice && merged.price !== fields.price) {
                        setPrice(
                          merged.price
                            ? priceText(merged.price.amount_cents, lang)
                            : '',
                        );
                      }
                      setFields(merged);
                      setDraft(latest);
                      setConflict(false);
                      setFieldErrors({});
                      submitKey.current = crypto.randomUUID();
                    },
                    t.refreshFailed,
                  )
                }
              >
                {t.refresh}
              </button>
            ) : (
              <button
                className="button button-lg"
                type="button"
                disabled={saving}
                aria-busy={operation === 'save'}
                onClick={() => {
                  if (saveError()) return;
                  void action(
                    'save',
                    async () => {
                      await persist();
                    },
                    t.saveFailed,
                  );
                }}
              >
                {t.save}
              </button>
            )}
            <button
              className="button button-primary button-lg"
              type="button"
              onClick={submit}
              disabled={saving || conflict || inReview}
              aria-busy={operation === 'submit'}
            >
              {operation === 'submit' && (
                <span className="spinner" aria-hidden="true" />
              )}
              {publishLabel}
            </button>
          </div>
        </div>
      </footer>
    </form>
  );
}
