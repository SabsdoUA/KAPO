import type { Conversation } from '../../app/api/generated';
import type { Locale } from '../../locales';
import { sellerDraft, slovakMessage } from './sellerDraft';

export type Review = { text: string; automatic: string };
export type SellerTurn = {
  id: number;
  request: string;
  previous: Review | undefined;
};

const englishOpening = (title: string) =>
  'Hello, I’m interested in “' + title + '”. ';
const slovakOpening = (title: string) =>
  'Dobrý deň, mám záujem o inzerát „' + title + '“. ';
const greeting =
  /^(hello|hi|hey|good morning|good evening|dobrý deň|dobrý večer|ahojte|ahoj|zdravím|привіт|добрий день)(?=[\s,.!:]|$)[,.!:]?\s*/i;
const amount = /(?:€\s*\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*(?:€|eur|%))/gi;

export function withoutOpening(review: Review) {
  return review.automatic && review.text.startsWith(review.automatic)
    ? review.text.slice(review.automatic.length).trimStart()
    : review.text;
}

// Keep hand edits intact when extending a draft. Sent messages are context, never a draft.
export async function composeTurn(
  turn: SellerTurn,
  title: string,
  lang: Locale,
  chat: Conversation | undefined,
  translate: (
    request: string,
    previous?: string,
    language?: Locale,
  ) => Promise<string>,
): Promise<Review> {
  const { request, previous } = turn;
  const recent = chat?.recent_messages ?? [];
  const lastBuyer = recent.find((message) => message.mine)?.text;
  const prior = previous?.text || lastBuyer || '';
  const sk = lang === 'sk' || /\p{Script=Cyrillic}/u.test(request);
  const directRequest = request.replace(
    /^(?:please )?(?:start with|begin with|say|začni s|почни з)\s+["“]?(?=hello|hi\b|hey|good morning|dobrý deň|ahoj|привіт)/i,
    '',
  );
  const explicit = directRequest.match(greeting)?.[0].trim();
  const wantsGreeting =
    /^(?:say (?:hello|hi)|add (?:a )?greeting|start with (?:a )?greeting|pozdrav(?: ho| predajcu)?|привітайся|додай привітання)(?=[\s,.!]|$)[,.!]?\s*(?:(?:and|a|і|та)\s+)?/i;
  const noGreeting =
    /^(?:without (?:a )?greeting|no greeting|skip the greeting|bez pozdravu|без привітання)[,.: ]*/i;
  const requested =
    explicit ||
    (wantsGreeting.test(request) ? (sk ? 'Dobrý deň,' : 'Hello,') : '');
  const content = directRequest
    .replace(greeting, '')
    .replace(/^["”]?[, ]*(?:and |і |a )?(?=ask|offer|opýtaj|запитай)/i, '')
    .replace(wantsGreeting, '')
    .replace(noGreeting, '')
    .trim();
  const add = content.match(
    /^(?:also |please )?(?:add|include|mention|say|doplň|pridaj|додай|добавь)(?: that| že| що| что)?[,: ]+/i,
  );
  const instruction = content
    .slice(add?.[0].length ?? 0)
    .replace(/^also /i, '');
  const automatic = previous?.automatic ?? '';
  const base =
    previous && (requested || noGreeting.test(request) || chat?.recent_greeting)
      ? withoutOpening(previous)
      : previous?.text;
  const prefix = requested ? requested + ' ' : '';
  if (!instruction && previous) return { text: prefix + base, automatic: '' };
  if (!instruction && requested) return { text: requested, automatic: '' };

  const change = instruction.match(
    /^(?:make (?:it|that)|change (?:it|the offer|the price) to|instead offer|zmeň (?:to )?na|зміни на|заміни на)\s+(.+)$/i,
  );
  const prices = prior.match(amount);
  if (
    change &&
    prices?.length === 1 &&
    change[1]?.match(amount)?.length === 1
  ) {
    const value = change[1];
    if (previous)
      return {
        text: prefix + base!.replace(prices[0]!, value),
        automatic: requested ? '' : automatic,
      };
    return {
      text:
        prefix +
        (sk ? 'Prijali by ste namiesto toho ' : 'Would you accept ') +
        value +
        (sk ? '?' : ' instead?'),
      automatic: '',
    };
  }
  const rewrite =
    /^(?:rewrite|rephrase|replace|remove|omit|change|shorten|make (?:it|that)|instead|prepíš|zmeň|skráť|vynechaj|перепиши|заміни|зміни|прибери|скороти|зроби)/i.test(
      content,
    );
  const contextual =
    /^(?:reply|respond|tell (?:him|her|them)|what about|would that|ask (?:if|whether) (?:it|that|this) (?:works|includes)|odpovedz|čo tak|відповідай|відповісти|а якщо|скажи)/i.test(
      content,
    );
  if ((base && rewrite) || (recent.length && contextual)) {
    const start = automatic && base?.startsWith(automatic) ? automatic : '';
    const original = base
      ?.slice(start.length)
      .replace(/\s+(?:Thank you!|Ďakujem\.)$/, '');
    const revised = await translate(content, original, sk ? 'sk' : 'en');
    return { text: prefix + start + revised, automatic: start };
  }
  let full: string;
  if (
    (add || base) &&
    /^(?:I |we |my |môžem |viem |prídem )/i.test(instruction)
  ) {
    full =
      instruction[0]!.toUpperCase() +
      instruction.slice(1).replace(/[.!]+$/, '') +
      '.';
  } else {
    full =
      sellerDraft(instruction, title, lang) ||
      slovakMessage(title, await translate(instruction));
  }
  const opening =
    [englishOpening(title), slovakOpening(title)].find((start) =>
      full.startsWith(start),
    ) ?? '';
  const direct = full.slice(opening.length);
  const continuation =
    /^(?:also |and |what about |instead |reply |tell them |ešte |a čo |ще |а якщо )/i.test(
      content,
    );
  if (base) {
    const ending = base.match(/\s+(?:Thank you!|Ďakujem\.)$/)?.[0] ?? '';
    const extra = direct.replace(/\s+(?:Thank you!|Ďakujem\.)$/, '');
    const text =
      prefix +
      base.slice(0, base.length - ending.length).trimEnd() +
      ' ' +
      extra +
      ending;
    return {
      text,
      automatic: automatic && text.startsWith(automatic) ? automatic : '',
    };
  }
  if (
    requested ||
    noGreeting.test(request) ||
    chat?.recent_greeting ||
    (recent.length && (continuation || add || !recent[0]?.mine))
  ) {
    return { text: prefix + direct, automatic: '' };
  }
  return { text: full, automatic: opening };
}
