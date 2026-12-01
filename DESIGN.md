# vrwb_tab — Design-System (Royal-Blau, VRWB CI v1.0)

Verbindliche Marken- und Farbnorm von **Tab**: Wortmarke **`vrwb_tab`**, Favicon
**`t_`**, Palette **Royal** auf Ink und Paper. Roboto + Roboto Mono, selbst gehostet
über `@fontsource` (kein Google-Fonts-CDN).

## 0. Stand und Bezug zu den anderen Design-Dokumenten

- **Referenz der VRWB-CI** ist `DESIGN.md` im Repo `Suite` (vrwb_suite, Stand
  04.10.2026, Design v3). Tab setzt die Marke nach CI v1.0 und die Dichte-Norm v2
  um (§1–§4). Der v3-Tokensatz der Suite (Canvas-Fläche, `--pos`/`--neg`/`--warn`,
  Schatten- und Radien-Tokens, `--control-height`) ist in Tab **nicht** umgesetzt.
  Abweichungen vom Stand v3, ehrlich gezählt: 7 native `window.confirm`-Dialoge;
  30 Schriftgrößen unter 12 px (`text-[8px]`–`text-[11px]`, u. a. `.eyebrow` mit
  11 px); Überschriften mit −0,01 em statt −0,035 em; Signal- und Grautöne als
  Tailwind-Klassen (`bg-red-600`, `ink/NN`) statt als Tokens. Die Angleichung an
  v3 steht aus.
- **`DESIGN.shared.md`** ist das Fin.Co-Design-System (Mint, Dichte v2) und nur
  als Vorlage übernommen. In Tab gilt es **ausschließlich für Dichte und
  Komponentenmaße** (44 px Touch mobil, kompakt ab `sm:`, `.btn`, `.input`,
  `.field-label`, `.eyebrow`, Dropdown, Modal, Formular-Raster). **Palette,
  Kontrastregel und Marke gelten daraus nicht**: Mint, das Fin.Co-Schwarz und die
  Fin.Co-Wortmarke sind in Tab durch Royal, Ink `#161a24` und `vrwb_tab`
  ersetzt. Bei Widerspruch gewinnt dieses Dokument (Farbe, Kontrast, Marke).

## 1. Tokens (`frontend/tailwind.config.js`)

```js
colors: {
  royal: { DEFAULT: '#2947c9', soft: '#aeb9ee' },
  ink:  '#161a24',
  paper:'#ffffff',
}
```

`<meta name="theme-color" content="#2947c9">`.

## 1b. Wortmarke, Produkt-Lockup & Bildmarke — VRWB CI v1.0 (verbindlich)

Quelle (Source of Truth) der Konvention: claude.ai-Design-Projekt **„VRWB
Markenidentität"** (`VRWB Corporate Identity.dc.html`; das Design-Projekt
gewinnt). Den umgesetzten Stand der CI beschreibt `Suite/DESIGN.md`. Konvention:

- **Wortmarke** `vrwb` = gesetzter Text, **immer klein**, Roboto **900**, Laufweite
  **−4,5 %** (`tracking-wordmark`). Cursor `_` in Royal = einziges grafisches Element.
- **Signatur-Lockup** (CI-Update; `SignaturLockup` in `components/Wordmark.jsx`; **seit
  2026-10-27 nicht mehr im App-Header** — die Royal-Seitenleiste trägt `Wordmark onRoyal`, wie
  recap): handschriftliche **Signatur in Royal** (Pfad aus
  `logo-clean.svg` des Design-Projekts, als **Inline-SVG in `currentColor`** — kein
  CSS-Mask, das rendert nicht überall) + **Haarlinie** (`ink/15`) + rechts der
  **Standalone-Lockup `vrwb_tab`** (keine Subline-Variante im Header).
- **Produkt-Lockup „Standalone"** (`Wordmark`, default): **`vrwb_tab`** — Unterstrich =
  Trenner in Royal, Toolname in **Roboto Mono 500 Royal**, ~0,83× Größe, Laufweite −1 %
  (`tracking-toolname`). Toolnamen immer klein, ein Wort. Einsatz: Login-Hero, Footer,
  Browser-Titel. Auf Ink: `vrwb` weiß, `_tab` in **Royal Soft**.
