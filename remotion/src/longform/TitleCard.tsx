import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { z } from "zod";
import { GridBackdrop } from "./Background";
import { C, FONT_DISPLAY, SERIES_TITLE, ensureLongformFonts } from "./theme";

ensureLongformFonts();

export const TitleCardPropsSchema = z.object({
  seriesType: z.enum(["bullet", "blitz", "rapid"]),
  episode: z.number().int().min(1),
  gameIndex: z.number().int().min(1),
  elo: z.number().nullable(),
});
export type TitleCardProps = z.infer<typeof TitleCardPropsSchema>;

const h2: React.CSSProperties = {
  fontSize: 64,
  fontWeight: 500,
  color: C.neon1,
  textShadow: `0 0 16px ${C.neon1}`,
  textTransform: "uppercase",
  lineHeight: 1.2,
};

export const TitleCard: React.FC<TitleCardProps> = ({ seriesType, episode, gameIndex, elo }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const t = frame / fps;
  const total = durationInFrames / fps;
  const fadeIn = interpolate(t, [0, 0.4], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fadeOut = interpolate(t, [total - 0.3, total], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const scale = interpolate(t, [0, 0.4], [0.96, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill>
      <GridBackdrop />
      <AbsoluteFill
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          textAlign: "center",
          fontFamily: FONT_DISPLAY,
          opacity: Math.min(fadeIn, fadeOut),
          transform: `scale(${scale})`,
        }}
      >
        {/* letter-spacing adds trailing space after the last glyph; pad the left to re-center */}
        <div style={{ ...h2, letterSpacing: "0.3em", paddingLeft: "0.3em" }}>
          {seriesType} · EP {episode}
        </div>
        <div
          style={{
            fontSize: 150,
            fontWeight: 900,
            lineHeight: 1,
            letterSpacing: "0.03em",
            paddingLeft: "0.03em",
            color: C.text,
            textShadow: `0 0 10px ${C.neon2}, 0 0 40px ${C.neon2}`,
            marginTop: 8,
          }}
        >
          {SERIES_TITLE}
        </div>
        <div style={{ ...h2, letterSpacing: "0.2em", paddingLeft: "0.2em", marginTop: 18 + 8 }}>
          GAME {gameIndex}
        </div>
        {elo !== null && (
          <div
            style={{
              marginTop: 90,
              fontSize: 64,
              fontWeight: 700,
              letterSpacing: "0.12em",
              paddingLeft: "0.12em",
              background: C.gradient,
              WebkitBackgroundClip: "text",
              backgroundClip: "text",
              color: "transparent",
              filter: "drop-shadow(0 0 12px rgba(255,43,214,.5))",
              lineHeight: 1.2,
            }}
          >
            {elo} elo
          </div>
        )}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
