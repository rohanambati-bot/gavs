import React from "react";
import { Composition } from "remotion";
import { ProductFilm, type FilmData } from "./Composition";
import { Pilot, pilotDuration } from "./Pilot";
import impact from "../public/impact.json";
import walkthrough from "../public/walkthrough.json";
export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="DisputePilot"
      component={Pilot}
      {...pilotDuration}
      width={1920}
      height={1080}
    />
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
