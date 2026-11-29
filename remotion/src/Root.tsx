import { Composition } from "remotion";
import { ShortVideo } from "./ShortVideo";
import { ShortVideoPropsSchema } from "./types";
import { Background, BackgroundPropsSchema } from "./longform/Background";
import { TitleCard, TitleCardPropsSchema } from "./longform/TitleCard";
import { Outro, OutroPropsSchema } from "./longform/Outro";
import { FPS as LF_FPS, H as LF_H, OUTRO_SECONDS, TITLE_SECONDS, W as LF_W } from "./longform/theme";

export const Root: React.FC = () => {
  return (
    <>
      <Composition
        id="ShortVideo"
        component={ShortVideo}
        width={1080}
        height={1920}
        fps={30}
        durationInFrames={30 * 30}
        schema={ShortVideoPropsSchema}
        defaultProps={{
          clipSrc: "",
          sourceWidth: 1920,
          sourceHeight: 1080,
          crop: { x: 0, y: 0, w: 607, h: 1080 },
          cropKeyframes: [],
          captions: [],
          captionStyle: "bold" as const,
          hookLine1: "",
          hookLine2: "",
          showProgressBar: true,
          durationInSeconds: 30,
          fps: 30,
        }}
        calculateMetadata={({ props }) => {
          return {
            durationInFrames: Math.ceil(props.durationInSeconds * props.fps),
            fps: props.fps,
            width: 1080,
            height: 1920,
          };
        }}
      />
      {/* Long-form (YouTube) mode assets */}
      <Composition
        id="LongformBackground"
        component={Background}
        width={LF_W}
        height={LF_H}
        fps={LF_FPS}
        durationInFrames={1}
        schema={BackgroundPropsSchema}
        defaultProps={{ elo: 1564, seriesType: "bullet" as const }}
      />
      <Composition
        id="LongformTitle"
        component={TitleCard}
        width={LF_W}
        height={LF_H}
        fps={LF_FPS}
        durationInFrames={Math.round(TITLE_SECONDS * LF_FPS)}
        schema={TitleCardPropsSchema}
        defaultProps={{ seriesType: "bullet" as const, episode: 1, gameIndex: 1, elo: 1564 }}
      />
      <Composition
        id="LongformOutro"
        component={Outro}
        width={LF_W}
        height={LF_H}
        fps={LF_FPS}
        durationInFrames={Math.round(OUTRO_SECONDS * LF_FPS)}
        schema={OutroPropsSchema}
        defaultProps={{ elo: 1562, seriesType: "bullet" as const, episode: 1 }}
      />
    </>
  );
};
