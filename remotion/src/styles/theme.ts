/**
 * Color palettes and style constants for each caption preset.
 */

/**
 * Distance (px) from the bottom of the 1080x1920 frame to the bottom of the caption.
 *
 * Layout assumption: chess board on top (~0-1155px), face cam below (~1155-1920px).
 * 500px puts the caption roughly 70-75% of the way up the face cam, in the gap
 * between the top of the head and the wall above, so the face stays visible.
 * Raise it to move captions up, lower it to move them down.
 */
export const CAPTION_BOTTOM_PX = 500;

export const BOLD_THEME = {
  textColor: "#FFFFFF",
  activeColor: "#FFD700", // Yellow highlight on active word
  shadowColor: "#000000",
  backgroundColor: "transparent",
};

export const BOUNCE_THEME = {
  textColor: "#FFFFFF",
  shadowColor: "#000000",
  backgroundColor: "transparent",
  // Rotating bright colors per page
  rotatingColors: [
    "#00FFFF", // Cyan
    "#FF00FF", // Magenta
    "#00FF00", // Lime
    "#FFFF00", // Yellow
    "#FF6600", // Orange
    "#FF0066", // Hot pink
  ],
};

export const CLEAN_THEME = {
  textColor: "#FFFFFF",
  activeColor: "#E0E0E0", // Subtle lighter white for active word
  shadowColor: "rgba(0, 0, 0, 0.6)",
  backgroundColor: "transparent",
};
