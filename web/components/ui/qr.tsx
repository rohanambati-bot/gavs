"use client";

import QRCode from "qrcode";
import { useEffect, useState } from "react";

/** A QR code drawn as SVG in the browser (the link never leaves the device to be rendered). */
export function QR({ value, size = 180, label }: { value: string; size?: number; label?: string }) {
  const [svg, setSvg] = useState<string>("");
  useEffect(() => {
    let alive = true;
    QRCode.toString(value, { type: "svg", margin: 1, errorCorrectionLevel: "M", color: { dark: "#211915", light: "#fffdf8" } })
      .then((s) => alive && setSvg(s))
      .catch(() => alive && setSvg(""));
    return () => {
      alive = false;
    };
  }, [value]);
  return (
    <div role="img" aria-label={label ?? "QR code"} style={{ width: size, height: size }}
      className="overflow-hidden rounded-xl border border-line bg-card p-1.5 [&>svg]:h-full [&>svg]:w-full"
      dangerouslySetInnerHTML={{ __html: svg }} />
  );
}
