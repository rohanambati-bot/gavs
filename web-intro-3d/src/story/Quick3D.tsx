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
import type { V3 } from "../blocky/motion";
import { alive, base } from "../library/characters";
import type { Pose } from "../blocky/motion";

export const W = 1080;
export const H = 1080;
const box = (w: number, h: number, d: number) => geoOf(`q${w}|${h}|${d}`, () => new THREE.BoxGeometry(w, h, d));

export const JEWELLER: Look = { skin: "#c98a5a", shirt: "#f3e6c9", pants: "#3b2f2a", shoes: "#2a211c", sole: "#d4a437", hair: "#2b1912", hairStyle: "shaggy", accent: "#8e1c17", print: "ring", cheeks: "blush",
  belt: "#8e1c17", cuffs: "#ffffff", acc: { hat: ["#8e1c17", "#e9c46a"], glasses: "#e9c46a" } };
export const KARIGAR: Look = { skin: "#a7663c", shirt: "#456f94", pants: "#4a3b2e", shoes: "#2a211c", sole: "#d4a437", hair: "#1d130e", hairStyle: "puffs", accent: "#d4a437", print: "bolt", cheeks: "freckles",
  belt: "#8a6218", cuffs: "#cdb98f", acc: { hat: ["#f4efe6", "#d4a437"], apron: "#8a6218" } };

const Box: React.FC<{ s: V3; p: V3; c: string; rough?: number; round?: number; r?: V3; emissive?: string; ei?: number }> = ({ s, p, c, rough = 0.55, round, r, emissive, ei }) => (
  <mesh geometry={round ? rbox(s[0], s[1], s[2], round) : box(s[0], s[1], s[2])} material={plastic(c, { rough, emissive, ei })} position={p} rotation={r} castShadow receiveShadow />
);

/** the room: wooden floor, a warm back wall with a skirting board and a window block of light */
const Room: React.FC = () => (
  <group>
    <Box s={[14, 0.1, 10]} p={[0, -0.05, -1]} c="#d9bd8a" rough={0.7} />
    <Box s={[24, 9, 0.2]} p={[0, 4.4, -3.2]} c="#f1e3c4" rough={0.9} />
    <Box s={[14, 0.22, 0.12]} p={[0, 0.11, -3.08]} c="#8e1c17" rough={0.6} />
    <Box s={[1.5, 1.3, 0.06]} p={[-2.6, 2.1, -3.08]} c="#fff0c8" emissive="#ffe8b0" ei={0.12} />
    <Box s={[1.62, 1.42, 0.05]} p={[-2.6, 2.1, -3.12]} c="#8a6218" />
  </group>
);

/** a karigar's workbench: thick top, legs, a vice, a hammer, a small anvil block, two gold bars */
export const Bench: React.FC<{ p: V3; yaw?: number }> = ({ p, yaw = 0 }) => (
  <group position={p} rotation={[0, yaw, 0]}>
    <Box s={[2.2, 0.12, 0.9]} p={[0, 0.92, 0]} c="#c9a56a" rough={0.6} round={0.03} />
    {[-0.98, 0.98].flatMap((x) => [-0.36, 0.36].map((z) => <Box key={`${x}${z}`} s={[0.12, 0.86, 0.12]} p={[x, 0.43, z]} c="#8a6a3a" />))}
    <Box s={[2.0, 0.08, 0.7]} p={[0, 0.3, 0]} c="#a98a55" />
    <Box s={[0.34, 0.2, 0.26]} p={[-0.7, 1.08, 0]} c="#7d8791" rough={0.35} round={0.02} />
    <Box s={[0.1, 0.26, 0.1]} p={[-0.7, 1.28, 0.1]} c="#4d555e" rough={0.35} />
    <Box s={[0.5, 0.05, 0.05]} p={[0.7, 1.0, 0.15]} c="#8a5a2e" r={[0, 0.5, 0]} />
    <Box s={[0.16, 0.12, 0.1]} p={[0.9, 1.04, 0.0]} c="#7d8791" rough={0.35} />
    <Gold p={[0.1, 1.0, 0.1]} yaw={0.3} />
    <Gold p={[0.28, 1.0, -0.06]} yaw={-0.2} />
  </group>
);
const Gold: React.FC<{ p: V3; yaw?: number }> = ({ p, yaw = 0 }) => (
  <mesh geometry={rbox(0.26, 0.07, 0.12, 0.02)} material={plastic("#e3b23c", { rough: 0.25 })} position={p} rotation={[0, yaw, 0]} castShadow />
);

