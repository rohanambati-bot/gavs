// The Quick intro in 3D (square 1080x1080). Original cast: a jeweller (maroon cap, round glasses) and a karigar (white cap,
// apron). No words inside the scene: the words are the subtitles. Sets are plain plastic boxes in the blocky family.
import React from "react";
import * as THREE from "three";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { subFrame } from "../engine/core/frame";
import { aim } from "../engine/core/rig";
import type { Cam } from "../engine/core/View";
import { View } from "../engine/core/View";
import { Blocky } from "../blocky/Blocky";
import type { Look } from "../blocky/Blocky";
import { geoOf, plastic, rbox } from "../blocky/mat";
import { blockyDay } from "../blocky/mood";
import type { MoodPreset } from "../engine/core/moods";
import type { V3 } from "../blocky/motion";
import { alive, base } from "../library/characters";
import type { Pose } from "../blocky/motion";

export const W = 1080;
export const H = 1080;
const box = (w: number, h: number, d: number) => geoOf(`q${w}|${h}|${d}`, () => new THREE.BoxGeometry(w, h, d));
const GOLD = "#e3b23c";
const TOP = 0.62; // bench top height (the cast is ~1.45 m tall)

/** premium indoor light: warm key from the lens's left, cool soft fill, a strong warm RIM from behind, bloom on gold and screens */
const warm: MoodPreset = (() => {
  const m: MoodPreset = { ...blockyDay, lights: { ...blockyDay.lights } };
  m.lights.hemi = { ...m.lights.hemi, intensity: 0.5 };
  m.lights.key = { ...m.lights.key, color: "#ffd9a8", intensity: 2.5, dir: [-0.55, 0.6, 0.6] };
  m.lights.fill = { ...m.lights.fill, color: "#9fb4ff", intensity: 0.5 };
  m.lights.rim = { ...m.lights.rim, color: "#ffe2b4", intensity: 2.6, dir: [0.55, 0.45, -1] };
  m.post = { ...m.post, bloom: { ...m.post.bloom, threshold: 0.78, strength: 0.32, radiusPx: 30 } };
  return m;
})();

export const JEWELLER: Look = { skin: "#c98a5a", shirt: "#efe3c6", pants: "#efe3c6", shoes: "#3a2a1e", sole: GOLD, hair: "#3b3b3f", hairStyle: "shaggy", accent: "#8e1c17", print: "none", cheeks: "none",
  cuffs: "#e9c46a", acc: { vest: ["#7a1f2b", GOLD], glasses: GOLD } };
export const KARIGAR: Look = { skin: "#a7663c", shirt: "#4f7aa0", pants: "#5a4634", shoes: "#2a211c", sole: GOLD, hair: "#1d130e", hairStyle: "shaggy", accent: GOLD, print: "none", cheeks: "freckles",
  belt: "#8a6218", cuffs: "#cdb98f", acc: { apron: "#8a6218" } };

const Box: React.FC<{ s: V3; p: V3; c: string; rough?: number; round?: number; r?: V3; emissive?: string; ei?: number; glass?: boolean; cast?: boolean }> = ({ s, p, c, rough = 0.55, round, r, emissive, ei, glass, cast = true }) => (
  <mesh geometry={round ? rbox(s[0], s[1], s[2], round) : box(s[0], s[1], s[2])} material={plastic(c, { rough, emissive, ei, transparent: glass, opacity: glass ? 0.16 : 1 })} position={p} rotation={r} castShadow={cast && !glass} receiveShadow={!glass} />
);
const Ball: React.FC<{ p: V3; r: number; c: string; emissive?: string; ei?: number }> = ({ p, r, c, emissive, ei }) => (
  <mesh geometry={geoOf(`ball${r}`, () => new THREE.SphereGeometry(r, 20, 16))} material={plastic(c, { rough: 0.2, emissive, ei })} position={p} castShadow />
);
const Ring: React.FC<{ p: V3; r: number; t: number; c: string; rot?: V3; emissive?: string; ei?: number; arc?: number }> = ({ p, r, t, c, rot, emissive, ei, arc = Math.PI * 2 }) => (
  <mesh geometry={geoOf(`ring${r}|${t}|${arc}`, () => new THREE.TorusGeometry(r, t, 10, 40, arc))} material={plastic(c, { rough: 0.25, emissive, ei })} position={p} rotation={rot} />
);

