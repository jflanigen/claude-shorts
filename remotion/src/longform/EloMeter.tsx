import React from "react";
import { C, FONT_DISPLAY, SERIES_TITLE, meterFill } from "./theme";

export const EloMeter: React.FC<{
  elo: number | null;
  seriesType: "bullet" | "blitz" | "rapid";
  width: number;
  style?: React.CSSProperties;
}> = ({ elo, seriesType, width, style }) => {
  const fill = meterFill(elo);
  return (
    <div style={{ width, ...style }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "baseline",
          fontFamily: FONT_DISPLAY,
        }}
      >
        <span style={{ fontSize: 30, fontWeight: 500, letterSpacing: "0.12em", color: C.sub }}>
          {SERIES_TITLE}
        </span>
        <strong style={{ fontSize: 44, fontWeight: 700, letterSpacing: "0.04em", color: C.text }}>
          {elo ?? "—"}
        </strong>
      </div>
      <div
        style={{
          marginTop: 14,
          height: 20,
          borderRadius: 10,
          background: C.track,
          overflow: "visible",
          position: "relative",
        }}
      >
        <div
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            height: "100%",
            width: `${fill * 100}%`,
            borderRadius: 10,
            background: C.gradient,
            boxShadow: `0 0 14px ${C.neon2}`,
          }}
        />
      </div>
      <div
        style={{
          marginTop: 14,
          fontFamily: FONT_DISPLAY,
          fontSize: 30,
          fontWeight: 500,
          letterSpacing: "0.12em",
          color: C.sub,
          textAlign: "left",
        }}
      >
        {seriesType.toUpperCase()}
      </div>
    </div>
  );
};
