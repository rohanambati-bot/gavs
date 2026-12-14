import React from "react";
import { Video } from "@remotion/media";
import {
  AbsoluteFill,
  Audio,
  Easing,
  Img,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
} from "remotion";
import timeline from "../pilot/timeline.json";

const { beats, approvalFrame, frames, fps } = timeline;
const cream = "#fff2dc";
const gold = "#edc27f";
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const palettes = [
  "radial-gradient(ellipse at 78% 46%, #4f3027 0%, #261914 48%, #130f0e 100%)",
  "radial-gradient(ellipse at 77% 43%, #562526 0%, #321b1b 43%, #1b1112 100%)",
  "radial-gradient(ellipse at 50% 36%, #652925 0%, #361719 50%, #1d1112 100%)",
  "radial-gradient(ellipse at 79% 42%, #2d4838 0%, #192c24 46%, #101814 100%)",
  "radial-gradient(ellipse at 50% 35%, #3b2a1d 0%, #1d1612 53%, #120e0d 100%)",
];

const Label: React.FC<{ children: React.ReactNode; color?: string }> = ({
  children,
  color = gold,
}) => (
  <div
    style={{
      color,
      fontSize: 26,
      fontWeight: 650,
      letterSpacing: 4.3,
      textTransform: "uppercase",
    }}
  >
    {children}
  </div>
);

export const Rise: React.FC<{ children: React.ReactNode; delay?: number }> = ({
  children,
  delay = 0,
}) => {
  const frame = useCurrentFrame();
  const reveal = interpolate(frame, [delay, delay + 15], [0, 1], {
    ...clamp,
    easing: Easing.out(Easing.cubic),
  });
  return (
    <div
      style={{
        opacity: reveal,
        transform: `translateY(${18 * (1 - reveal)}px)`,
      }}
    >
      {children}
    </div>
  );
};

type Region = readonly [
  left: number,
  top: number,
  width: number,
  height: number,
];

const Evidence: React.FC<{
  image: string;
  region: Region;
  width: number;
  angle?: number;
  clip?: { start: number; frames: number; rate?: number };
}> = ({ image, region, width, angle = 0, clip }) => {
  const frame = useCurrentFrame();
  const [left, top, sourceWidth, sourceHeight] = region;
  const scale = width / sourceWidth;
  const height = sourceHeight * scale;
  const zoom = interpolate(frame, [0, 118], [0.992, 1.016], clamp);
  const arrival = interpolate(frame, [0, 13], [16, 0], {
    ...clamp,
    easing: Easing.out(Easing.cubic),
  });
  const position = {
    position: "absolute" as const,
    left: -left * scale,
    top: -top * scale,
    width: 1600 * scale,
    height: 900 * scale,
  };
  return (
    <div
      style={{
        width,
        height,
        position: "relative",
        overflow: "hidden",
        background: "#eee4cf",
        outline: "1px solid #f8e4c67a",
        borderRadius: 18,
        boxShadow: "0 30px 88px #06030278, 0 2px 4px #07020275",
        transform: `translateY(${arrival}px) scale(${zoom}) rotate(${angle * (1 - frame / 300)}deg)`,
      }}
    >
      {clip && frame < clip.frames ? (
        <Video
          src={staticFile(`capture/clips/${image}.mp4`)}
          trimBefore={clip.start}
          playbackRate={clip.rate ?? 1}
          muted
          style={position}
        />
      ) : (
        <Img src={staticFile(`capture/${image}.png`)} style={position} />
      )}
    </div>
  );
};

const Serif: React.FC<{
  children: React.ReactNode;
  size: number;
  color?: string;
}> = ({ children, size, color = cream }) => (
  <div
    style={{
      color,
      fontFamily: "Pilot Fraunces, Georgia, serif",
      fontWeight: 560,
      fontSize: size,
      lineHeight: 0.98,
      letterSpacing: -(size * 0.043),
      wordSpacing: size * 0.035,
    }}
  >
    {children}
  </div>
);