/** wall + floor: a deep warm wall (so rim-lit characters separate from it) and a darker wooden floor */
const Room: React.FC = () => (
  <group>
    <Box s={[26, 0.1, 12]} p={[0, -0.05, -1]} c="#9a7448" rough={0.7} cast={false} />
    <Box s={[26, 9, 0.2]} p={[0, 4.4, -2.2]} c="#c79a66" rough={0.9} cast={false} />
    <Box s={[26, 0.2, 0.12]} p={[0, 0.1, -2.08]} c="#6e1d17" rough={0.6} cast={false} />
  </group>
);

/** a call handset icon (a bent bar with two ear/mouth pieces) */
const Handset: React.FC<{ p: V3; s?: number; c?: string }> = ({ p, s = 1, c = "#ffffff" }) => (
  <group position={p} scale={s} rotation={[0, 0, 0.75]}>
    <Box s={[0.22, 0.06, 0.03]} p={[0, 0, 0]} c={c} round={0.015} emissive={c} ei={0.4} cast={false} />
    <Box s={[0.06, 0.1, 0.03]} p={[-0.1, -0.05, 0]} c={c} round={0.015} emissive={c} ei={0.4} cast={false} />
    <Box s={[0.06, 0.1, 0.03]} p={[0.1, -0.05, 0]} c={c} round={0.015} emissive={c} ei={0.4} cast={false} />
  </group>
);