- **Blink** (`.wordmark-cursor-blink`, 1.2 s steps) nur für den Cursor der puren
  Dachmarken-Wortmarke im Hero (Login-Fußzeile `vrwb_`) — nie im Standalone-Lockup
  (dort ist `_` Trenner, kein Cursor) und nie in der App-Nav.
- **Bildmarke/Favicon**: Anfangsbuchstabe + Cursor (`t_`) weiß/royal-soft auf Royal,
  abgerundetes Quadrat mit Radius ≈ 23 % der Kante (`frontend/public/favicon.svg`).
  Wortmarke und Bildmarke nie nebeneinander doppeln.
- Nie „Tab"/„TAB"/„VRWB" setzen, nicht sperren/stauchen, keine Schatten/Verläufe/Outlines.
- Roboto Mono self-hosted via `@fontsource/roboto-mono` (500), Tailwind `font-mono`.

## 2. Contrast rule (royal blue is a *dark* accent)

- **Foreground on an accent fill = white (`paper`).** White on `#2947c9` ≈ 7.4:1;
  ink on blue ≈ 2.4:1 (fails).
- **Blue is allowed as a text color** (active nav, eyebrow, links, icons) —
  blue on white ≈ 7.4:1.

So: blue buttons/fills use white text, and blue may be used as a text color.

## 3. Building blocks (`frontend/src/index.css`)

- `.btn` + `.btn-primary` (`bg-royal text-paper`), `.btn-outline`, `.btn-danger`,
  `.btn-ghost`, `.btn-sm`.
- `.card` = `rounded-2xl border border-ink/10 bg-paper shadow-sm`.
- `.input`, `.field-label` (`text-xs font-medium text-ink/60`), `.eyebrow`
  (`text-royal`, uppercase).
- Focus ring everywhere: `ring-royal/40`.

## 4. Rules

- **No native `<select>`** — use the custom `Dropdown` (`components/Dropdown.jsx`,
  `variant="ghost"` für Inline-Werte), keyboard-operable.
- Icons: inline SVG, `stroke-2`, `currentColor`, je Komponente inline (keine
  gemeinsame Icon-Datei). No icon package.
- Modals: `role="dialog"`, `aria-modal`, ESC closes (`components/Modal.jsx`).
- Headings: Roboto **900**, `tracking-tight`; an `.eyebrow` kicker above the H1.
- Responsive: card layout on mobile; nothing scrolls horizontally.
- **Überfällig ist Bernstein, nie Rot** (übernommen aus vrwb_flow, 2026-11-14): Rot (`neg`) bleibt für Fehler und harte
  Endzustände (storniert, gesperrt, abgelehnt). Überfällige Rechnungen, Belege, Fristen und abgelaufene Angebote nutzen
  `kind="late"` / `ton="late"` (`PageParts.jsx`) und stehen **immer auch als Wort** da — ein Zustand ist nie nur eine Farbe.
- **Fristen in Worten:** `<Frist datum=… />` bzw. `lib/fristWorte.js` („fällig in 3 Wochen“, „34 Tage überfällig“), das Datum
  ist der Tooltip. Ausnahme Mahnwesen: dort die genaue Zahl der Verzugstage, weil sie rechtlich zählt.
- **Liste links, offene Sache rechts** (Rechnungen, `RechnungsListe` in `pages/Rechnungen.jsx`, Muster aus vrwb_flow, 2026-11-14):
  ab 1280 px steht links die Liste (18rem, scrollt mit der Seite — ein Scrollbalken je Seite; die offene Rechnung bleibt stehen, solange sie kurz ist; Punkt + Name + Nummer/Zustandswort + Betrag) und rechts
  die gewählte Rechnung: Eyebrow mit Nummer, Name, Betrag, Zustandszeile, **eine** Hauptaktion als Textknopf (`hauptaktion()`:
  senden → Zahlung erfassen → mahnen, sonst PDF), alle anderen Aktionen als Icons, darunter Positionen, Notiz, Verlauf.
  Darunter (Handy, schmale Fenster) bleiben die Zeilen mit Icons. Zeile und offene Rechnung nutzen dieselben Bausteine
  (`zustandZeile`, `aktionen`, `verlauf`) — nichts doppelt pflegen. Punkt in der Liste: versendet = offener Ring,
  überfällig = gefüllt (nie nur über Farbe).
