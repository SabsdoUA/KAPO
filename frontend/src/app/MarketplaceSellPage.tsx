import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useCategories } from './api/catalog';
import type { ListingFields, ModerationCase } from './api/generated';
import {
  createDraft,
  draftPath,
  readDraft,
  saveDraft,
  submitDraft,
  SupplyError,
  supplyRequest,
  uploadDraftPhoto,
  type SupplyDraft,
} from './api/supply';
import type { Lang } from './HomeChrome';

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

const copy = {
  en: {
    heading: 'Sell an item',
    myListings: 'My listings',
    drafts: 'Saved drafts',
    start: 'New draft',
    untitled: 'Untitled draft',
    loading: 'Loading your drafts…',
    failed: 'Could not complete the request.',
    required: 'Complete the required fields and add an approved photo.',
    login: 'Sign in to sell',
    title: 'Title',
    description: 'Description',
    category: 'Category',
    pick: 'Choose a category',
    location: 'Town or city',
    price: 'Price (€)',
    condition: 'Condition',
    used: 'Used',
    fresh: 'New',
    shipping: 'Delivery',
    pickup: 'Local pickup',
    photos: 'Photos',
    upload: 'Add photos',
    pendingPhoto: 'Checking photo…',
    rejectedPhoto: 'Photo rejected',
    preview: 'Preview',
    save: 'Save draft',
    saved: 'Draft saved',
    saving: 'Saving…',
    conflict:
      'This draft changed. Load its latest version to continue with the values entered here.',
    refresh: 'Load latest version',
    review: 'Review and submit',
    confirm: 'I confirm the shown listing details and price.',
    submitted: 'Submitted for moderation.',
    pending: 'Pending moderation',
    review_required: 'Needs review',
    approved: 'Approved',
    rejected: 'Rejected',
    moderationUnavailable:
      'We could not check this listing. Your draft and photos are saved. Confirm the details and submit again to retry.',
    public: 'Open public listing',
    ask: 'Ask for help',
    prompt: 'Describe the item or ask a question',
    unavailable:
      'Assistance is temporarily unavailable. You can continue editing.',
    suggestions: 'Suggested attributes',
    apply: 'Use suggestion',
    choices: 'Pricing options',
    low: 'Limited pricing evidence',
    waitPhotos: 'Wait until a photo is validated before submitting.',
    back: 'All drafts',
  },
  sk: {
    heading: 'Predať predmet',
    myListings: 'Moje inzeráty',
    drafts: 'Uložené koncepty',
    start: 'Nový koncept',
    untitled: 'Koncept bez názvu',
    loading: 'Načítavajú sa koncepty…',
    failed: 'Požiadavku sa nepodarilo dokončiť.',
    required: 'Doplň povinné údaje a pridaj overenú fotku.',
    login: 'Prihlás sa a predávaj',
    title: 'Názov',
    description: 'Opis',
    category: 'Kategória',
    pick: 'Vyber kategóriu',
    location: 'Mesto alebo obec',
    price: 'Cena (€)',
    condition: 'Stav',
    used: 'Použité',
    fresh: 'Nové',
    shipping: 'Doručenie',
    pickup: 'Osobný odber',
    photos: 'Fotografie',
    upload: 'Pridať fotky',
    pendingPhoto: 'Fotka sa kontroluje…',
    rejectedPhoto: 'Fotka bola zamietnutá',
    preview: 'Náhľad',
    save: 'Uložiť koncept',
    saved: 'Koncept je uložený',
    saving: 'Ukladá sa…',
    conflict:
      'Koncept sa zmenil. Načítaj aktuálnu verziu a pokračuj so zadanými hodnotami.',
    refresh: 'Načítať aktuálnu verziu',
    review: 'Skontrolovať a odoslať',
    confirm: 'Potvrdzujem zobrazené údaje a cenu.',
    submitted: 'Odoslané na moderovanie.',
    pending: 'Čaká na moderovanie',
    review_required: 'Vyžaduje kontrolu',
    approved: 'Schválený',
    rejected: 'Zamietnutý',
    moderationUnavailable:
      'Inzerát sa nepodarilo skontrolovať. Koncept aj fotky sú uložené. Potvrď údaje a odošli ho znova.',
    public: 'Otvoriť verejný inzerát',
    ask: 'Požiadať o pomoc',
    prompt: 'Opíš predmet alebo polož otázku',
    unavailable: 'Asistencia je nedostupná. Môžeš pokračovať v úpravách.',
    suggestions: 'Navrhované údaje',
    apply: 'Použiť návrh',
    choices: 'Možnosti ceny',
    low: 'Obmedzené cenové údaje',
    waitPhotos: 'Pred odoslaním počkaj na overenie fotky.',
    back: 'Všetky koncepty',
  },
};