/** a gold necklace laid on the bench: small bead ring with a red stone */
export const Necklace: React.FC<{ p: V3; s?: number }> = ({ p, s = 1 }) => (
  <group position={p} scale={s}>
    {Array.from({ length: 16 }, (_, i) => {
      const a = (i / 16) * Math.PI * 2;
      return <mesh key={i} geometry={geoOf("bead", () => new THREE.SphereGeometry(0.028, 12, 10))} material={plastic("#e3b23c", { rough: 0.25 })} position={[Math.cos(a) * 0.17, 0, Math.sin(a) * 0.12]} castShadow />;
    })}
    <mesh geometry={geoOf("stone", () => new THREE.SphereGeometry(0.05, 14, 12))} material={plastic("#b3201c", { rough: 0.15 })} position={[0, 0, 0.16]} castShadow />
  </group>
);

/** a keypad (feature) phone: dark body, green screen, a 3 x 4 grid of keys. s scales it. */
export const KeypadPhone: React.FC<{ p: V3; s?: number; yaw?: number; pressed?: number; glow?: number }> = ({ p, s = 1, yaw = 0, pressed = -1, glow = 0.6 }) => (
  <group position={p} rotation={[0, yaw, 0]} scale={s}>
    <Box s={[0.5, 0.9, 0.12]} p={[0, 0, 0]} c="#352e2a" rough={0.4} round={0.05} />
    <Box s={[0.4, 0.22, 0.02]} p={[0, 0.28, 0.07]} c="#37a05a" emissive="#37a05a" ei={glow} />
    {Array.from({ length: 12 }, (_, i) => (
      <mesh key={i} geometry={geoOf("key", () => new THREE.CylinderGeometry(0.052, 0.052, 0.03, 16))} material={plastic(i === pressed ? "#f6d98a" : "#8e98a3", { rough: 0.35 })}
        position={[-0.13 + (i % 3) * 0.13, 0.04 - Math.floor(i / 3) * 0.13, i === pressed ? 0.066 : 0.08]} rotation={[Math.PI / 2, 0, 0]} />
    ))}
  </group>
);

/** the owner's laptop: grey base, dark bezel, a cream screen with green rows and a date card that is live */
export const Laptop: React.FC<{ p: V3; yaw?: number; live?: number }> = ({ p, yaw = 0, live = 1 }) => (
  <group position={p} rotation={[0, yaw, 0]}>
    <Box s={[1.1, 0.05, 0.75]} p={[0, 0.025, 0]} c="#9aa3ad" rough={0.35} round={0.02} />
    <group position={[0, 0.03, -0.36]} rotation={[-0.22, 0, 0]}>
      <Box s={[1.1, 0.72, 0.05]} p={[0, 0.36, 0]} c="#352e2a" rough={0.4} round={0.03} />
      <Box s={[0.98, 0.6, 0.01]} p={[0, 0.36, 0.03]} c="#fff6e0" emissive="#fff3d0" ei={0.55} />
      {[0, 1, 2].map((i) => <Box key={i} s={[0.5 - i * 0.08, 0.05, 0.012]} p={[-0.2, 0.55 - i * 0.12, 0.04]} c="#37a05a" emissive="#37a05a" ei={0.35} />)}
      <Box s={[0.34, 0.2, 0.012]} p={[0.27, 0.24, 0.045]} c="#f3e6c9" />
      <Box s={[0.16, 0.05, 0.012]} p={[0.2, 0.3, 0.052]} c="#8e1c17" />
      <mesh geometry={geoOf("dot", () => new THREE.SphereGeometry(0.045, 14, 12))} material={plastic("#37a05a", { emissive: "#37a05a", ei: 0.9 * live })} position={[0.38, 0.2, 0.06]} />
    </group>
  </group>
);