- **Einstellungen sind ein Fenster** (`components/EinstellungenFenster.jsx`, Aufbau wie vrwb_flow, 2026-11-14): links die
  Bereiche auf `surface` (E-Mail, Passkeys, KI-Assistenten, Steuerberatung), rechts Titel und Inhalt, 980 × 680 px; am Handy
  der ganze Schirm mit den Bereichen als Reihe oben. Im Profil-Menü stehen nur noch Einstellungen, Neuigkeiten, Abmelden.
  Die Inhalte sind die bisherigen Dialoge und laufen „eingebettet“ (`Eingebettet`-Context in `Modal.jsx`: kein eigenes
  Overlay, kein eigener Titel, kein „Fertig“). **Ein eingebetteter Inhalt darf selbst kein `Modal` öffnen** (es würde
  ebenfalls eingebettet statt als Fenster erscheinen). Neuer Bereich = Eintrag in `BEREICHE`.
- **„Neue Version verfügbar“** (`components/NeueVersion.jsx`, Pflicht für jede PWA, Hub `design/vorlagen/app-shell.md` §4):
  Leiste unten mittig, am Handy über der Tab-Leiste; lädt nie von selbst neu. Voraussetzung: `index.html` mit `no-cache`
  (`frontend/nginx.conf`).

## 6. Layout im Recap-Stil (Royal-Seitenleiste, seit 2026-10-27)

Vorbild ist das Hauptfenster von `vrwb-recap` (Hub `design/vorlagen/mac-fenster.md`, Idee B), auf
das Web übertragen. **Ohne Welle** (die ist recap-Sprache, Lars 2026-10-27).

- **Seitenleiste** (`components/Sidebar.jsx`): Royal, 262 px, ab `lg` fest links. Nur Weiß mit Alpha
  auf Royal, Text mindestens 78 %. Wortmarke `Wordmark onRoyal`, „Neue Buchung" als weißer Knopf mit
  Royal-Schrift, Icon-Knopf „Belege hochladen", Gewerbe + Jahr als helle Kapseln
  (`Dropdown variant="onRoyal"`), die **„Jetzt"-Zeile** (Fläche 10 %) = Beleg-Eingang mit rundem
  Knopf, Nav-Zeilen 38 px (aktiv weiße Fläche 18 % + fett), Abschnitt „Weitere", unten die
  Profilzeile.
- **Handy/Tablet (unter `lg`):** Royal-Leiste oben (Wortmarke, Eingang-Knopf mit Zähler, Menü),
  **Schublade** = dieselbe Seitenleiste von links, **Tab-Leiste unten** (64 px: Buchungen,
  Rechnungen, Check, Mehr). Touch-Ziele 44 px; Zeilenaktionen rutschen unter den Text.
- **Arbeitsfläche Glas auf Verlauf** (seit 2026-12-01, siehe §7; vorher weiß, `max-w-5xl`). Seitentitel `.page-title` (34/900, −0,035 em),
  darunter eine leise Zeile. **Zeilen statt Karten** (`components/PageParts.jsx`): Icon im Kreis
  (Einnahme Royal-Tint, Ausgabe Ink-Tint, überfällig rot), Titel 15/700, Zustandszeile 13 in
  `ink/60`, Betrag rechts (Einnahme Royal), Icon-Knöpfe als Aktionen. Abschnittskopf = Eyebrow +
  Zahl in Mono. `.card` ist flach (keine Schatten); schwebende Flächen (Modal, Menüs) behalten
  ihren Schatten.
- **Neue Tokens:** `canvas` `#f3f5fa` (Fläche der Beleg-Vorschau) und `surface` `#f7f8fc`
  (Träger des Umschalters). Der Umschalter „Ausgabe | Einnahme" im Verbuchen-Fenster folgt
  `VrwbSwitch` (Träger `surface`, aktiv weiß mit Royal-Text).
- **Stand der Umstellung (2026-10-27):** Alle Seiten sind auf Zeilen umgestellt (Buchungen,
  Rechnungen mit Abos, Jahres-Check, AfA, Fahrten, Export, Gewerbe, Einrichtung). Zustände stehen
  als Wort in Zustandsfarbe (`Zustand`: leise, Royal, Warnung `#9a5900`, Fehler `#c0392b`,
  positiv `#177245` für bezahlt/erledigt), Hinweise als Band (`Hinweis`: Info Royal-Tint, Warnung
  gelb, Fehler rot), Kennzahlen als flache Reihe mit Haarlinien (`Kennzahlen`). Der Export bietet
  seine Downloads als Zeilen mit Beschreibung und einem Icon-Knopf an, das Summenblatt als Zeilen
  (Zeilennummer im Kreis). Die Einrichtung ist eine Liste aufklappbarer Zeilen.
