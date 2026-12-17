import type { SearchHistoryEntry } from '../../app/api/generated';
import type { Locale } from '../../locales';

export type HistoryGroup = {
  key: string;
  label: string;
  rows: SearchHistoryEntry[];
};

const fixed = {
  sk: ['Dnes', 'Včera', 'Posledných 7 dní', 'Posledných 30 dní'],
  en: ['Today', 'Yesterday', 'Previous 7 days', 'Previous 30 days'],
} as const;

function startOfDay(date: Date) {
  const day = new Date(date);
  day.setHours(0, 0, 0, 0);
  return day;
}

function daysBefore(date: Date, days: number) {
  const day = new Date(date);
  day.setDate(day.getDate() - days);
  return day;
}

const capitalize = (text: string) =>
  text.charAt(0).toLocaleUpperCase() + text.slice(1);

function dateFormat(options: Intl.DateTimeFormatOptions) {
  const formats: Partial<Record<Locale, Intl.DateTimeFormat>> = {};
  return (locale: Locale, date: Date) => {
    formats[locale] ??= new Intl.DateTimeFormat(locale, options);
    return formats[locale].format(date);
  };
}

const month = dateFormat({ month: 'long' });
const monthYear = dateFormat({ month: 'long', year: 'numeric' });
const clock = dateFormat({
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});
const weekday = dateFormat({ weekday: 'long' });
const dayMonth = dateFormat({ day: 'numeric', month: 'short' });
const dayMonthYear = dateFormat({
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});
const timestamp = dateFormat({ dateStyle: 'long', timeStyle: 'short' });

/** Groups rows (already newest first) the way AI chat sidebars do: four
    relative buckets, then one bucket per calendar month. */
export function groupHistory(
  items: SearchHistoryEntry[],
  locale: Locale,
  now = new Date(),
): HistoryGroup[] {
  const today = startOfDay(now);
  const bounds = [
    today,
    daysBefore(today, 1),
    daysBefore(today, 7),
    daysBefore(today, 30),
  ];
  const groups = new Map<string, HistoryGroup>();
  for (const item of items) {
    const date = new Date(item.updated_at);
    const index = bounds.findIndex((bound) => date >= bound);
    const key =
      index >= 0
        ? 'r' + index
        : 'm' + date.getFullYear() + '-' + date.getMonth();
    let group = groups.get(key);
    if (!group) {
      const format =
        date.getFullYear() === now.getFullYear() ? month : monthYear;
      const label =
        index >= 0 ? fixed[locale][index]! : capitalize(format(locale, date));
      group = { key, label, rows: [] };
      groups.set(key, group);
    }
    group.rows.push(item);
  }
  return [...groups.values()];
}

/** Short, glanceable time: clock for today and yesterday, weekday this week,
    date beyond. */
export function shortTime(value: string, locale: Locale, now = new Date()) {
  const date = new Date(value);
  const today = startOfDay(now);
  if (date >= daysBefore(today, 1)) return clock(locale, date);
  if (date >= daysBefore(today, 6)) return capitalize(weekday(locale, date));
  const format =
    date.getFullYear() === now.getFullYear() ? dayMonth : dayMonthYear;
  return format(locale, date);
}

export function fullTime(value: string, locale: Locale) {
  return timestamp(locale, new Date(value));
}

/** Splits a title around case-insensitive matches of the search term. */
export function highlightParts(title: string, term: string) {
  const needle = term.trim().toLocaleLowerCase();
  if (!needle) return [{ text: title, match: false }];
  const haystack = title.toLocaleLowerCase();
  const parts: { text: string; match: boolean }[] = [];
  let from = 0;
  for (
    let at = haystack.indexOf(needle);
    at >= 0;
    at = haystack.indexOf(needle, from)
  ) {
    if (at > from) parts.push({ text: title.slice(from, at), match: false });
    parts.push({ text: title.slice(at, at + needle.length), match: true });
    from = at + needle.length;
  }
  if (from < title.length)
    parts.push({ text: title.slice(from), match: false });
  return parts;
}

export function conversationCount(count: number, locale: Locale) {
  if (locale === 'en')
    return count + (count === 1 ? ' conversation' : ' conversations');
  const noun =
    count === 1
      ? 'konverzácia'
      : count >= 2 && count <= 4
        ? 'konverzácie'
        : 'konverzácií';
  return count + ' ' + noun;
}