/** the karigar's bench: thick top at TOP, legs, a vice, hammer, small anvil, gold bars and a necklace */
export const Bench: React.FC<{ p: V3; t: number }> = ({ p, t }) => (
  <group position={p}>
    <Box s={[2.3, 0.1, 0.9]} p={[0, TOP - 0.05, 0]} c="#c9a56a" rough={0.6} round={0.03} />
    {[-1.02, 1.02].flatMap((x) => [-0.36, 0.36].map((z) => <Box key={`${x}${z}`} s={[0.12, TOP - 0.1, 0.12]} p={[x, (TOP - 0.1) / 2, z]} c="#7d5c32" />))}
    <Box s={[2.1, 0.07, 0.7]} p={[0, 0.2, 0]} c="#a98a55" />
    <Box s={[0.36, 0.14, 0.26]} p={[-0.8, TOP + 0.07, 0.05]} c="#7d8791" rough={0.35} round={0.02} />
    <Box s={[0.1, 0.2, 0.1]} p={[-0.8, TOP + 0.24, 0.05]} c="#4d555e" rough={0.35} />
    <Box s={[0.34, 0.07, 0.15]} p={[0.0, TOP + 0.035, 0.18]} c={GOLD} rough={0.25} emissive="#e3a52c" ei={0.3} round={0.02} />
    <Box s={[0.34, 0.07, 0.15]} p={[0.2, TOP + 0.105, 0.16]} c={GOLD} rough={0.25} emissive="#e3a52c" ei={0.3} round={0.02} />
    <Box s={[0.34, 0.07, 0.15]} p={[0.62, TOP + 0.035, 0.2]} c={GOLD} rough={0.25} emissive="#e3a52c" ei={0.3} round={0.02} />
    {/* the hammer: handle + head, tapping */}
    <group position={[-0.34, TOP + 0.06, 0.28]} rotation={[0, 0.2, 0.12 * Math.sin(t * 6)]}>
      <Box s={[0.4, 0.04, 0.04]} p={[0, 0, 0]} c="#8a5a2e" />
      <Box s={[0.1, 0.1, 0.08]} p={[0.2, 0.02, 0]} c="#7d8791" rough={0.35} />
    </group>
  </group>
);
/** a gold bead necklace with a red stone */
export const Necklace: React.FC<{ p: V3; s?: number }> = ({ p, s = 1 }) => (
  <group position={p} scale={s}>
    {Array.from({ length: 18 }, (_, i) => {
      const a = (i / 18) * Math.PI * 2;
      return <Ball key={i} p={[Math.cos(a) * 0.17, 0, Math.sin(a) * 0.12]} r={0.028} c={GOLD} emissive="#e3a52c" ei={0.3} />;
    })}
    <Ball p={[0, 0, 0.16]} r={0.05} c="#b3201c" emissive="#b3201c" ei={0.3} />
  </group>
);
/** a warm work lamp over the bench: stand, arm, shade, glowing bulb and a real warm light */
const Lamp: React.FC<{ p: V3 }> = ({ p }) => (
  <group position={p}>
    <Box s={[0.3, 0.05, 0.3]} p={[0, 0.025, 0]} c="#3a2f28" round={0.02} />
    <Box s={[0.05, 1.25, 0.05]} p={[0, 0.65, 0]} c="#3a2f28" />
    <Box s={[0.65, 0.05, 0.05]} p={[-0.3, 1.27, 0]} c="#3a2f28" />
    <mesh geometry={geoOf("shade", () => new THREE.ConeGeometry(0.2, 0.22, 20, 1, true))} material={plastic("#c24a2a", { rough: 0.4, side: THREE.DoubleSide })} position={[-0.62, 1.2, 0]} castShadow />
    <Ball p={[-0.62, 1.12, 0]} r={0.07} c="#fff3c8" emissive="#ffd890" ei={2.2} />
    <pointLight position={[-0.62, 1.0, 0.1]} color="#ffcf8a" intensity={6} distance={4} decay={2} />
  </group>
);
/** a simple tool rack on the wall: a board with hammers and pliers */
const ToolRack: React.FC<{ p: V3 }> = ({ p }) => (
  <group position={p}>
    <Box s={[1.5, 0.5, 0.05]} p={[0, 0, 0]} c="#8a6a3a" round={0.02} />
    {[-0.5, -0.15, 0.2, 0.55].map((x, i) => (
      <group key={x} position={[x, 0, 0.05]}>
        <Box s={[0.05, 0.36, 0.04]} p={[0, 0, 0]} c="#8a5a2e" />
        <Box s={[0.16, 0.08 + (i % 2) * 0.04, 0.05]} p={[0, 0.17, 0]} c="#7d8791" rough={0.35} />
      </group>
    ))}
  </group>
);

/** a keypad (feature) phone, whole: dark body, green screen with sound-wave bars and a handset, a 3 x 4 key grid */
export const KeypadPhone: React.FC<{ p: V3; s?: number; pressed?: number; t: number }> = ({ p, s = 1, pressed = -1, t }) => (
  <group position={p} scale={s}>
    <Box s={[0.5, 0.9, 0.12]} p={[0, 0, 0]} c="#352e2a" rough={0.4} round={0.05} />
    <Box s={[0.4, 0.26, 0.02]} p={[0, 0.27, 0.07]} c="#2d8a52" emissive="#37a05a" ei={0.8} cast={false} />
    <Handset p={[-0.1, 0.27, 0.09]} s={0.9} />
    {[0.06, 0.1, 0.14].map((x, i) => {
      const h = 0.06 + 0.07 * (0.5 + 0.5 * Math.sin(t * 8 + i * 1.7));
      return <Box key={x} s={[0.025, h, 0.02]} p={[x + 0.03, 0.27, 0.09]} c="#ffffff" emissive="#ffffff" ei={0.5} cast={false} />;
    })}
    {Array.from({ length: 12 }, (_, i) => (
      <mesh key={i} geometry={geoOf("key", () => new THREE.CylinderGeometry(0.05, 0.05, 0.03, 16))} material={plastic(i === pressed ? "#f6d98a" : "#8e98a3", { rough: 0.35, emissive: i === pressed ? "#f6d98a" : "#000000", ei: i === pressed ? 0.6 : 0 })}
        position={[-0.13 + (i % 3) * 0.13, 0.05 - Math.floor(i / 3) * 0.12, i === pressed ? 0.066 : 0.08]} rotation={[Math.PI / 2, 0, 0]} />
    ))}
  </group>
);

