import React from "react";
import { Composition } from "remotion";
import { ProductFilm, type FilmData } from "./Composition";
import impact from "../public/impact.json";
import walkthrough from "../public/walkthrough.json";
export const RemotionRoot: React.FC = () => (
  <>
    {[
      ["Impact", impact],
      ["Walkthrough", walkthrough],
    ].map(([id, data]) => (
      <Composition
        key={id as string}
        id={id as string}
        component={ProductFilm}
        durationInFrames={Math.round((data as FilmData).duration * 30)}
        width={1920}
        height={1080}
        fps={30}
        defaultProps={{ film: data as FilmData }}
      />
    ))}
  </>
);
