import { useEffect, useRef, useState } from 'react';
import { formatEuro } from '../lib/format.js';

// Einnahmen (Royal) und Ausgaben (Ink-Grau) je Monat als Säulen. Ohne Diagramm-Bibliothek: ein SVG, das mit der
// Karte mitwächst. Werte beim Darüberfahren oder Antippen; für Screenreader liegt dieselbe Tabelle daneben.
// Unter SCHMAL px wären zwölf Monate gequetscht: dann ein Halbjahr mit Umschalter (gleiche Achse für beide Hälften),
// und die Werte stehen unter dem Diagramm, statt es zu verdecken.

const MONATE = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez'];
const HOEHE = 208;
const SCHMAL = 520;
const LINKS = 52;
const UNTEN = 24;
const OBEN = 10;

// Runde Achse mit höchstens fünf Schritten (1, 2, 2,5, 5 × Zehnerpotenz)
function achse(maxCent) {
  const roh = Math.max(maxCent, 100) / 4;
  const potenz = 10 ** Math.floor(Math.log10(roh));
  const schritt = [1, 2, 2.5, 5, 10].map((f) => f * potenz).find((s) => s >= roh);
  const oben = Math.ceil(Math.max(maxCent, 100) / schritt) * schritt;
  return { oben, striche: Array.from({ length: Math.round(oben / schritt) + 1 }, (_, i) => i * schritt) };
}

function achsenText(cent) {
  if (cent === 0) return '0 €';
  const euro = cent / 100;
  return euro >= 1000
    ? `${(euro / 1000).toLocaleString('de-DE', { maximumFractionDigits: 1 })} T€`
    : `${euro.toLocaleString('de-DE', { maximumFractionDigits: 2 })} €`;
}

function saeule(x, breite, oben, unten) {
  const r = Math.min(4, breite / 2, unten - oben);
  return `M${x},${unten}V${oben + r}q0,${-r} ${r},${-r}h${breite - 2 * r}q${r},0 ${r},${r}V${unten}z`;
}