/** an icon tile (App or www) with a red cross over it */
const Crossed: React.FC<{ p: V3; kind: "app" | "www" }> = ({ p, kind }) => (
  <group position={p}>
    <Box s={[0.4, 0.4, 0.05]} p={[0, 0, 0]} c="#f6efe0" round={0.06} emissive="#f6efe0" ei={0.25} />
    {kind === "app"
      ? [[-0.08, 0.08, "#2d8a52"], [0.08, 0.08, "#c24a2a"], [-0.08, -0.08, "#3a6fb0"], [0.08, -0.08, GOLD]].map(([x, y, c]) => <Box key={`${x}${y}`} s={[0.1, 0.1, 0.03]} p={[x as number, y as number, 0.04]} c={c as string} round={0.02} />)
      : (<>
          <Ball p={[0, 0, 0.07]} r={0.12} c="#3a6fb0" />
          <Ring p={[0, 0, 0.07]} r={0.125} t={0.012} c="#ffffff" rot={[Math.PI / 2, 0, 0]} />
          <Ring p={[0, 0, 0.07]} r={0.125} t={0.012} c="#ffffff" rot={[0, Math.PI / 2, 0]} />
        </>)}
    {[0.8, -0.8].map((a) => <Box key={a} s={[0.56, 0.06, 0.03]} p={[0, 0, 0.13]} c="#d4281c" emissive="#d4281c" ei={0.5} r={[0, 0, a]} cast={false} />)}
  </group>
);

/** the AI helper: a clear glowing red-gold orb in open space with a ring and sound arcs */
export const AiOrb: React.FC<{ p: V3; t: number }> = ({ p, t }) => (
  <group position={[p[0], p[1] + 0.04 * Math.sin(t * 2.2), p[2]]}>
    <Ball p={[0, 0, 0]} r={0.24} c="#e0462c" emissive="#ff6a3c" ei={0.9} />
    <mesh geometry={geoOf("halo", () => new THREE.SphereGeometry(0.36, 20, 16))} material={plastic("#ffb070", { transparent: true, opacity: 0.22, emissive: "#ff9a50", ei: 0.8 })} />
    {[0.46, 0.6].map((r, i) => <Ring key={r} p={[0.05, 0, 0]} r={r} t={0.014} c={GOLD} arc={1.3} rot={[0, 0, -0.65]} emissive="#ffd890" ei={0.5 + 0.4 * Math.sin(t * 5 - i)} />)}
  </group>
);

