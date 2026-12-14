import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  staticFile,
  useCurrentFrame,
} from "remotion";
import { Video } from "@remotion/media";
import { Blocked, EndCard, Rise } from "./Pilot";

export type Shot = {
  at: number;
  label: string;
  title: string;
  sub?: string;
  screen?: string;
  light?: boolean;
  play?: boolean;
};
type Props = { shots: Shot[]; frames: number; music: string };
const regions: Record<string, [string, number, number, number, number]> = {
  draft: ["draft", 1069, 15, 381, 584],
  book: ["book", 335, 12, 1173, 557],
  input: ["draft", 389, 6, 691, 700],
  chat: ["chat", 0, 0, 434, 546],
  menu: ["03-language-menu", 48, 0, 424, 940],
  telugu: ["04-telugu-pin", 48, 0, 424, 940],
  recall: ["05-return-telugu", 48, 0, 424, 940],
  pin: ["06-return-pin", 48, 0, 424, 940],
  change: ["07-switch-language", 48, 0, 424, 940],
  call: ["10-ai-call", 48, 0, 424, 940],
  ask: ["11-date-readback", 48, 0, 424, 940],
  prompt: ["05-return-telugu", 54, 102, 410, 302],
  words: ["11-date-readback", 57, 154, 406, 231],
  receipt: ["08-receipt", 460, 122, 680, 473],
  confirm: ["09-confirmed", 460, 115, 680, 589],
  pending: ["12-date-pending", 447, 642, 942, 221],
  date: ["13-date-approved", 448, 495, 931, 398],
  loss: ["14-loss", 448, 80, 940, 335],
  propose: ["15-proposal", 458, 167, 685, 540],
  object: ["16-objection", 507, 219, 593, 425],
  revised: ["18-revised", 462, 416, 677, 280],
  agreed: ["19-both-approved", 448, 559, 938, 149],
  verify: ["20-verified", 447, 693, 938, 195],
  check: ["21-receipt-check", 503, 80, 593, 259],
  history: ["23-history", 358, 120, 786, 704],
  owner: ["22-job-final", 358, 80, 1148, 718],
};
const gold = "#edc686",
  cream = "#fff6e6",
  ink = "#391c18";