type Rule = { type: string; required: boolean };

function fieldFingerprint(fields: ListingFields) {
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

export function MarketplaceSellPage({
  lang,
  drafts,
  newDraftOperation,
  onChange,
}: {
  lang: Lang;
  drafts: SupplyDraft[];
  newDraftOperation: string | null;
  onChange: () => void;
}) {
  const t = copy[lang];
  const [active, setActive] = useState<SupplyDraft>();
  const [opening, setOpening] = useState(false);
  const [failure, setFailure] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!newDraftOperation) return;
    let current = true;
    createDraft(newDraftOperation)
      .then((draft) => { if (current) setActive(draft); })
      .catch(() => { if (current) setFailure(true); });
    return () => { current = false; };
  }, [newDraftOperation, attempt]);

  async function open(id?: string) {
    setOpening(true);
    setFailure(false);
    try {
      setActive(id ? await readDraft(id) : await createDraft());
    } catch {
      setFailure(true);
    } finally {
      setOpening(false);
    }
  }

  return (
    <article className="sell-page">
      <h1>{active || newDraftOperation ? t.heading : t.myListings}</h1>
      {active ? (
        <DraftEditor
          key={active.id}
          initial={active}
          lang={lang}
          onBack={() => {
            setActive(undefined);
            onChange();
          }}
        />
      ) : newDraftOperation ? (
        failure ? (
          <>
            <p role="alert">{t.failed}</p>
            <button type="button" onClick={() => {
              setFailure(false);
              setAttempt(attempt + 1);
            }}>{t.start}</button>
          </>
        ) : <p role="status">{t.loading}</p>
      ) : (
        <section className="sell-section" aria-busy={opening}>
          <h2>{t.drafts}</h2>
          <button type="button" disabled={opening} onClick={() => void open()}>
            {t.start}
          </button>
          <ul>
            {drafts.map((draft) => (
              <li key={draft.id}>
                <button
                  type="button"
                  disabled={opening}
                  onClick={() => void open(draft.id)}
                >
                  {draft.proposed_fields.title || t.untitled}
                </button>
              </li>
            ))}
          </ul>
          {failure && <p role="alert">{t.failed}</p>}
        </section>
      )}
    </article>
  );
}

