import React from "react";
import { Composition } from "remotion";
import { BLOCKY_FRAMES, BlockyTest } from "./blocky/BlockyTest";
import { SUB } from "./engine/core/frame";
import { H, Quick3D, W } from "./story/Quick3D";

// BlockyTest: the 10 s example Short at 30 fps (sharp, for stills and look-dev).
// BlockyTestSub: the same at SUB x fps for motion blur; render.sh averages every SUB sub-frames with ffmpeg tmix.
export const Root: React.FC = () => (
  <>
    <Composition id="BlockyTest" component={BlockyTest} durationInFrames={BLOCKY_FRAMES} fps={30} width={1080} height={1920} defaultProps={{ sub: false }} />
    <Composition id="BlockyTestSub" component={BlockyTest} durationInFrames={BLOCKY_FRAMES * SUB} fps={30 * SUB} width={1080} height={1920} defaultProps={{ sub: true }} />
    {(["A", "B", "C"] as const).map((id) => (
      <React.Fragment key={id}>
        <Composition id={`Look${id}`} component={Quick3D} durationInFrames={90} fps={30} width={W} height={H} defaultProps={{ shot: id, sub: false }} />
        <Composition id={`Look${id}Sub`} component={Quick3D} durationInFrames={90 * SUB} fps={30 * SUB} width={W} height={H} defaultProps={{ shot: id, sub: true }} />
      </React.Fragment>
    ))}
  </>
);
