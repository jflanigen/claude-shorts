import React from "react";
import { AbsoluteFill } from "remotion";
import { z } from "zod";
import { EloMeter } from "./EloMeter";
import { Socials } from "./Socials";
import { C, LAYOUT, Rect, ensureLongformFonts } from "./theme";

ensureLongformFonts();

/** Background layers 1–4: base, radial glow, 80 px grid, bottom magenta haze. */
export const GridBackdrop: React.FC = () => (
  <AbsoluteFill
    style={{
      backgroundColor: C.bg,
      backgroundImage: [
        "linear-gradient(to bottom, transparent 62%, rgba(255,43,214,0.10) 100%)",
        "repeating-linear-gradient(to right, rgba(0,240,255,0.07) 0 1px, transparent 1px 80px)",
        "repeating-linear-gradient(to bottom, rgba(0,240,255,0.07) 0 1px, transparent 1px 80px)",
        `radial-gradient(ellipse 60% 50% at 75% 40%, ${C.glow} 0, transparent 70%)`,
      ].join(", "),
    }}
  />
);

const Frame: React.FC<{ r: Rect; border: number; radius: number; color: string; glow: string }> = ({
  r,
  border,
  radius,
  color,
  glow,
}) => (
  <div
    style={{
      position: "absolute",
      left: r.x,
      top: r.y,
      width: r.w,
      height: r.h,
      boxSizing: "border-box",
      border: `${border}px solid ${color}`,
      borderRadius: radius,
      background: "#000",
      boxShadow: glow,
    }}
  />
);

export const BackgroundPropsSchema = z.object({
  elo: z.number().nullable(),
  seriesType: z.enum(["bullet", "blitz", "rapid"]),
});
export type BackgroundProps = z.infer<typeof BackgroundPropsSchema>;

/** Static per-game background; ffmpeg overlays the game and cam video into the black windows. */
export const Background: React.FC<BackgroundProps> = ({ elo, seriesType }) => (
  <AbsoluteFill>
    <GridBackdrop />
    <Frame
      r={LAYOUT.gameBorder}
      border={LAYOUT.gameBorderWidth}
      radius={LAYOUT.gameBorderRadius}
      color={C.neon1}
      glow="0 0 18px rgba(0,240,255,.55), 0 0 60px rgba(0,240,255,.22)"
    />
    <Frame
      r={LAYOUT.camBorder}
      border={LAYOUT.camBorderWidth}
      radius={LAYOUT.camBorderRadius}
      color={C.neon2}
      glow="0 0 20px rgba(255,43,214,.7), 0 0 70px rgba(255,43,214,.3)"
    />
    <EloMeter
      elo={elo}
      seriesType={seriesType}
      width={LAYOUT.meter.w}
      style={{ position: "absolute", left: LAYOUT.meter.x, top: LAYOUT.meter.y }}
    />
    <Socials style={{ position: "absolute", left: LAYOUT.socials.x, top: LAYOUT.socials.y }} />
  </AbsoluteFill>
);
