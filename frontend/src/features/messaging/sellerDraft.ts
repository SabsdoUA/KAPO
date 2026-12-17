import type { Locale } from '../../locales';

// Only the buyer's words are instructions. Listing copy never supplies offer terms.
export function sellerIntent(text: string) {
  if (
    /^(?:запитай|спитай|попроси|спроси|напиши продав|уточни|знижк|скидк|запропонуй|предложи)/i.test(
      text.trim(),
    )
  )
    return true;
  return /^(?:(?:please|prosím)[, ]+)?(?:ask\b|clarify\b|offer\b|negotiate\b|request (?:a |an )?(?:discount|.* off|.* discount)|pickup|delivery|shipping|can I (?:collect|pick)|(?:can|could) you (?:please )?(?:ask|clarify|offer)|message (?:the )?seller|would (?:you|they)|is .+ included|can (?:you|they) (?:deliver|ship)|osobný odber|doručenie|zľav|opýtaj|spýtaj|zisti|over či|ponúkni|napíš predajcovi|požiadaj o zľavu|je .+ súčasťou|dá sa (?:vyzdvihnúť|doručiť))/i.test(
    text.trim(),
  );
}

// Translate only understood requests. Never quote an untranslated instruction
// or drop an unrecognized condition from a proposed price.
function translatedQuestion(input: string, sk: boolean) {
  const subject = input
    .replace(/^ще +(?=запитай|спитай|уточни)/i, '')
    .replace(/^напиши продавц[юу][, ]+(?=запитай|спитай|спроси|уточни)/i, '')
    .replace(/,\s*(?=якщо|если)/gi, ' ')
    .replace(/^(?:будь ласка|пожалуйста)[, ]+/i, '')
    .replace(
      /^(?:запитай|спитай|попроси|спроси|уточни|напиши)(?: у)?(?: продавц[яюа])?[, :]+/i,
      '',
    )
    .replace(/^(?:чи |может ли |можно ли )/i, '')
    .replace(/^(?:він |вона |он |продавець |продавец )/i, '')
    .replace(
      /^(?:не )?(?:може|можна|может|міг би|мог бы|зможе|можливо|можно) (?:він |он )?/i,
      '',
    )
    .replace(/^(?:зробити|дати|сделать|дать|про|о) /i, '')
    .replace(/^знижку (?:дати|зробити)$/i, 'знижку');
  const pickup = subject.match(
    / (?:якщо заберу|если заберу|при самовивозі|при самовывозе)(?: (сьогодні|сегодня|завтра))?$/i,
  );
  const base = pickup ? subject.slice(0, pickup.index) : subject;
  const price = base.match(
    /^(знижк[ауи]|скидк[ауи]|продати за|продать за|продасть за|продаст за|запропонуй|предложи|прийме|возьмет|візьме)(?: (?:на |у |в )?(€\s*\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*(?:€|%|eur|євро|евро)))?$/i,
  );
  if (price) {
    const discount = /^(зниж|скид)/i.test(price[1]!);
    const amount = price[2]?.replace(/\s*(євро|евро)$/i, ' €');
    if (!discount && (!amount || amount.includes('%'))) return '';
    const when = !pickup?.[1]
      ? ''
      : pickup[1] === 'завтра'
        ? sk
          ? ' zajtra'
          : ' tomorrow'
        : sk
          ? ' dnes'
          : ' today';
    const condition = pickup
      ? (sk ? ', ak si to vyzdvihnem osobne' : ' if I pick it up in person') +
        when
      : '';
    if (!discount)
      return (
        (sk ? 'Prijali by ste ponuku ' : 'Would you accept ') +
        amount +
        condition
      );
    if (sk && !amount && !condition) return 'Vedeli by ste trochu zľaviť';
    if (sk)
      return (
        'Bola by možná zľava' +
        (amount ? ' vo výške ' + amount : '') +
        condition
      );
    return (
      'Would you consider a discount' +
      (amount ? ' of ' + amount : '') +
      condition
    );
  }
  if (
    /^(?:є |входить |в комплекті |у комплекті )?(?:зарядка|зарядний пристрій|зарядное устройство)(?: в комплекті| у комплекті| в комплекте| входить у комплект)?$/i.test(
      subject,
    )
  )
    return sk ? 'Je súčasťou balenia aj nabíjačka' : 'Is the charger included';
  if (/^(?:доставка|доставку|доставити|доставить)$/i.test(subject))
    return sk ? 'Je možné doručenie' : 'Is delivery available';
  if (/^(?:самовивіз|самовывоз|забрати особисто|забрать лично)$/i.test(subject))
    return sk ? 'Je možný osobný odber' : 'Is pickup possible';
  return '';
}

export function slovakMessage(title: string, question: string) {
  return `Dobrý deň, mám záujem o inzerát „${title}“. ${question}`;
}

