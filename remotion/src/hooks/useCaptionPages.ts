import { useMemo } from "react";
import { createTikTokStyleCaptions } from "@remotion/captions";
import type { Caption } from "../types";

/**
 * Converts word-level captions into TikTok-style pages using
 * @remotion/captions createTikTokStyleCaptions().
 *
 * Each page groups N words together based on combineTokensWithinMilliseconds.
 * Returns pages with: text, startMs, durationMs, tokens[{text, fromMs, toMs}]
 */
/**
 * How long a page stays on screen after its last word finishes being spoken.
 * @remotion/captions sets a page's durationMs to run until the NEXT page starts,
 * which keeps the last words on screen through any silence (e.g. 15s of thinking
 * during a chess game). We clamp it so captions vanish shortly after speech stops.
 */
export const CAPTION_HOLD_MS = 1500;

/** A pause longer than this between words starts a new caption page. */
export const SILENCE_GAP_MS = 1000;

export const useCaptionPages = (
  captions: Caption[],
  combineMs: number = 800,
  holdMs: number = CAPTION_HOLD_MS
) => {
  return useMemo(() => {
    if (!captions || captions.length === 0) return [];

    // Convert our Caption format to Remotion's expected format
    const remotionCaptions = captions.map((c) => ({
      text: c.text,
      startMs: c.startMs,
      endMs: c.endMs,
      timestampMs: null as number | null,
      confidence: null as number | null,
    }));

    // Split at silences first so words spoken seconds apart never share a page
    // (otherwise a later word would appear on screen before it is spoken).
    const groups: (typeof remotionCaptions)[] = [];
    for (const c of remotionCaptions) {
      const group = groups[groups.length - 1];
      const prev = group?.[group.length - 1];
      if (group && prev && c.startMs - prev.endMs <= SILENCE_GAP_MS) {
        group.push(c);
      } else {
        groups.push([c]);
      }
    }

    const pages = groups.flatMap(
      (group) =>
        createTikTokStyleCaptions({
          captions: group,
          combineTokensWithinMilliseconds: combineMs,
        }).pages
    );

    // Hide each page holdMs after its last token ends instead of at the next page's
    // start. A page never outlives the start of the next one, so newly spoken words
    // always take over immediately.
    return pages.map((page, i) => {
      const lastToken = page.tokens[page.tokens.length - 1];
      if (!lastToken) return page;
      const nextStart = pages[i + 1]?.startMs ?? Infinity;
      const visibleUntil = Math.min(lastToken.toMs + holdMs, nextStart);
      const clampedDuration = Math.max(
        1,
        Math.min(page.durationMs, visibleUntil - page.startMs)
      );
      return { ...page, durationMs: clampedDuration };
    });
  }, [captions, combineMs, holdMs]);
};