/** the AI helper: a red orb with a gold ring and two sound arcs */
export const AiOrb: React.FC<{ p: V3; t: number }> = ({ p, t }) => (
  <group position={[p[0], p[1] + 0.03 * Math.sin(t * 2.2), p[2]]}>
    <mesh geometry={geoOf("orb", () => new THREE.SphereGeometry(0.22, 24, 20))} material={plastic("#b3201c", { rough: 0.2 })} castShadow />
    <mesh geometry={geoOf("orbring", () => new THREE.TorusGeometry(0.3, 0.025, 12, 40))} material={plastic("#e3b23c", { rough: 0.25 })} rotation={[Math.PI / 2.4, 0, t * 0.8]} />
    {[0.42, 0.55].map((r, i) => (
      <mesh key={r} geometry={geoOf(`arc${r}`, () => new THREE.TorusGeometry(r, 0.012, 8, 32, 1.2))} material={plastic("#e3b23c", { emissive: "#e3b23c", ei: 0.4 + 0.3 * Math.sin(t * 5 - i) })} rotation={[0, 0, -0.6]} position={[0.1, 0, 0]} />
    ))}
  </group>
);

/** a pose with the idle layer on top (breathing, sway), so nobody ever stands frozen */
const live = (pose: Pose, t: number, seed: number): Pose => alive({ key: `a${seed}`, look: KARIGAR, pose, emotion: "happy", s: 1, blinkSeed: seed }, t).pose;

export type ShotId = "A" | "B" | "C";
/** three look-dev shots: A the karigar at his bench, B the keypad phone beat, C the jeweller's live screen */
const SHOT: Record<ShotId, { subj: V3; pos: V3; fov: number; face: number }> = {
  A: { subj: [0.0, 1.3, -0.4], pos: [1.1, 1.7, 3.0], fov: 46, face: 0.5 },
  B: { subj: [-0.2, 1.3, 0.4], pos: [0.2, 1.5, 4.6], fov: 46, face: 0.5 },
  C: { subj: [0.35, 1.25, 0.1], pos: [-0.9, 1.7, 4.3], fov: 46, face: 0.5 },
};
const camFor = (id: ShotId, tau: number): Cam => {
  const s = SHOT[id];
  const k = 1 - 0.07 * tau; // the push-in the skill asks for
  const pos: V3 = [s.subj[0] + (s.pos[0] - s.subj[0]) * k, s.subj[1] + (s.pos[1] - s.subj[1]) * k, s.subj[2] + (s.pos[2] - s.subj[2]) * k];
  return { ...aim(pos, s.subj, s.fov, s.face), roll: 0.8 * tau };
};

const Scene: React.FC<{ id: ShotId; t: number }> = ({ id, t }) => {
  const people = {
    A: (
      <>
        <Bench p={[0, 0, 0]} />
        <Necklace p={[-0.2, 0.99, 0.12]} />
        <Blocky pose={live(base(0.05, -0.75, 0, 1, { armL: 0.95, armR: 0.8, headPitch: 0.3, pitch: 0.1 }), t, 1)} look={KARIGAR} emotion="happy" />
        <Blocky pose={live(base(-1.7, 0.9, 0.5, 1), t, 2)} look={JEWELLER} emotion="happy" />
      </>
    ),
    B: (
      <>
        <KeypadPhone p={[-0.35, 1.2, 0.5]} s={1.6} pressed={Math.floor(t * 3) % 12} />
        <AiOrb p={[-1.35, 1.95, 0.3]} t={t} />
        <Blocky pose={live(base(0.95, 0.4, -0.5, 1, { armR: 1.1, outR: 0.3, headYaw: -0.3 }), t, 3)} look={KARIGAR} emotion="happy" />
        <Box s={[3.4, 0.1, 1.2]} p={[-0.2, 0.6, 0.5]} c="#c9a56a" round={0.03} />
      </>
    ),
    C: (
      <>
        <Box s={[2.6, 0.9, 0.8]} p={[0.6, 0.45, 0.1]} c="#8e1c17" round={0.04} />
        <Box s={[2.74, 0.07, 0.94]} p={[0.6, 0.93, 0.1]} c="#f4efe6" round={0.02} />
        <Laptop p={[0.9, 0.97, 0.1]} yaw={-0.25} live={0.6 + 0.4 * Math.sin(t * 6)} />
        <Blocky pose={live(base(-0.5, 0.9, 0.35, 1, { armR: 0.5, headYaw: 0.5 }), t, 4)} look={JEWELLER} emotion="joy" />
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
    <AbsoluteFill style={{ background: "#f1e3c4" }}>
      <View mood={blockyDay} cam={cam} t={t} blur={0} sky={false} width={W} height={H}>
        <Scene id={shot} t={t} />
      </View>
    </AbsoluteFill>
  );
};