function DraftEditor({
  initial,
  lang,
  onBack,
}: {
  initial: SupplyDraft;
  lang: Lang;
  onBack: () => void;
}) {
  const t = copy[lang];
  const categories = useCategories();
  const [draft, setDraft] = useState(initial);
  const [fields, setFields] = useState(initial.proposed_fields);
  const [price, setPrice] = useState(
    initial.proposed_fields.price
      ? (initial.proposed_fields.price.amount_cents / 100).toFixed(2)
      : '',
  );
  const [message, setMessage] = useState('');
  const [answer, setAnswer] = useState<SupplyDraft>();
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [conflict, setConflict] = useState(false);
  const busyRef = useRef(false);
  const submitKey = useRef(crypto.randomUUID());
  const selected = categories.data?.find(
    (category) => category.id === fields.category_id,
  );
  const rules = attributeRules(selected?.attributes);
  const dirty =
    fieldFingerprint(fields) !== fieldFingerprint(draft.proposed_fields);
  const pendingPhotos = draft.photos.some((photo) => photo.state === 'pending');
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
        return { status: marketplace.status } as const;
      }
      const result = await supplyRequest<ModerationCase>(active.url);
      return {
        ...result,
        status:
          marketplace?.revision_id === active.revision_id
            ? marketplace.status
            : active.status,
      };
    },
    refetchInterval: (query) =>
      ['approved', 'rejected', 'unavailable'].includes(
        query.state.data?.status ?? '',
      )
        ? false
        : 3000,
    retry: false,
  });

  function update(patch: Partial<ListingFields>) {
    setFields((previous) => ({ ...previous, ...patch }));
    setConfirm(false);
    submitKey.current = crypto.randomUUID();
  }

  async function action(work: () => Promise<void>) {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError('');
    try {
      await work();
    } catch (issue) {
      if (issue instanceof SupplyError && issue.status === 412) {
        setConflict(true);
        setError(t.conflict);
      } else {
        setError(t.failed);
      }
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  function editable(): ListingFields {
    return Object.fromEntries(
      Object.entries(fields).filter(([, value]) => value !== ''),
    ) as ListingFields;
  }

  async function persist(confirmed: string[] = []) {
    const next = await saveWithPhotoRefresh(draft, editable(), confirmed);
    setDraft(next);
    setFields(next.proposed_fields);
    return next;
  }

  useEffect(() => {
    if (!dirty || busy || conflict) return;
    const timer = window.setTimeout(async () => {
      if (busyRef.current) return;
      busyRef.current = true;
      setBusy(true);
      const changed = Object.fromEntries(
        Object.entries(fields).filter(([, value]) => value !== ''),
      );
      try {
        const next = await saveWithPhotoRefresh(draft, changed, []);
        setDraft(next);
        setFields((current) =>
          current === fields ? next.proposed_fields : current,
        );
        setStatus(t.saved);
        setError('');
      } catch (issue) {
        const stale = issue instanceof SupplyError && issue.status === 412;
        setConflict(true);
        setError(stale ? t.conflict : t.failed);
      } finally {
        busyRef.current = false;
        setBusy(false);
      }
    }, 900);
    return () => window.clearTimeout(timer);
  }, [draft, fields, dirty, busy, conflict, t.saved, t.conflict, t.failed]);

  useEffect(() => {
    if (!pendingPhotos || dirty || busy || conflict) return;
    let running = true;
    const timer = window.setTimeout(() => {
      void readDraft(draft.id)
        .then((next) => {
          if (running) setDraft(next);
        })
        .catch(() => {});
    }, 1800);
    return () => {
      running = false;
      window.clearTimeout(timer);
    };
  }, [draft, pendingPhotos, dirty, busy, conflict]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!confirm || conflict) return;
    void action(async () => {
      const confirmed = [
        'price',
        ...Object.keys(fields.attributes ?? {}).map(
          (key) => `attributes.${key}`,
        ),
      ];
      const current = await persist(confirmed);
      if (current.missing_required.length) {
        setError(
          current.missing_required.includes('photos')
            ? t.waitPhotos
            : t.required,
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
      setStatus(t.submitted);
      setConfirm(false);
    });
  }

  const moderationStatus = review.data?.status ?? draft.moderation?.status;
  return (
    <form onSubmit={submit} aria-busy={busy}>
      <fieldset disabled={busy}>
        <button type="button" disabled={busy} onClick={onBack}>
          {t.back}
        </button>
        <section className="sell-section">
          <label>
            {t.title}
            <input
              required
              maxLength={180}
              value={fields.title ?? ''}
              onChange={(e) => update({ title: e.target.value })}
            />
          </label>
          <label>
            {t.description}
            <textarea
              required
              maxLength={5000}
              value={fields.description ?? ''}
              onChange={(e) => update({ description: e.target.value })}
            />
          </label>
          <label>
            {t.category}
            <select
              required
              value={fields.category_id ?? ''}
              onChange={(e) =>
                update({
                  category_id: e.target.value,
                  attributes: {},
                  fulfillment_options: [],
                })
              }
            >
              <option value="">{t.pick}</option>
              {categories.data?.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.labels[lang]}
                </option>
              ))}
            </select>
          </label>
          {rules.map(([name, rule]) => (
            <label key={name}>
              {name}
              {rule.type === 'boolean' ? (
                <select
                  required={rule.required}
                  value={String(fields.attributes?.[name] ?? '')}
                  onChange={(e) =>
                    update({
                      attributes: {
                        ...fields.attributes,
                        [name]: e.target.value === 'true',
                      },
                    })
                  }
                >
                  <option value="">{t.pick}</option>
                  <option value="true">{lang === 'sk' ? 'Áno' : 'Yes'}</option>
                  <option value="false">{lang === 'sk' ? 'Nie' : 'No'}</option>
                </select>
              ) : (
                <input
                  required={rule.required}
                  type={rule.type === 'string' ? 'text' : 'number'}
                  step={rule.type === 'integer' ? '1' : 'any'}
                  value={String(fields.attributes?.[name] ?? '')}
                  onChange={(e) => {
                    const raw = e.target.value;
                    const attributes = { ...fields.attributes };
                    if (!raw) delete attributes[name];
                    else
                      attributes[name] =
                        rule.type === 'string' ? raw : Number(raw);
                    update({ attributes });
                  }}
                />
              )}
            </label>
          ))}
          <label>
            {t.condition}
            <select
              required
              value={fields.condition ?? ''}
              onChange={(e) =>
                update({ condition: e.target.value === 'new' ? 'new' : 'used' })
              }
            >
              <option value="">{t.pick}</option>
              <option value="used">{t.used}</option>
              <option value="new">{t.fresh}</option>
            </select>
          </label>
          <label>
            {t.location}
            <input
              required
              maxLength={100}
              value={fields.location ?? ''}
              onChange={(e) => update({ location: e.target.value })}
            />
          </label>
          <label>
            {t.price}
            <input
              required
              inputMode="decimal"
              pattern="[0-9]+([.,][0-9]{1,2})?"
              value={price}
              onChange={(e) => {
                const raw = e.target.value;
                setPrice(raw);
                if (/^\d{1,12}([.,]\d{1,2})?$/.test(raw)) {
                  update({
                    price: {
                      currency: 'EUR',
                      amount_cents: Math.round(
                        Number(raw.replace(',', '.')) * 100,
                      ),
                    },
                  });
                } else {
                  setConfirm(false);
                }
              }}
            />
          </label>
          {(selected?.fulfillment_options ?? [])
            .filter((mode) => mode === 'pickup' || mode === 'shipping')
            .map((mode) => (
              <label key={mode}>
                <input
                  type="checkbox"
                  checked={fields.fulfillment_options?.includes(mode) ?? false}
                  onChange={(e) => {
                    const current = fields.fulfillment_options ?? [];
                    update({
                      fulfillment_options: e.target.checked
                        ? [...current, mode]
                        : current.filter((value) => value !== mode),
                    });
                  }}
                />
                {mode === 'pickup' ? t.pickup : t.shipping}
              </label>
            ))}
        </section>
        <section className="sell-section">
          <h2>{t.photos}</h2>
          <label>
            {t.upload}
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              multiple
              disabled={busy || conflict}
              onChange={(e) => {
                const files = Array.from(e.target.files ?? []);
                e.target.value = '';
                if (files.length)
                  void action(async () => {
                    const saved = dirty ? await persist() : draft;
                    try {
                      for (const file of files)
                        await uploadDraftPhoto(saved.id, file);
                    } finally {
                      setDraft(await readDraft(saved.id));
                    }
                  });
              }}
            />
          </label>
          <ul className="sell-photos">
            {draft.photos.map((photo) => (
              <li key={photo.id}>
                {photo.derivative_url ? (
                  <img src={photo.derivative_url} alt="" />
                ) : photo.state === 'rejected' ? (
                  t.rejectedPhoto
                ) : (
                  t.pendingPhoto
                )}
              </li>
            ))}
          </ul>
        </section>
        <section className="sell-section">
          <h2>{t.ask}</h2>
          <label>
            {t.prompt}
            <input
              value={message}
              onChange={(e) => setMessage(e.target.value)}
            />
          </label>
          <button
            type="button"
            disabled={busy || conflict || !message.trim()}
            onClick={() =>
              void action(async () => {
                const saved = dirty ? await persist() : draft;
                setAnswer(
                  await supplyRequest<SupplyDraft>(
                    `${draftPath(saved.id)}/assist`,
                    {
                      method: 'POST',
                      locale: lang,
                      body: {
                        message,
                        draft_version: saved.version,
                        photo_ids: saved.photos
                          .filter((photo) => photo.state === 'validated')
                          .map((photo) => photo.id),
                      },
                    },
                  ),
                );
              })
            }
          >
            {t.ask}
          </button>
          {answer?.assistant && !answer.assistant.analysis_available && (
            <p>{t.unavailable}</p>
          )}
          {answer?.assistant?.questions.map((question) => (
            <p key={question}>{question}</p>
          ))}
          {Boolean(answer?.assistant?.attributes.length) && (
            <h3>{t.suggestions}</h3>
          )}
          {answer?.assistant?.attributes.map((suggestion) => (
            <p key={suggestion.attribute}>
              {suggestion.attribute} · {String(suggestion.value)}{' '}
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  update({
                    attributes: {
                      ...fields.attributes,
                      [suggestion.attribute]: suggestion.value,
                    },
                  })
                }
              >
                {t.apply}
              </button>
            </p>
          ))}
          {answer?.pricing_advice.map((advice, index) => (
            <div key={index}>
              <h3>{t.choices}</h3>
              {advice.confidence === 'low' && <p>{t.low}</p>}
              <ul>
                {advice.strategies.map((option) => (
                  <li key={option.label}>
                    {option.label} · €
                    {(option.price.amount_cents / 100).toFixed(2)} ·{' '}
                    {option.rationale}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </section>
        <section className="sell-section">
          <h2>{t.preview}</h2>
          <p>{fields.title || t.untitled}</p>
          <p>{fields.description}</p>
          <p>{price && `€${price}`}</p>
          <label>
            <input
              type="checkbox"
              checked={confirm}
              onChange={(e) => setConfirm(e.target.checked)}
            />
            {t.confirm}
          </label>
          <button
            type="button"
            disabled={busy || conflict}
            onClick={() =>
              void action(async () => {
                await persist();
                setStatus(t.saved);
              })
            }
          >
            {t.save}
          </button>
          {conflict && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void action(async () => {
                  setDraft(await readDraft(draft.id));
                  setConflict(false);
                  setConfirm(false);
                  submitKey.current = crypto.randomUUID();
                })
              }
            >
              {t.refresh}
            </button>
          )}
          <button
            type="submit"
            disabled={
              busy ||
              conflict ||
              !confirm ||
              moderationStatus === 'pending' ||
              moderationStatus === 'review_required'
            }
          >
            {t.review}
          </button>
          {moderationStatus === 'unavailable' && (
            <p role="alert">{t.moderationUnavailable}</p>
          )}
          {moderationStatus && moderationStatus !== 'unavailable' && (
            <p>{t[moderationStatus]}</p>
          )}
          {moderationStatus !== 'pending' &&
            review.data &&
            'reason' in review.data &&
            review.data.reason && <p>{review.data.reason}</p>}
          {moderationStatus === 'rejected' &&
            review.data &&
            'violations' in review.data &&
            Boolean(review.data.violations?.length) && (
              <ul>
                {review.data.violations?.map((code, index) => (
                  <li key={index}>{policyLabels[lang][code]}</li>
                ))}
              </ul>
            )}
          {moderationStatus !== 'pending' &&
            review.data &&
            'suggested_changes' in review.data &&
            Boolean(review.data.suggested_changes?.length) && (
              <ul>
                {review.data.suggested_changes?.map((change, index) => (
                  <li key={index}>{change}</li>
                ))}
              </ul>
            )}
          {moderationStatus === 'approved' && (
            <Link to={`/listings/${draft.id}`}>{t.public}</Link>
          )}
          <p role="status">{busy ? t.saving : status}</p>
          {error && <p role="alert">{error}</p>}
        </section>
      </fieldset>
    </form>
  );
}
