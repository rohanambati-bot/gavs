import React from "react";
import type { Caption } from "@remotion/captions";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  staticFile,
  useCurrentFrame,
} from "remotion";
import { ProductScene, type SceneData } from "./scenes/ProductScene";
export type TimedScene = SceneData & { start: number; duration: number };
export type FilmData = {
  duration: number;
  audio?: string;
  scenes: TimedScene[];
  captions: Caption[];
};
const Captions: React.FC<{ film: FilmData }> = ({ film }) => {
  const f = useCurrentFrame();
  const c = film.captions.find(
    (x) => x.startMs <= (f * 1000) / 30 && x.endMs > (f * 1000) / 30,
  );
  return c ? (
    <div
      style={{
        position: "absolute",
        left: 130,
        right: 130,
        bottom: 72,
        textAlign: "center",
        fontFamily: "Hanken,sans-serif",
        fontSize: 30,
        lineHeight: 1.3,
        color: "#fff9ee",
        background: "#301b19ed",
        padding: "13px 32px",
        borderRadius: 9,
        boxShadow: "0 3px 18px #0002",
      }}
    >
      {c.text}
    </div>
  ) : null;
};
export const ProductFilm: React.FC<{ film: FilmData }> = ({ film }) => (
  <AbsoluteFill>
    <style>{`@font-face{font-family:Fraunces;src:url('${staticFile("fonts/fraunces.woff2")}')}@font-face{font-family:Hanken;src:url('${staticFile("fonts/hanken.woff2")}')}`}</style>
    {film.scenes.map((scene, i) => (
      <Sequence
        key={i}
        from={Math.round(scene.start * 30)}
        durationInFrames={
          Math.round((scene.start + scene.duration) * 30) -
          Math.round(scene.start * 30)
        }
        name={scene.eyebrow + " • " + scene.title}
      >
        <ProductScene {...scene} />
      </Sequence>
    ))}
    <Captions film={film} />
    {film.audio && <Audio src={staticFile(film.audio)} />}
  </AbsoluteFill>
);
