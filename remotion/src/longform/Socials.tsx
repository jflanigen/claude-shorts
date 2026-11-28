import React from "react";
import { siInstagram, siTiktok, siYoutube } from "simple-icons";
import { C, FONT_BODY, FONT_DISPLAY, SOCIALS } from "./theme";

// Official brand marks (simple-icons, CC0), tinted to the theme's neon.
const ICONS: Record<string, string> = {
  youtube: siYoutube.path,
  instagram: siInstagram.path,
  tiktok: siTiktok.path,
};

export const Socials: React.FC<{ style?: React.CSSProperties }> = ({ style }) => (
  <div style={{ display: "flex", flexDirection: "column", gap: 26, ...style }}>
    {SOCIALS.map((s) => (
      <div key={s.platform} style={{ display: "flex", alignItems: "center", gap: 24 }}>
        <svg
          viewBox="0 0 24 24"
          width={58}
          height={58}
          style={{ flex: "none", filter: `drop-shadow(0 0 6px ${C.neon1})` }}
        >
          <path d={ICONS[s.icon]} fill={C.neon1} />
        </svg>
        <div style={{ lineHeight: 1.15 }}>
          <div
            style={{
              fontFamily: FONT_BODY,
              fontWeight: 500,
              fontSize: 20,
              letterSpacing: "0.14em",
              textTransform: "uppercase",
              color: C.sub,
              lineHeight: 1.1,
            }}
          >
            {s.platform}
          </div>
          <div style={{ fontFamily: FONT_DISPLAY, fontWeight: 500, fontSize: 38, color: C.text }}>
            {s.handle}
          </div>
        </div>
      </div>
    ))}
  </div>
);