- **Dialoge (2026-10-27):** `components/Modal.jsx` ist der Recap-Dialog: weiße Karte, Radius 16,
  Titel 26/900 (−0,035 em) links mit leiser Zeile darunter (`subtitle`), rechts das Schließen-Kreuz
  (Icon-Knopf, 44 px am Handy), `flush` für Dialoge, die sich selbst gestalten (Verbuchen-Fenster).
  `components/DialogParts.jsx`: **`Schalter`/`SchalterZeile`** statt Häkchen (Royal an, Ink-Tint
  aus; Zeile mit Haarlinie oben, Titel 15/700 + Erklärsatz 13), **`DialogFuss`** (Haarlinie, Aktionen
  rechts, Nebenaktion links, am Handy gestapelt), **`Gruppe`** (Eyebrow + Inhalt),
  **`PositionenEditor`** (Rechnung + Abo: je Position eine `surface`-Fläche statt Rahmen).
  Info-Kästen sind `Hinweis`. Gewerbe, AfA, Rechnung, Senden, Abo, Mail, Kontakte (Zeilen mit
  Icon-Knöpfen) und Neuigkeiten folgen dem; keine Chips, keine Kartenrahmen im Dialog.

## 7. Glas (seit 2026-12-01)

Lars, 2026-12-01: „So apple glass like“, Entwurf A „Helles Glas“, danach einheitlich auf allen Menüseiten. Gilt für alles im
`Layout`; Anmeldung, Steuerberatungs-Ansicht (`BeraterLayout`) und Fenster (`Modal`) bleiben deckend weiß.

- **Hintergrund** (`.glas-hintergrund`, im `Layout`): fester Verlauf aus Royal und Royal Soft auf `canvas`, scrollt nicht mit.
- **Übersicht = Karten** (`.glas-karte`), bis 1720 px breit. Das ist die einzige Seite mit Karten; überall sonst gilt weiter
  „Zeilen statt Karten“ (§6).
- **Alle anderen Seiten = ein Blatt** (`.glas-blatt`) um den ganzen Inhalt, höchstens 1200 px breit, damit Zeilen nicht
  auseinandergezogen werden. Neue Seiten bekommen es automatisch.
- **Lesbarkeit geht vor Durchsicht:** gedämpfter Text ist innerhalb von `.glas-buehne` dunkler (`ink/60` und `ink/70` → 78 %,
  `ink/45` → 62 %). Nachgerechnet, wo sich alle Farbflächen überlagern: Text mindestens 4,5:1, große Jahreszahl und graue
  Säulen mindestens 3:1. Wer Verlauf oder Deckkraft (74 %) ändert, rechnet neu.
- **Keine Stapel-Ebene um den Seiteninhalt** (`isolate`, `z-index`, `filter`, `backdrop-filter`, `transform`): `Modal` liegt mit
  `position: fixed` in der Seite und würde sonst am Blatt hängen oder unter die Seitenleiste rutschen. Deshalb sitzt das Glas
  des Blatts auf `::before`. In einer `.glas-karte` nie ein `Modal` oder Auswahlmenü öffnen.
- **Rückfall:** ohne `backdrop-filter`, bei reduzierter Transparenz oder erhöhtem Kontrast sind die Flächen deckend weiß; in den
  beiden letzten Fällen fällt auch der Verlauf weg.
- **Aufbau der Übersicht:** ab 1400 px zwei unabhängige Spalten (links Vorschläge, Ergebnis mit Verlauf, § 19 und Forderungen,
  Buchungen; rechts Aufgaben und größte Ausgaben). Karten behalten ihre Höhe, nichts wird leer aufgezogen. Darunter `contents` +
  `order`. Der Vorschlag steht ab 1700 px zweispaltig.
- **Diagramme:** Einnahmen Royal, Ausgaben Grau `#7b8296` (bewusst neutral, Royal bleibt der einzige Akzent), immer mit Legende und
  einer Tabelle für Screenreader. Schmaler als 520 px: ein Halbjahr mit Umschalter, Werte unter dem Diagramm (nie zwölf
  gequetschte Monate).