export function sellerDraft(request: string, title: string, locale: Locale) {
  const language =
    /(?:напиши|пиши|склади|переклади|переведи)?\s*(?:на )?(словацькою|словацком|по-словацки|англійською|английском|по-английски)(?: мовою| языке)?/i;
  const target = request.match(language)?.[1];
  const sk = target
    ? /слов/i.test(target)
    : locale === 'sk' || /\p{Script=Cyrillic}/u.test(request);
  const content = request
    .replace(language, '')
    .replace(/^[\s,:]+|[\s,:.?!]+$/g, '');
  if (/\p{Script=Cyrillic}/u.test(content)) {
    const question = translatedQuestion(content, sk);
    if (!question) return '';
    return sk
      ? 'Dobrý deň, mám záujem o inzerát „' + title + '“. ' + question + '?'
      : 'Hello, I’m interested in “' + title + '”. ' + question + '?';
  }
  if (
    sk &&
    /^(?:ask|clarify|offer|request|can|could|does|do|is|would|what|when|where|how|please|delivery|pickup|shipping)\b/i.test(
      content,
    )
  )
    return '';
  const subject = content
    .trim()
    .replace(/[?.!]+$/, '')
    .replace(/^(?:can|could) you (?:please )?(?=ask|clarify|offer)/i, '')
    .replace(/^(?:please|prosím)[, ]+/i, '')
    .replace(
      /^(?:ask|clarify|message|opýtaj sa|spýtaj sa|zisti|over|napíš)(?: (?:the seller|them|predajcu|predajcovi))?(?=[, :]|$)[, :]*/i,
      '',
    )
    .trim()
    .replace(/^(?:whether|if|či)\s+/i, '');
  if (
    !subject ||
    /^(?:about|if|whether|či|offer|ponúkni|o|for|a discount of|for a discount of)$/i.test(
      subject,
    )
  )
    return '';
  let question: string;
  if (sk) {
    const offer = subject.match(
      /^(?:ponúkni(?: im| mu)?|(?:by )?(?:vzali|prijali|zobrali|akceptovali)(?: by)?|predali by(?: to)? za)\s+(.+)$/i,
    );
    if (offer) question = 'Prijali by ste ponuku ' + offer[1];
    else if (/^(?:môžem|mohli by ste|kedy|kde|ako|koľko) /i.test(subject))
      question = subject[0]!.toUpperCase() + subject.slice(1);
    else if (/^(?:požiadaj o |popros o |o )?zľav[au]/i.test(subject))
      question = subject.replace(
        /^(?:požiadaj o |popros o |o )?zľav[au]/i,
        'Bola by možná zľava',
      );
    else if (
      /^(?:na |o )?(?:osobný odber|doručenie|dopravu|vyzdvihnutie)/i.test(
        subject,
      )
    )
      question =
        'Môžete mi prosím priblížiť možnosti pre ' +
        subject.replace(/^(?:na |o )/i, '');
    else question = 'Môžete mi prosím potvrdiť, či ' + subject;
    return 'Dobrý deň, mám záujem o inzerát „' + title + '“. ' + question + '?';
  }
  const offer = subject.match(
    /^(?:offer(?: them)?|(?:the seller|they|you) (?:would|could|can|will) (?:take|accept)|(?:would|could|will|can) (?:they|you|the seller) (?:take|accept)|they would sell (?:it )?for)\s+(.+)$/i,
  );
  if (offer) question = 'Would you accept ' + offer[1];
  else if (
    /^(?:for )?(?:€\s*\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*(?:€|eur|%)) (?:off|discount)/i.test(
      subject,
    )
  )
    question = 'Would you consider ' + subject.replace(/^for /i, '');
  else if (
    /^(?:negotiate|request|for) (?:a |an )?(?:discount|lower price|.+? (?:off|discount))/i.test(
      subject,
    )
  ) {
    const reduction = subject.replace(/^(?:negotiate|request|for) /i, '');
    question =
      'Would you consider ' +
      reduction.replace(/^(discount|lower price)/i, 'a $1');
  } else if (/^(?:€\s*\d|\d+(?:[.,]\d+)?\s*(?:€|eur))/i.test(subject))
    question = 'Would you accept ' + subject;
  else if (
    /^(?:about )?(?:a )?(?:discount|lower price|\d+% discount)/i.test(subject)
  )
    question =
      'Would you consider ' +
      subject.replace(/^about /i, '').replace(/^(?!a )/i, 'a ');
  else if (/^(?:about |pickup|pick-up|delivery|shipping)/i.test(subject))
    question = 'Could you tell me about ' + subject.replace(/^about /i, '');
  else if (
    /^(?:can|could|would|do|does|is|are|when|where|how|what|will)\s/i.test(
      subject,
    )
  )
    question =
      subject[0]!.toUpperCase() +
      subject.slice(1).replace(/^(\S+) they\b/i, '$1 you');
  else
    question =
      'Could you confirm whether ' + subject.replace(/^they\b/i, 'you');
  return 'Hello, I’m interested in “' + title + '”. ' + question + '?';
}