/** the owner's laptop: 3 big rows, each with a gold icon; row 2 is lit "just updated" with a call indicator */
export const Laptop: React.FC<{ p: V3; yaw?: number; t: number; s?: number }> = ({ p, yaw = 0, t, s = 1 }) => {
  const pulse = 0.55 + 0.45 * Math.sin(t * 6);
  return (
    <group position={p} rotation={[0, yaw, 0]} scale={s}>
      <Box s={[1.1, 0.05, 0.75]} p={[0, 0.025, 0]} c="#9aa3ad" rough={0.35} round={0.02} />
      <group position={[0, 0.03, -0.36]} rotation={[-0.2, 0, 0]}>
        <Box s={[1.1, 0.74, 0.05]} p={[0, 0.37, 0]} c="#352e2a" rough={0.4} round={0.03} />
        <Box s={[1.0, 0.64, 0.01]} p={[0, 0.37, 0.03]} c="#fff6e0" emissive="#fff3d0" ei={0.35} cast={false} />
        {[0.55, 0.37, 0.19].map((y, i) => {
          const lit = i === 1;
          return (
            <group key={y} position={[0, y, 0.04]}>
              <Box s={[0.92, 0.15, 0.01]} p={[0, 0, 0]} c={lit ? "#ffe9a0" : "#f1e6cc"} emissive={lit ? "#ffd86a" : "#000000"} ei={lit ? 0.7 : 0} cast={false} />
              <mesh geometry={geoOf("gi", () => new THREE.CylinderGeometry(0.055, 0.055, 0.02, 20))} material={plastic(GOLD, { rough: 0.2, emissive: "#e3a52c", ei: 0.5 })} position={[-0.38, 0, 0.012]} rotation={[Math.PI / 2, 0, 0]} />
              <Box s={[0.46 - i * 0.06, 0.07, 0.012]} p={[-0.02, 0, 0.01]} c={lit ? "#2d8a52" : "#8aa890"} emissive={lit ? "#37a05a" : "#000000"} ei={lit ? 0.6 : 0} cast={false} />
              {lit ? (
                <group position={[0.36, 0, 0.012]}>
                  <mesh geometry={geoOf("cg", () => new THREE.CylinderGeometry(0.065, 0.065, 0.02, 20))} material={plastic("#2d8a52", { emissive: "#37a05a", ei: 0.4 + 0.5 * pulse })} rotation={[Math.PI / 2, 0, 0]} />
                  <Handset p={[0, 0, 0.015]} s={0.38} />
                </group>
              ) : null}
            </group>
          );
        })}
      </group>
    </group>
  );
};

/** the counter: a glass display case on a dark plinth, with gold jewellery that glows inside */
const Case: React.FC<{ p: V3 }> = ({ p }) => (
  <group position={p}>
    <Box s={[1.9, 0.26, 0.8]} p={[0, 0.13, 0]} c="#5a1a16" round={0.03} />
    <Box s={[1.9, 0.05, 0.8]} p={[0, 0.285, 0]} c="#e9c46a" emissive="#e9c46a" ei={0.2} />
    <Box s={[1.84, 0.5, 0.74]} p={[0, 0.56, 0]} c="#bfe3ff" glass rough={0.05} />
    <Box s={[1.9, 0.05, 0.8]} p={[0, 0.83, 0]} c="#f4efe6" round={0.015} />
    {[-0.9, 0.9].map((x) => <Box key={x} s={[0.05, 0.55, 0.05]} p={[x, 0.56, 0.37]} c="#e9c46a" />)}
    <Necklace p={[-0.5, 0.33, 0.1]} s={1.2} />
    {[0.05, 0.28].map((x, i) => <Ring key={x} p={[x, 0.36 + i * 0.01, 0.1]} r={0.1} t={0.025} c={GOLD} rot={[Math.PI / 2.2, 0, 0]} emissive="#e3a52c" ei={0.45} />)}
    <Box s={[0.3, 0.07, 0.13]} p={[0.62, 0.34, 0.1]} c={GOLD} rough={0.25} emissive="#e3a52c" ei={0.4} round={0.02} />
    <Box s={[0.3, 0.07, 0.13]} p={[0.7, 0.41, 0.08]} c={GOLD} rough={0.25} emissive="#e3a52c" ei={0.4} round={0.02} />
    <pointLight position={[0, 0.7, 0.2]} color="#ffd890" intensity={2.2} distance={2.2} decay={2} />
  </group>
);

export type ShotId = "A" | "B" | "C";
/** a pose with the idle layer on top (breathing, sway), so nobody ever stands frozen */
const live = (pose: Pose, t: number, seed: number): Pose => alive({ key: `a${seed}`, look: KARIGAR, pose, emotion: "happy", s: 1, blinkSeed: seed }, t).pose;