const Split: React.FC<{
  caption: string;
  tone?: string;
  headline: React.ReactNode;
  evidence: React.ReactNode;
}> = ({ caption, headline, evidence, tone }) => (
  <AbsoluteFill style={{ justifyContent: "center", padding: "0 116px 96px" }}>
    <div style={{ display: "flex", alignItems: "center", gap: 72 }}>
      <div style={{ flex: 1 }}>
        <Rise>
          <Label color={tone}>{caption}</Label>
        </Rise>
        <div style={{ height: 28 }} />
        <Rise delay={3}>{headline}</Rise>
      </div>
      <div
        style={{ flex: "0 0 860px", display: "flex", justifyContent: "center" }}
      >
        {evidence}
      </div>
    </div>
  </AbsoluteFill>
);

const Lock: React.FC = () => {
  const frame = useCurrentFrame();
  const shackle = interpolate(frame, [0, 4, 8], [-13, 1, 0], clamp);
  return (
    <div
      style={{ width: 39, height: 44, position: "relative", marginRight: 18 }}
    >
      <div
        style={{
          position: "absolute",
          left: 8,
          top: 2 + shackle,
          width: 22,
          height: 23,
          border: "3px solid currentColor",
          borderBottom: 0,
          borderRadius: "11px 11px 0 0",
        }}
      />
      <div
        style={{
          position: "absolute",
          bottom: 1,
          width: 39,
          height: 25,
          border: "3px solid currentColor",
          borderRadius: 5,
          display: "grid",
          placeItems: "center",
        }}
      >
        <div
          style={{
            width: 4,
            height: 9,
            borderRadius: 2,
            background: "currentColor",
          }}
        />
      </div>
    </div>
  );
};

export const Blocked: React.FC = () => {
  const frame = useCurrentFrame();
  const impact = interpolate(
    frame,
    [0, 3, 7, 13],
    [0.966, 1.013, 0.996, 1],
    clamp,
  );
  return (
    <AbsoluteFill style={{ alignItems: "center", paddingTop: 220 }}>
      <div style={{ display: "flex", alignItems: "center", color: "#ffc09d" }}>
        <Lock />
        <Label color="inherit">Original payment terms remain</Label>
      </div>
      <div style={{ transform: `scale(${impact})`, margin: "17px 0 54px" }}>
        <Serif size={161}>Settlement blocked.</Serif>
      </div>
      <Rise delay={5}>
        <Evidence
          image="17-blocked"
          region={[449, 533, 940, 104]}
          width={1260}
        />
      </Rise>
    </AbsoluteFill>
  );
};

const Approval: React.FC = () => {
  const frame = useCurrentFrame();
  const approvedAt = approvalFrame - beats[3].start;
  if (frame < approvedAt) {
    return (
      <Split
        caption="Revised labour payment"
        tone="#addec4"
        headline={<Serif size={146}>₹25,000</Serif>}
        evidence={
          <Evidence
            image="18-revised"
            region={[462, 416, 677, 280]}
            width={790}
            clip={{ start: 34, frames: 14 }}
          />
        }
      />
    );
  }
  return (
    <Sequence from={approvedAt} name="Both sides approved in the app">
      <AbsoluteFill style={{ alignItems: "center", paddingTop: 230 }}>
        <Rise>
          <Label color="#addec4">Revised terms</Label>
        </Rise>
        <div style={{ margin: "17px 0 50px" }}>
          <Rise>
            <Serif size={146}>Both sides approve.</Serif>
          </Rise>
        </div>
        <Rise delay={4}>
          <Evidence
            image="19-both-approved"
            region={[448, 559, 938, 149]}
            width={1260}
          />
        </Rise>
      </AbsoluteFill>
    </Sequence>
  );
};

