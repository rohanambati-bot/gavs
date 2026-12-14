import React from "react";
import { Video } from "@remotion/media";
import {
  AbsoluteFill,
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
export type SceneData = {
  title: string;
  eyebrow: string;
  image?: string;
  body?: string;
  phone?: boolean;
  dark?: boolean;
  caption?: string;
};
const Screen: React.FC<{ image: string; style: React.CSSProperties }> = ({
  image,
  style,
}) => {
  const f = useCurrentFrame();
  const { objectFit, ...videoStyle } = style;
  return f < 48 ? (
    <Video
      src={staticFile("capture/clips/" + image + ".mp4")}
      muted
      style={videoStyle}
      objectFit={objectFit === "cover" ? "cover" : "contain"}
    />
  ) : (
    <Img src={staticFile("capture/" + image + ".png")} style={style} />
  );
};
export const ProductScene: React.FC<SceneData> = ({
  title,
  eyebrow,
  image,
  body,
  phone,
  dark,
  caption,
}) => {
  const f = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const ink = dark ? "#fbf4e7" : "#301f1b";
  return (
    <AbsoluteFill
      style={{
        background: dark ? "#481618" : "#f8f3e8",
        color: ink,
        fontFamily: "Hanken, sans-serif",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          position: "absolute",
          left: 56,
          top: 0,
          bottom: 0,
          width: 1,
          background: "#bc9658",
          opacity: 0.55,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 64,
          top: 0,
          bottom: 0,
          width: 1,
          background: "#bc9658",
          opacity: 0.25,
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 108,
          top: 36,
          right: 84,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          color: dark ? "#e8c788" : "#741f21",
          fontSize: 25,
          fontWeight: 700,
          letterSpacing: 1,
        }}
      >
        <span>Har Gram Hisab</span>
        <span style={{ fontWeight: 500, fontSize: 19, letterSpacing: 3 }}>
          EVERY AGREEMENT REMEMBERED
        </span>
      </div>
      {image ? (
        phone ? (
          <>
            <div
              style={{
                position: "absolute",
                left: 112,
                top: 205,
                width: 980,
                opacity: interpolate(f, [0, 15], [0, 1], {
                  extrapolateRight: "clamp",
                }),
                translate: `0 ${interpolate(f, [0, 24], [14, 0], { extrapolateRight: "clamp" })}px`,
              }}
            >
              <div
                style={{
                  color: "#a17b3d",
                  fontSize: 24,
                  letterSpacing: 4,
                  textTransform: "uppercase",
                }}
              >
                {eyebrow}
              </div>
              <h1
                style={{
                  fontFamily: "Fraunces,serif",
                  fontSize: 78,
                  lineHeight: 1.1,
                  fontWeight: 600,
                  margin: "28px 0 35px",
                  maxWidth: 940,
                }}
              >
                {title}
              </h1>
              {body && (
                <p
                  style={{
                    fontSize: 34,
                    lineHeight: 1.4,
                    maxWidth: 900,
                    opacity: 0.8,
                  }}
                >
                  {body}
                </p>
              )}
              <div
                style={{
                  width: 90,
                  height: 3,
                  background: "#b78e4c",
                  marginTop: 35,
                }}
              />
            </div>
            <div
              style={{
                position: "absolute",
                right: 170,
                top: 108,
                width: 465,
                height: 840,
                overflow: "hidden",
                borderRadius: 32,
                border: "1px solid #b89a69",
                boxShadow: "0 20px 65px #27150825",
              }}
            >
              <Screen
                image={image}
                style={{ width: 465, height: 840, objectFit: "cover" }}
              />
            </div>
          </>
        ) : (
          <>
            <div
              style={{
                position: "absolute",
                left: 112,
                top: 93,
                right: 100,
                display: "flex",
                gap: 22,
                alignItems: "baseline",
              }}
            >
              <span
                style={{
                  color: "#a17b3d",
                  fontSize: 22,
                  letterSpacing: 2,
                  textTransform: "uppercase",
                  whiteSpace: "nowrap",
                }}
              >
                {eyebrow}
              </span>
              <h1
                style={{
                  fontFamily: "Fraunces,serif",
                  fontSize: 43,
                  lineHeight: 1.1,
                  fontWeight: 600,
                  margin: 0,
                }}
              >
                {title}
              </h1>
            </div>
            <div
              style={{
                position: "absolute",
                left: 112,
                top: 164,
                width: 1696,
                height: 773,
                overflow: "hidden",
                borderRadius: 18,
                border: "1px solid #cbb99a",
                boxShadow: "0 12px 35px #27150815",
              }}
            >
              <Screen
                image={image}
                style={{
                  position: "absolute",
                  width: 1696,
                  height: 954,
                  top: image === "20-verified" ? -180 : 0,
                  objectFit: "contain",
                  translate: `0 ${interpolate(f, [0, durationInFrames], ["0px", "-18px"], { extrapolateRight: "clamp" })}`,
                }}
              />
            </div>
          </>
        )
      ) : (
        <div
          style={{
            position: "absolute",
            left: 150,
            right: 140,
            top: 230,
            opacity: interpolate(f, [0, 20], [0, 1], {
              extrapolateRight: "clamp",
            }),
          }}
        >
          <div
            style={{
              color: "#bf9c60",
              fontSize: 28,
              letterSpacing: 5,
              textTransform: "uppercase",
            }}
          >
            {eyebrow}
          </div>
          <h1
            style={{
              fontFamily: "Fraunces,serif",
              fontSize: 108,
              lineHeight: 1.08,
              fontWeight: 550,
              margin: "40px 0",
              maxWidth: 1550,
            }}
          >
            {title}
          </h1>
          {body && (
            <p
              style={{
                fontSize: 42,
                lineHeight: 1.4,
                maxWidth: 1500,
                opacity: 0.83,
              }}
            >
              {body}
            </p>
          )}
          <div
            style={{
              width: 125,
              height: 4,
              background: "#b99658",
              marginTop: 45,
            }}
          />
        </div>
      )}
      <div
        style={{
          position: "absolute",
          left: 108,
          right: 92,
          bottom: 29,
          display: "flex",
          justifyContent: "space-between",
          gap: 20,
          alignItems: "center",
          fontSize: 19,
          color: dark ? "#ddc6b4" : "#866f5d",
        }}
      >
        <span>Synthetic records · browser simulation · no paid calls</span>
        <span style={{ letterSpacing: 2 }}>{eyebrow}</span>
      </div>
      {caption && (
        <div
          style={{
            position: "absolute",
            left: 130,
            right: 130,
            bottom: 72,
            textAlign: "center",
            fontSize: 30,
            lineHeight: 1.3,
            color: "#fff9ee",
            background: "#301b19ed",
            padding: "13px 32px",
            borderRadius: 9,
            boxShadow: "0 3px 18px #0002",
          }}
        >
          {caption}
        </div>
      )}
    </AbsoluteFill>
  );
};