const SHOT: Record<ShotId, { subj: V3; pos: V3; fov: number; face: number }> = {
  A: { subj: [0.1, 0.98, -0.05], pos: [0.7, 1.15, 3.0], fov: 36, face: 0.5 },
  B: { subj: [0.0, 1.3, 0.1], pos: [0.0, 1.4, 3.5], fov: 40, face: 0.5 },
  C: { subj: [0.2, 1.0, 0.1], pos: [0.0, 1.15, 3.9], fov: 38, face: 0.5 },
};
const camFor = (id: ShotId, tau: number): Cam => {
  const s = SHOT[id];
  const k = 1 - 0.05 * tau; // slow push-in
  const pos: V3 = [s.subj[0] + (s.pos[0] - s.subj[0]) * k, s.subj[1] + (s.pos[1] - s.subj[1]) * k, s.subj[2] + (s.pos[2] - s.subj[2]) * k];
  return { ...aim(pos, s.subj, s.fov, s.face), roll: 0.5 * tau };
};

const Scene: React.FC<{ id: ShotId; t: number }> = ({ id, t }) => {
  const people = {
    A: (
      <>
        <ToolRack p={[-0.6, 1.25, -2.0]} />
        <Lamp p={[0.85, TOP, -0.3]} />
        <Bench p={[0, 0, 0]} t={t} />
        <Necklace p={[-0.35, TOP + 0.03, 0.2]} s={1.1} />
        <Blocky pose={live(base(0.1, -0.5, 0, 1, { armL: 1.2, armR: 1.1 + 0.12 * Math.sin(t * 6), outL: 0.08, outR: 0.06, headPitch: 0.3, pitch: 0.14, headYaw: -0.15 }), t, 1)} look={KARIGAR} emotion="happy" />
      </>
    ),
    B: (
      <>
        <Box s={[3.0, 0.1, 1.0]} p={[-0.1, TOP - 0.05, 0.1]} c="#c9a56a" round={0.03} />
        <Box s={[2.8, TOP - 0.1, 0.9]} p={[-0.1, (TOP - 0.1) / 2, 0.1]} c="#7d5c32" />
        <Box s={[0.34, 0.1, 0.25]} p={[-0.05, TOP + 0.05, 0.2]} c="#3a2f28" round={0.02} />
        <KeypadPhone p={[-0.05, TOP + 0.1 + 0.45, 0.2]} pressed={Math.floor(t * 3) % 12} t={t} />
        <Crossed p={[-0.3, 1.9, -0.9]} kind="app" />
        <Crossed p={[0.25, 1.9, -0.9]} kind="www" />
        <AiOrb p={[-0.95, 1.35, -0.1]} t={t} />
        <Blocky pose={live(base(0.8, -0.2, -0.25, 1, { armL: 0.95, outL: 0.2, headYaw: 0.25 }), t, 3)} look={KARIGAR} emotion="happy" />
      </>
    ),
    C: (
      <>
        <Case p={[0.65, 0, 0]} />
        <Laptop p={[0.65, 0.86, 0.0]} yaw={-0.2} t={t} s={1.35} />
        <Blocky pose={live(base(-0.5, 0.1, 0.55, 1, { armR: 0.95, outR: 0.25, headYaw: -0.55 }), t, 4)} look={JEWELLER} emotion="joy" />
      </>
    ),
  } as const;
  return (
    <group>
      <Room />
      {people[id]}
    </group>
  );
};

export const Quick3D: React.FC<{ shot?: ShotId; sub?: boolean; at?: number }> = ({ shot = "A", sub = false, at }) => {
  const g = useCurrentFrame();
  const f = at !== undefined ? at : g;
  const { fp } = sub ? subFrame(f, 4, 0.35) : { fp: f };
  const t = fp / 30;
  const cam = camFor(shot, t);
  return (
    <AbsoluteFill style={{ background: "#c79a66" }}>
      <View mood={warm} cam={cam} t={t} blur={0} sky={false} width={W} height={H}>
        <Scene id={shot} t={t} />
      </View>
    </AbsoluteFill>
  );
};
