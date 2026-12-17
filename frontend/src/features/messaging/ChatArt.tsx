import type { ReactNode } from 'react';

function Capybara({ children }: { children: ReactNode }) {
  return (
    <>
      <path fill="#906342" d="M5 28V18h2v-3h3v-2h14v12h9v1h2v2Z" />
      <path fill="#b08053" d="M7 18h2v-3h3v-1h10v6H9v3H7Z" />
      <path fill="#996b47" d="M19 14h2v-3h3V9h8v2h4v2h3v2h3v8H31v2H21v-3h-2Z" />
      <path fill="#c39260" d="M19 14h2v-3h3V9h8v2h4v2h3v3h-5v6H23v-2h-4Z" />
      <path fill="#deb37c" d="M24 9h8v1h-8zm2 11h8v3h-6v-1h-2Z" />
      <path fill="#694832" d="M21 8h3v4h-2v-2h-1Z" />
      <path fill="#38291e" d="M28 13h3v3h-3Z" />
      <path fill="#fff1cd" d="M28 13h1v1h-1Z" />
      <path fill="#d98767" d="M25 17h4v1h-4Z" />
      <path fill="#875b3e" d="M33 17h2v-2h7v8h-9Z" />
      <path fill="#483225" d="M39 15h3v2h-3zm-3 4h1v1h4v-1h1v2h-5v-1h-1Z" />
      {children}
    </>
  );
}

/** Buyer and seller chatting over a parcel. */
export function ChatArt() {
  return (
    <svg
      className="chat-art"
      viewBox="0 0 140 62"
      fill="currentColor"
      shapeRendering="crispEdges"
      aria-hidden="true"
    >
      <path
        opacity=".5"
        d="M10 16h1v2h2v1h-2v2h-1v-2H8v-1h2zm118 12h1v2h2v1h-2v2h-1v-2h-2v-1h2zM69 4h2v2h-2zM4 32h1v1H4zm130-20h1v1h-1z"
      />
      <path
        className="chat-art-bubble"
        d="M26 6h34v2h2v14h-2v2H42v2h-2v2h-2v2h-2v-6H26v-2h-2V8h2z"
      />
      <path d="M33 13h4v4h-4zm8 0h4v4h-4zm8 0h4v4h-4z" />
      <path d="M82 2h30v2h2v16h-2v2h-8v6h-2v-2h-2v-2h-2v-2H82v-2h-2V4h2z" />
      <path
        className="chat-art-heart"
        d="M91 6h4v2h4V6h4v2h2v4h-2v2h-2v2h-2v2h-4v-2h-2v-2h-2v-2h-2V8h2z"
      />
      <g transform="translate(0 30)">
        <Capybara>
          <path fill="#8a935d" d="M28 5V4h-3V3h4v1h2V3h2v1h-2v1Z" />
          <path fill="#bd7336" d="M26 6h1V5h5v1h1v3h-7Z" />
          <path fill="#e69f49" d="M26 6h1V5h5v3h-6Z" />
          <path fill="#f6ca7a" d="M27 6h2v1h-2Z" />
        </Capybara>
      </g>
      <g transform="matrix(-1 0 0 1 140 30)">
        <Capybara>
          <path
            fill="#71804f"
            d="M27 8V5h-3V4h-1V2h4v1h1v1h1V2h1V1h4v2h-1v1h-3v4Z"
          />
          <path fill="#98a56c" d="M24 2h2v1h-2zm7-1h2v1h-2z" />
        </Capybara>
      </g>
      <path fill="#a9743f" d="M58 42h24v16H58z" />
      <path fill="#cf9a5c" d="M58 42h24v5H58z" />
      <path fill="#f0d19a" d="M68 42h4v9h-4z" />
      <path fill="#744c2b" d="M61 53h5v1h-5zm0 2h3v1h-3z" />
      <path
        opacity=".45"
        d="M2 58h136v1H2zm12 2h12v1H14zm50 0h7v1h-7zm46 0h14v1h-14z"
      />
    </svg>
  );
}
