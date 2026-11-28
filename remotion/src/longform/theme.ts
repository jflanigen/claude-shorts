/**
 * "Synthwave Grid" theme for the Road to 2000 long-form (YouTube) mode.
 *
 * Source of truth for the TS side. The Python side duplicates the layout rectangles in
 * scripts/longform_lib.py (GAME_WIN, CAM_WIN, radii) — keep both in sync.
 * All coordinates are output pixels of the 1920x1080 frame.
 */
import { continueRender, delayRender, staticFile } from "remotion";

export const W = 1920;
export const H = 1080;
export const FPS = 60;
export const TITLE_SECONDS = 3.0;
export const OUTRO_SECONDS = 15.0;

export const C = {
  bg: "#0A0B1E",
  neon1: "#00F0FF",
  neon2: "#FF2BD6",
  text: "#E8F7FF",
  sub: "#7A86B8",
  track: "#1A1C3A",
  glow: "#1B1450",
  gradient: "linear-gradient(90deg, #00F0FF, #FF2BD6)",
} as const;

export type Rect = { x: number; y: number; w: number; h: number };

export const LAYOUT = {
  /** Video window for the game crop (source 1000x1166 scaled by 0.884). */
  gameWin: { x: 48, y: 24, w: 884, h: 1031 } as Rect,
  gameRadius: 14,
  /** Border drawn into the background, just outside the window. */
  gameBorder: { x: 46, y: 22, w: 888, h: 1035 } as Rect,
  gameBorderWidth: 2,
  gameBorderRadius: 16,
  /** Video window for the full face cam (source 1080x608 → 760x428). */
  camWin: { x: 1068, y: 262, w: 760, h: 428 } as Rect,
  camRadius: 20,
  camBorder: { x: 1064, y: 258, w: 768, h: 436 } as Rect,
  camBorderWidth: 4,
  camBorderRadius: 24,
  /** Elo meter block (label row + track). Space above it is reserved for later use. */
  meter: { x: 1068, y: 100, w: 760 },
  socials: { x: 1068, y: 752 },
  /** Outro: left half holds content; right half (x 960–1880) stays empty for end screens. */
  outroLeft: { x: 96, w: 804 },
} as const;

export const SERIES_TITLE = "ROAD TO 2000";
export const METER_MIN = 1000;
export const METER_MAX = 2000;

export const meterFill = (elo: number | null | undefined): number => {
  if (elo === null || elo === undefined || Number.isNaN(elo)) return 0;
  return Math.max(0, Math.min(1, (elo - METER_MIN) / (METER_MAX - METER_MIN)));
};

export const SOCIALS = [
  { platform: "YouTube", handle: "bink425", icon: "youtube" },
  { platform: "Instagram", handle: "bink425", icon: "instagram" },
  { platform: "TikTok", handle: "bink425chess", icon: "tiktok" },
] as const;

export const FONT_DISPLAY = "Orbitron, sans-serif";
export const FONT_BODY = "Inter, sans-serif";

/**
 * Fonts are bundled (OFL, remotion/public/fonts/) instead of fetched from Google Fonts so
 * rendering never needs the network. Variable fonts cover Orbitron 500/700/900 and
 * Inter 400/500/600.
 */
let fontsRequested = false;
export const ensureLongformFonts = () => {
  if (fontsRequested || typeof document === "undefined") return;
  fontsRequested = true;
  const handle = delayRender("Loading long-form fonts");
  const faces = [
    new FontFace("Orbitron", `url(${staticFile("fonts/Orbitron-Variable.ttf")}) format('truetype')`, {
      weight: "400 900",
    }),
    new FontFace("Inter", `url(${staticFile("fonts/Inter-Variable.ttf")}) format('truetype')`, {
      weight: "100 900",
    }),
  ];
  Promise.all(faces.map((f) => f.load()))
    .then((loaded) => {
      loaded.forEach((f) => document.fonts.add(f));
      continueRender(handle);
    })
    .catch((err) => {
      console.error("Long-form font load failed", err);
      continueRender(handle);
    });
};
