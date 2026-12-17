import type { ReactNode } from 'react';

/* Line icons drawn with currentColor, so they follow both themes. Most use a
   24-unit grid; the conversation-history icons were drawn on 16 units. */
const grid24: Record<string, ReactNode> = {
  person: (
    <>
      <circle cx="12" cy="7.5" r="4" />
      <path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2Z" />
    </>
  ),
  location: (
    <>
      <path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z" />
      <circle cx="12" cy="10" r="3" />
    </>
  ),
  star: (
    <path d="m12 2 3.1 6.4 7 1-5.1 5 1.2 7-6.2-3.3-6.2 3.3 1.2-7-5.1-5 7-1Z" />
  ),
  camera: (
    <>
      <path d="M4 8.5A1.5 1.5 0 0 1 5.5 7h2.1l1.3-2h6.2l1.3 2h2.1A1.5 1.5 0 0 1 20 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5z" />
      <circle cx="12" cy="13" r="3.25" />
    </>
  ),
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
  close: <path d="M6.5 6.5l11 11m0-11-11 11" />,
  plus: <path d="M12 5v14M5 12h14" />,
  eye: (
    <>
      <path d="M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12z" />
      <circle cx="12" cy="12" r="2.75" />
    </>
  ),
  heart: (
    <path d="M12 19.5s-7.5-4.4-7.5-10a4.2 4.2 0 0 1 7.5-2.6 4.2 4.2 0 0 1 7.5 2.6c0 5.6-7.5 10-7.5 10z" />
  ),
  more: (
    <>
      <circle cx="5.5" cy="12" r="1.1" />
      <circle cx="12" cy="12" r="1.1" />
      <circle cx="18.5" cy="12" r="1.1" />
    </>
  ),
  search: (
    <>
      <circle cx="11" cy="11" r="6" />
      <path d="m15.5 15.5 4 4" />
    </>
  ),
  edit: <path d="M5 19h3.5L19 8.5 15.5 5 5 15.5zM13.5 7l3.5 3.5" />,
  pin: <path d="M9 4h6l-.75 6 3 3v1.5H6.75V13l3-3zM12 14.5V20" />,
  bell: <path d="M6.5 16.5V11a5.5 5.5 0 0 1 11 0v5.5l1.5 1.5H5zM10 20.5h4" />,
  'bell-off': (
    <path d="M6.5 16.5V11a5.5 5.5 0 0 1 9.1-4.2M17.5 10.5v6l1.5 1.5H5M10 20.5h4M4 4l16 16" />
  ),
  package: (
    <path d="M7.5 5.5 3 8v9l9 5 9-5V8l-9-5ZM21 8l-9 5L3 8M12 22v-9M7.5 5.5l9 5V15" />
  ),
  block: (
    <>
      <circle cx="12" cy="12" r="7.5" />
      <path d="m6.75 6.75 10.5 10.5" />
    </>
  ),
};
const grid16: Record<string, ReactNode> = {
  open: (
    <path d="M9.5 3.25h3.25V6.5M12.5 3.5 7.75 8.25M11.5 9.5v2.75a.5.5 0 0 1-.5.5H3.75a.5.5 0 0 1-.5-.5V5a.5.5 0 0 1 .5-.5H6.5" />
  ),
  rename: (
    <path d="M10.25 3.25 12.75 5.75 6 12.5l-3 .5.5-3zM8.75 4.75l2.5 2.5" />
  ),
  remove: (
    <path d="M3 4.5h10M6.5 4.5V3.25h3V4.5M4.5 4.5l.6 8.1a.5.5 0 0 0 .5.4h4.8a.5.5 0 0 0 .5-.4l.6-8.1M6.75 7v3.75M9.25 7v3.75" />
  ),
  chat: (
    <path d="M3 4.25A1.25 1.25 0 0 1 4.25 3h7.5A1.25 1.25 0 0 1 13 4.25v5.5A1.25 1.25 0 0 1 11.75 11H7l-3 2.25V11h.25A1.25 1.25 0 0 1 3 9.75z" />
  ),
};

export type GlyphName =
  | 'person'
  | 'location'
  | 'star'
  | 'camera'
  | 'check'
  | 'close'
  | 'plus'
  | 'eye'
  | 'heart'
  | 'more'
  | 'search'
  | 'edit'
  | 'pin'
  | 'bell'
  | 'bell-off'
  | 'block'
  | 'package'
  | 'open'
  | 'rename'
  | 'remove'
  | 'chat';

export function Glyph({ name }: { name: GlyphName }) {
  const small = name in grid16;
  return (
    <svg
      className="glyph"
      viewBox={small ? '0 0 16 16' : '0 0 24 24'}
      data-grid={small ? '16' : undefined}
      aria-hidden="true"
      focusable="false"
    >
      {small ? grid16[name] : grid24[name]}
    </svg>
  );
}
