function Spark({ x, y }: { x: number; y: number }) {
  return (
    <path
      transform={`translate(${x} ${y})`}
      d="M-1-3h2v2h2v2H1v2h-2V1h-2v-2h2Z"
    />
  );
}

export function PixelKey() {
  return (
    <div className="pixel-key" aria-hidden="true">
      <svg viewBox="0 0 100 24" fill="currentColor" shapeRendering="crispEdges">
        <Spark x={17} y={14} />
        <Spark x={79} y={8} />
        <path
          opacity=".5"
          d="M3 9h2v2H3zm23-4h2v2h-2zm41 12h2v2h-2zm26-4h2v2h-2z"
        />
        <path
          fillRule="evenodd"
          d="M36 5h10v2h2v3h17v6h-3v-3h-4v3h-3v-3h-7v3h-2v2H36v-2h-2V7h2Zm2 4v5h6V9Z"
        />
      </svg>
    </div>
  );
}

function Flower({ x, y }: { x: number; y: number }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <path
        fill="currentColor"
        opacity=".6"
        d="M0 0h1v9H0V6h-2V5h-1V3h2v2h1Zm1 7V5h2V4h1v2H3v1Z"
      />
      <path fill="currentColor" d="M-1-3h3v2h2v2H2v2h-3V1h-2v-2h2Z" />
      <path fill="var(--panel)" d="M0-1h1v2H0z" />
    </g>
  );
}

export function PixelMeadow() {
  return (
    <div className="pixel-meadow" aria-hidden="true">
      <svg
        className="meadow-land"
        viewBox="0 0 200 60"
        preserveAspectRatio="none"
        fill="currentColor"
        shapeRendering="crispEdges"
      >
        <g className="meadow-night">
          <g opacity=".55">
            <Spark x={40} y={19} />
            <Spark x={116} y={10} />
            <Spark x={182} y={24} />
            <path d="M13 13h1v1h-1zm52 12h2v2h-2zm10-15h1v1h-1zm64 10h1v1h-1zm46-11h1v1h-1z" />
          </g>
          <path
            opacity=".8"
            d="M160 6h6v2h-4v3h-2v5h2v2h7v-2h2v3h-2v2h-3v1h-6v-2h-3v-3h-2v-6h2V8h3Z"
          />
        </g>
        <g className="meadow-day">
          <g fill="#fffdf3">
            <path d="M17 19v-3h4v-3h4v-3h9v3h4v3h5v3Z" />
            <path d="M86 13v-2h4V8h7V6h6v3h4v2h5v2Z" />
          </g>
          <path
            fill="#edb65f"
            opacity=".55"
            d="M17 19h26v1H17zM86 13h26v1H86z"
          />
        </g>{' '}
        <path
          opacity=".09"
          d="M0 31h12v3h10v3h14v4h20v3h18v-3h28v-4h15v-3h13v-3h22v3h14v3h13v3h21v20H0Z"
        />
        <path
          opacity=".16"
          d="M0 45h20v-3h26v-3h16v3h15v4h25v2h22v-3h18v-3h15v-3h18v-3h15v-3h10v27H0Z"
        />
        <path
          opacity=".45"
          d="M0 51h200v1H0zm18 4h10v1H18zm37 2h5v1h-5zm88-2h7v1h-7zm36 2h4v1h-4z"
        />
        <Flower x={12} y={42} />
        <Flower x={22} y={44} />
        <Flower x={168} y={43} />
        <Flower x={185} y={42} />
      </svg>
      <svg
        className="meadow-day meadow-sun"
        viewBox="0 0 32 32"
        shapeRendering="crispEdges"
      >
        <path
          fill="#e69a36"
          d="M15 0h2v5h-2zm0 27h2v5h-2zM0 15h5v2H0zm27 0h5v2h-5zM4 4h3v2h2v3H6V7H4zm24 0h-3v2h-2v3h3V7h2zM4 28h3v-2h2v-3H6v2H4zm24 0h-3v-2h-2v-3h3v2h2z"
        />
        <path
          fill="#efa439"
          d="M12 7h8v2h3v3h2v8h-2v3h-3v2h-8v-2H9v-3H7v-8h2V9h3Z"
        />
        <path fill="#ffcf54" d="M12 7h8v2h3v10h-2v2h-3v2h-6v-2H9v-9h2V9h1Z" />
        <path fill="#fff2a1" d="M12 10h6v2h-5v3h-2v-3h1Z" />
      </svg>
      <svg
        className="meadow-walker"
        viewBox="0 0 44 32"
        shapeRendering="crispEdges"
      >
        <path fill="#39291d" opacity=".3" d="M3 30h30v1H3z" />
        <g fill="#62452f">
          <path className="capy-paw far-hind" d="M10 24h3v5h2v1h-5Z" />
          <path className="capy-paw far-front" d="M27 24h3v5h2v1h-5Z" />
        </g>
        <g fill="#906342">
          <path className="capy-paw near-hind" d="M5 24h5v3H8v2h2v2H5Z" />
          <path className="capy-paw near-front" d="M22 24h4v5h2v2h-6Z" />
        </g>
        <g className="capy-body">
          <path
            fill="#996b47"
            d="M1 18h2v-3h2v-2h4v-1h14v1h7v10h-2v3h-5v1H7v-1H4v-2H1Z"
          />
          <path fill="#c39260" d="M1 18h2v-3h2v-2h4v-1h14v1h5v9h-5v2H7v-2H1Z" />
          <path fill="#deb37c" d="M5 15v-2h4v-1h10v1h-8v1H7v1zm5 2h3v1h-3Z" />
          <g className="capy-head">
            <path
              fill="#996b47"
              d="M19 14h2v-3h3V9h8v2h4v2h3v2h3v8H31v2H21v-3h-2Z"
            />
            <path
              fill="#c39260"
              d="M19 14h2v-3h3V9h8v2h4v2h3v3h-5v6H23v-2h-4Z"
            />
            <path fill="#deb37c" d="M24 9h8v1h-8zm2 11h8v3h-6v-1h-2Z" />
            <path fill="#694832" d="M21 8h3v4h-2v-2h-1Z" />
            <path className="capy-eye" fill="#38291e" d="M28 13h3v3h-3Z" />
            <path className="capy-glint" fill="#fff1cd" d="M28 13h1v1h-1Z" />
            <path fill="#d98767" d="M25 17h4v1h-4Z" />
            <path fill="#875b3e" d="M33 17h2v-2h7v8h-9Z" />
            <path
              fill="#483225"
              d="M39 15h3v2h-3zm-3 4h1v1h4v-1h1v2h-5v-1h-1Z"
            />
            <g className="capy-fruit">
              <path fill="#8a935d" d="M28 5V4h-3V3h4v1h2V3h2v1h-2v1Z" />
              <path fill="#bd7336" d="M26 6h1V5h5v1h1v3h-7Z" />
              <path fill="#e69f49" d="M26 6h1V5h5v3h-6Z" />
              <path fill="#f6ca7a" d="M27 6h2v1h-2Z" />
            </g>
          </g>
        </g>
      </svg>
    </div>
  );
}
