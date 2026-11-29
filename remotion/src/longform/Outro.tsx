import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { z } from "zod";
import { GridBackdrop } from "./Background";
import { EloMeter } from "./EloMeter";
import { Socials } from "./Socials";
import { C, FONT_DISPLAY, LAYOUT, SERIES_TITLE, ensureLongformFonts } from "./theme";

ensureLongformFonts();

export const OutroPropsSchema = z.object({
  elo: z.number().nullable(),
  seriesType: z.enum(["bullet", "blitz", "rapid"]),
  episode: z.number().int().min(1),
});
export type OutroProps = z.infer<typeof OutroPropsSchema>;

/** 15 s outro. The right half (x 960–1880) stays empty for YouTube end-screen elements. */
export const Outro: React.FC<OutroProps> = ({ elo, seriesType, episode }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const opacity = interpolate(frame / fps, [0, 0.5], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return (
    <AbsoluteFill>
      <GridBackdrop />
      <div
        style={{
          position: "absolute",
          left: LAYOUT.outroLeft.x,
          width: LAYOUT.outroLeft.w,
          top: 0,
          bottom: 0,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          gap: 56,
          opacity,
        }}
      >
        <div
          style={{
            fontFamily: FONT_DISPLAY,
            // Plan said 96px, but at 96px the line is ~880px wide and crosses x=960 into the
            // area reserved for YouTube end screens; 84px keeps it inside x 96–900.
            fontSize: 84,
            fontWeight: 900,
            lineHeight: 1,
            letterSpacing: "0.02em",
            color: C.text,
            textShadow: `0 0 10px ${C.neon2}, 0 0 40px ${C.neon2}`,
            whiteSpace: "nowrap",
          }}
        >
          {SERIES_TITLE}
          <div style={{ marginTop: 16, fontSize: 40, fontWeight: 500, letterSpacing: "0.12em",
                        color: C.neon1, textShadow: `0 0 16px ${C.neon1}` }}>
            EPISODE {episode}
          </div>
        </div>
        <EloMeter elo={elo} seriesType={seriesType} width={760} />
        <div style={{ fontFamily: FONT_DISPLAY, fontSize: 40, fontWeight: 500, color: C.neon1,
                      textShadow: `0 0 16px ${C.neon1}` }}>
          Thanks for watching
        </div>
        <Socials />
      </div>
    </AbsoluteFill>
  );
};