export const EndCard: React.FC = () => (
  <AbsoluteFill
    style={{
      alignItems: "center",
      justifyContent: "center",
      paddingBottom: 70,
    }}
  >
    <Rise>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: 20,
          marginBottom: 34,
        }}
      >
        <div
          style={{
            height: 1,
            width: 128,
            background: "linear-gradient(90deg, transparent, #cb9e60)",
          }}
        />
        <div
          style={{
            width: 11,
            height: 11,
            background: gold,
            transform: "rotate(45deg)",
          }}
        />
        <div
          style={{
            height: 1,
            width: 128,
            background: "linear-gradient(270deg, transparent, #cb9e60)",
          }}
        />
      </div>
    </Rise>
    <Rise delay={3}>
      <Serif size={144}>Har Gram Hisab</Serif>
    </Rise>
    <div style={{ height: 33 }} />
    <Rise delay={9}>
      <div style={{ fontSize: 36, letterSpacing: 0.8, color: gold }}>
        Digitizing gold. Preserving trust.
      </div>
    </Rise>
  </AbsoluteFill>
);

const Scenes = [
  <Split
    key="deduction"
    caption="Proposed labour deduction"
    headline={<Serif size={146}>₹19,947</Serif>}
    evidence={
      <Evidence
        image="15-proposal"
        region={[458, 167, 685, 540]}
        width={816}
        angle={0.65}
      />
    }
  />,
  <Split
    key="objection"
    caption="The karigar"
    tone="#ffc09d"
    headline={<Serif size={136}>Says no.</Serif>}
    evidence={
      <Evidence
        image="16-objection"
        region={[507, 219, 593, 425]}
        width={827}
        angle={-0.65}
        clip={{ start: 18, frames: 30 }}
      />
    }
  />,
  <Blocked key="blocked" />,
  <Approval key="approved" />,
  <EndCard key="brand" />,
];

export type PilotCaption = { start: number; end: number; text: string };
export const pilotDuration = { durationInFrames: frames, fps };

export const Pilot: React.FC<{
  captions?: PilotCaption[];
  withAudio?: boolean;
}> = ({ captions = [], withAudio = false }) => {
  const frame = useCurrentFrame();
  const at = frame / fps;
  const caption = captions.find((line) => line.start <= at && at < line.end);
  return (
    <AbsoluteFill
      style={{
        background: "#160e0d",
        color: cream,
        overflow: "hidden",
        fontFamily: "Pilot Hanken, Arial, sans-serif",
      }}
    >
      <style>{`
        @font-face { font-family: 'Pilot Fraunces'; font-weight: 100 900; src: url('${staticFile("fonts/fraunces.woff2")}'); }
        @font-face { font-family: 'Pilot Hanken'; font-weight: 100 900; src: url('${staticFile("fonts/hanken.woff2")}'); }
      `}</style>
      {beats.map((beat, index) => (
        <Sequence
          key={beat.start}
          from={beat.start}
          durationInFrames={(beats[index + 1]?.start ?? frames) - beat.start}
          name={beat.line}
        >
          <AbsoluteFill style={{ background: palettes[index] }}>
            <div
              style={{
                position: "absolute",
                inset: 49,
                border: "1px solid #f4d6ac29",
                pointerEvents: "none",
              }}
            />
            {index < 4 && (
              <div
                style={{
                  position: "absolute",
                  top: 79,
                  left: 116,
                  right: 116,
                  display: "flex",
                  justifyContent: "space-between",
                }}
              >
                <span style={{ fontSize: 25, color: "#e9cfaa" }}>
                  Har Gram Hisab
                </span>
                <span style={{ fontSize: 23, color: "#e9cfaa" }}>
                  Product demo
                </span>
              </div>
            )}
            {Scenes[index]}
          </AbsoluteFill>
        </Sequence>
      ))}
      {caption && (
        <div
          style={{
            position: "absolute",
            left: 116,
            right: 116,
            bottom: 81,
            textAlign: "center",
          }}
        >
          <div
            style={{
              display: "inline-flex",
              padding: "10px 26px 12px",
              border: "1px solid #fae4bf32",
              borderRadius: 7,
              background: "#160e0deb",
              color: "#fff7e8",
              fontSize: 35,
              lineHeight: 1.1,
              fontWeight: 520,
            }}
          >
            {caption.text}
          </div>
        </div>
      )}
      {withAudio && <Audio src={staticFile("audio/pilot/mix.wav")} />}
    </AbsoluteFill>
  );
};