const Picture: React.FC<{ id: string; play?: boolean; limit?: number }> = ({
  id,
  play,
  limit = 866,
}) => {
  const f = useCurrentFrame();
  const [name, x, y, w, h] = regions[id];
  const isPhone = h === 940;
  const scale = Math.min(limit / w, (isPhone ? 786 : 660) / h);
  const width =
    name === "chat" ? 434 : /^(0[3-7]|1[01])-/.test(name) ? 520 : 1600;
  const style: React.CSSProperties = {
    position: "absolute",
    left: -x * scale,
    top: -y * scale,
    width: width * scale,
    height: (width === 434 ? 546 : width === 520 ? 940 : 900) * scale,
  };
  const z = 1 - 0.027 * Math.pow(1 - Math.min(f / 24, 1), 3);
  return (
    <div
      style={{
        position: "relative",
        width: w * scale,
        height: h * scale,
        transform: `scale(${z})`,
        overflow: "hidden",
        borderRadius: isPhone ? 38 : 17,
        boxShadow: "0 18px 50px #15070433",
        outline: "2px solid #ab895979",
      }}
    >
      {play && f < 45 ? (
        <Video
          src={staticFile("capture/clips/" + name + ".mp4")}
          style={style}
          muted
        />
      ) : (
        <Img
          src={staticFile(
            name === "chat" ? "chat-safe.webp" : "capture/" + name + ".png",
          )}
          style={style}
        />
      )}
    </div>
  );
};
const Mark = ({ frame }: { frame: number }) => (
  <svg
    width="200"
    height="133"
    viewBox="0 0 200 133"
    fill="none"
    stroke={gold}
    strokeWidth="4"
    strokeLinecap="round"
  >
    <path d="M100 15V116M65 117H135" />
    <circle cx="100" cy="18" r="7" fill={gold} />
    <g
      transform={`rotate(${Math.sin(Math.min(frame, 40) * 0.177) * 10 * Math.max(0, 1 - frame / 40)} 100 24)`}
    >
      <path d="M33 25H167M8 85L33 25L58 85M142 85L167 25L192 85" />
      <path fill={gold} d="M8 85H58Q33 116 8 85M142 85H192Q167 116 142 85" />
    </g>
  </svg>
);
const Tables: React.FC<{ name: string; accent: string }> = ({
  name,
  accent,
}) => {
  const f = useCurrentFrame();
  const rows =
    name === "tests"
      ? [
          ["Backend", "628"],
          ["Frontend", "51"],
          ["Browser", "53"],
        ]
      : name === "weights"
        ? [
            ["Finished piece", "52.310 g"],
            ["Scrap", "2.940 g"],
            ["Dust", "0.538 g"],
            ["Returned", "55.788 g"],
          ]
        : [
            ["Issued", "62.400 g"],
            ["Returned", "−55.788 g"],
            ["Allowance", "−4.992 g"],
            ["To explain", "1.620 g"],
          ];
  return (
    <div style={{ width: 730 }}>
      {rows.map(([key, val], i) => (
        <Rise key={key} delay={i * 6}>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "baseline",
              padding: "24px 0",
              fontSize: 42,
              borderBottom: "1px solid #b9996980",
              color: i === rows.length - 1 ? accent : undefined,
            }}
          >
            {key}
            <b style={{ fontSize: 56, fontVariantNumeric: "tabular-nums" }}>
              {name === "tests"
                ? Math.round(
                    Number(val) * Math.min(1, Math.max(0, (f - 6 * i) / 18)),
                  )
                : val}
            </b>
          </div>
        </Rise>
      ))}
    </div>
  );
};
const Scene: React.FC<{ shot: Shot }> = ({ shot: s }) => {
  const f = useCurrentFrame();
  const { screen } = s;
  const accent = s.light ? "#922e24" : gold;
  const pair = screen === "pair" || screen === "compare";
  const center = !screen || screen === "scale";
  const fontSize = Math.min(
    center ? 135 : 121,
    (center ? 2640 : 1380) /
      Math.max(...s.title.split("|").map((x) => x.length)),
  );
  return (
    <AbsoluteFill
      style={{
        background: s.light
          ? "#f9f1df"
          : screen === "block"
            ? "#551d21"
            : ["agreed", "verify", "check", "revised"].includes(screen ?? "")
              ? "#122f29"
              : "#291b17",
        color: s.light ? ink : cream,
      }}
    >
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(ellipse at 65% 44%, #c4905320, transparent 70%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          top: 57,
          left: 108,
          right: 108,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          fontSize: 28,
          letterSpacing: 0.4,
        }}
      >
        <strong style={{ fontFamily: "Pilot Fraunces" }}>Har Gram Hisab</strong>
        <span>
          {["chat", "pair"].includes(screen ?? "")
            ? "WhatsApp · simulated   /   "
            : ""}
          {[
            "menu",
            "recall",
            "telugu",
            "pin",
            "change",
            "compare",
            "pair",
            "prompt",
            "words",
            "ask",
            "call",
          ].includes(screen ?? "")
            ? "Browser call · simulated   /   "
            : ""}
          Demo records
        </span>
      </div>
      {screen === "block" ? (
        <Blocked />
      ) : screen === "end" ? (
        <EndCard />
      ) : (
        <div
          style={{
            position: "absolute",
            left: 108,
            right: 108,
            top: 136,
            bottom: 138,
            display: "flex",
            alignItems: "center",
            justifyContent: center ? "center" : "space-between",
          }}
        >
          <div
            style={{
              width: center ? 1670 : 770,
              textAlign: center ? "center" : "left",
            }}
          >
            {screen === "scale" && <Mark frame={f} />}
            <Rise>
              <div
                style={{
                  fontSize: 29,
                  fontWeight: 700,
                  color: accent,
                  textTransform: "uppercase",
                  letterSpacing: 4,
                  marginBottom: 28,
                }}
              >
                {s.label}
              </div>
            </Rise>
            {s.title.split("|").map((line, i) => (
              <Rise key={i} delay={i * 5 + 2}>
                <div
                  style={{
                    fontFamily: "Pilot Fraunces",
                    fontSize,
                    fontWeight: 540,
                    letterSpacing: -fontSize * 0.046,
                    lineHeight: 1.06,
                    color: i ? accent : undefined,
                    whiteSpace: "nowrap",
                  }}
                >
                  {line}
                </div>
              </Rise>
            ))}
            {s.sub && (
              <Rise delay={10}>
                <div
                  style={{
                    fontSize: 37,
                    marginTop: 40,
                    lineHeight: 1.3,
                    maxWidth: center ? 1310 : 690,
                    marginInline: center ? "auto" : 0,
                  }}
                >
                  {s.sub}
                </div>
              </Rise>
            )}
          </div>
          {!center && screen && (
            <div
              style={{
                width: 895,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                gap: 36,
              }}
            >
              {pair ? (
                <>
                  <Picture
                    id={screen === "pair" ? "chat" : "menu"}
                    limit={405}
                  />
                  <Picture
                    id={screen === "pair" ? "menu" : "recall"}
                    limit={405}
                  />
                </>
              ) : ["weights", "gap", "tests"].includes(screen) ? (
                <Tables name={screen} accent={accent} />
              ) : (
                <Picture id={screen} play={s.play} />
              )}
            </div>
          )}
        </div>
      )}
    </AbsoluteFill>
  );
};
export const Documentary: React.FC<Props> = ({ shots, frames, music }) => {
  const edit = (
    <AbsoluteFill style={{ fontFamily: "Pilot Hanken", background: ink }}>
      <style>{`@font-face{font-family:'Pilot Fraunces';font-weight:100 900;src:url('${staticFile("fonts/fraunces.woff2")}')}@font-face{font-family:'Pilot Hanken';font-weight:100 900;src:url('${staticFile("fonts/hanken.woff2")}')}`}</style>
      {shots.map((s, i) => (
        <Sequence
          key={s.at}
          name={s.title}
          from={s.at}
          durationInFrames={(shots[i + 1]?.at ?? frames) - s.at}
          premountFor={0}
        >
          <Scene shot={s} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
  return (
    <>
      {edit}
      {music && <Audio src={staticFile(music)} />}
    </>
  );
};