function Legende({ farbe, children }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-[3px] ${farbe}`} />
      {children}
    </span>
  );
}

function Werte({ m, titel }) {
  return (
    <>
      <div className="font-bold">{titel}</div>
      {[
        ['Einnahmen', m.einnahmen_cent],
        ['Ausgaben', m.ausgaben_cent],
        ['Saldo', m.einnahmen_cent - m.ausgaben_cent],
      ].map(([label, cent]) => (
        <div key={label} className="flex justify-between gap-3 tabular-nums">
          <span>{label}</span>
          <span>{formatEuro(cent)}</span>
        </div>
      ))}
    </>
  );
}

export default function MonatsVerlauf({ monate, jahr }) {
  const ref = useRef(null);
  const [breite, setBreite] = useState(0);
  const [aktiv, setAktiv] = useState(null);
  // Halbjahr 0/1: startet dort, wo zuletzt etwas gebucht ist
  const letzter = monate.reduce((l, w, i) => (w.einnahmen_cent > 0 || w.ausgaben_cent > 0 ? i : l), 0);
  const [halbjahr, setHalbjahr] = useState(letzter < 6 ? 0 : 1);
  useEffect(() => {
    setHalbjahr(letzter < 6 ? 0 : 1);
    setAktiv(null);
  }, [monate, letzter]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const messen = () => setBreite(el.clientWidth);
    messen();
    const ro = new ResizeObserver(messen);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const { oben, striche } = achse(Math.max(...monate.flatMap((m) => [m.einnahmen_cent, m.ausgaben_cent])));
  const boden = HOEHE - UNTEN;
  const y = (cent) => boden - (cent / oben) * (boden - OBEN);
  const schmal = breite > 0 && breite < SCHMAL;
  const ab = schmal ? halbjahr * 6 : 0;
  const sichtbar = schmal ? monate.slice(ab, ab + 6) : monate;
  const feld = Math.max(0, (breite - LINKS) / sichtbar.length);
  const balken = Math.max(3, Math.min(20, (feld - 8) / 2));
  const m = aktiv === null ? null : monate[aktiv];

  return (
    <div className="mt-5">
      {schmal && (
        <div role="group" aria-label="Halbjahr" className="mb-3 grid grid-cols-2 gap-1 rounded-[10px] bg-ink/[0.06] p-1">
          {['Jan–Jun', 'Jul–Dez'].map((text, i) => (
            <button
              key={text}
              type="button"
              aria-pressed={halbjahr === i}
              onClick={() => {
                setHalbjahr(i);
                setAktiv(null);
              }}
              className={`min-h-[44px] rounded-lg text-sm font-bold outline-none focus-visible:ring-2 focus-visible:ring-royal/40 ${
                halbjahr === i ? 'bg-paper text-royal shadow-sm' : 'text-ink/70'
              }`}
            >
              {text}
            </button>
          ))}
        </div>
      )}
      <div className="flex gap-4 text-[13px] text-ink/70">
        <Legende farbe="bg-royal">Einnahmen</Legende>
        <Legende farbe="bg-[#7b8296]">Ausgaben</Legende>
      </div>
      {/* Beim Loslassen mit dem Finger bleibt der Monat gewählt, nur die Maus blendet ihn beim Verlassen aus. */}
      <div
        ref={ref}
        className="relative mt-2"
        style={{ height: HOEHE }}
        onPointerLeave={(e) => e.pointerType === 'mouse' && setAktiv(null)}
      >
        {breite > 0 && (
          <svg width={breite} height={HOEHE} aria-hidden="true" className="block">
            {striche.map((s) => (
              <g key={s}>
                <line x1={LINKS} x2={breite} y1={y(s)} y2={y(s)} className="stroke-ink/10" />
                <text x={0} y={y(s) + 4} className="fill-ink/70 text-xs tabular-nums">
                  {achsenText(s)}
                </text>
              </g>
            ))}
            {sichtbar.map((w, n) => {
              const i = ab + n;
              const mitte = LINKS + feld * n + feld / 2;
              return (
                <g key={w.monat}>
                  {aktiv === i && (
                    <rect x={LINKS + feld * n} y={0} width={feld} height={boden} rx="8" className="fill-royal/[0.07]" />
                  )}
                  {w.einnahmen_cent > 0 && (
                    <path d={saeule(mitte - balken - 1, balken, y(w.einnahmen_cent), boden)} className="fill-royal" />
                  )}
                  {w.ausgaben_cent > 0 && (
                    <path d={saeule(mitte + 1, balken, y(w.ausgaben_cent), boden)} className="fill-[#7b8296]" />
                  )}
                  <text x={mitte} y={HOEHE - 5} textAnchor="middle" className="fill-ink/70 text-xs">
                    {MONATE[i]}
                  </text>
                  <rect
                    data-monat={w.monat}
                    x={LINKS + feld * n}
                    y={0}
                    width={feld}
                    height={HOEHE}
                    fill="transparent"
                    onPointerEnter={() => setAktiv(i)}
                    onPointerDown={() => setAktiv(i)}
                  />
                </g>
              );
            })}
          </svg>
        )}
        {m && !schmal && (
          <div
            className="pointer-events-none absolute top-0 z-10 w-48 rounded-[10px] bg-ink px-3 py-2 text-[13px] leading-snug text-paper shadow-lg"
            style={{ left: Math.max(0, Math.min(breite - 192, LINKS + feld * aktiv + (aktiv < 6 ? feld + 4 : -196))) }}
          >
            <Werte m={m} titel={`${MONATE[aktiv]} ${jahr}`} />
          </div>
        )}
      </div>
      {schmal && (
        <div className="mt-2 min-h-[76px] text-[13px] leading-snug" aria-live="polite">
          {m ? (
            <Werte m={m} titel={`${MONATE[aktiv]} ${jahr}`} />
          ) : (
            <span className="text-ink/70">Tippe auf einen Monat, um die Werte zu sehen.</span>
          )}
        </div>
      )}
      <div className="sr-only">
        <table>
          <caption>Einnahmen und Ausgaben je Monat {jahr}</caption>
          <thead>
            <tr>
              <th scope="col">Monat</th>
              <th scope="col">Einnahmen</th>
              <th scope="col">Ausgaben</th>
            </tr>
          </thead>
          <tbody>
            {monate.map((w, i) => (
              <tr key={w.monat}>
                <th scope="row">{MONATE[i]}</th>
                <td>{formatEuro(w.einnahmen_cent)}</td>
                <td>{formatEuro(w.ausgaben_cent)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
