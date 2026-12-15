"use client";

import { useEffect, useState } from "react";

type Area = { x: number; y: number; width: number; height: number; viewportWidth: number; viewportHeight: number };
const padding = 7;

export function useSpotlight(selector: string | null, route: string) {
  const [measurement, setMeasurement] = useState<{ key: string; area: Area | null }>({ key: "", area: null });
  const key = `${route}:${selector ?? ""}`;
  useEffect(() => {
    if (!selector) return;
    let target: Element | null = null;
    let frame = 0;
    const resize = new ResizeObserver(schedule);
    function measure() {
      const dialog = document.querySelector('[role="dialog"][aria-modal="true"]');
      const next = dialog ?? selector!.split(",").flatMap(part => Array.from(document.querySelectorAll(part))).find(n => n.getClientRects().length) ?? null;
      if (next !== target) {
        resize.disconnect();
        target = next;
        if (target) {
          resize.observe(target);
          if (!dialog) target.scrollIntoView({
            block: "center",
            behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
          });
        }
      }
      const rect = target?.getBoundingClientRect();
      const w = document.documentElement.clientWidth;
      const h = window.visualViewport?.height ?? window.innerHeight;
      const x = Math.max(3, (rect?.left ?? 0) - padding);
      const y = Math.max(3, (rect?.top ?? 0) - padding);
      const width = Math.min(w - 3, (rect?.right ?? 0) + padding) - x;
      const height = Math.min(h - 3, (rect?.bottom ?? 0) + padding) - y;
      const area = rect && width > 0 && height > 0 ? { x, y, width, height, viewportWidth: w, viewportHeight: h } : null;
      setMeasurement(previous => previous.key === key && JSON.stringify(previous.area) === JSON.stringify(area)
        ? previous : { key, area });
    }
    function schedule() {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(measure);
    }
    const changes = new MutationObserver(schedule);
    changes.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["hidden", "aria-hidden", "data-tour"] });
    window.addEventListener("scroll", schedule, true);
    window.addEventListener("resize", schedule);
    window.visualViewport?.addEventListener("resize", schedule);
    schedule();
    return () => {
      cancelAnimationFrame(frame);
      changes.disconnect();
      resize.disconnect();
      window.removeEventListener("scroll", schedule, true);
      window.removeEventListener("resize", schedule);
      window.visualViewport?.removeEventListener("resize", schedule);
    };
  }, [selector, key]);
  return measurement.key === key ? measurement.area : null;
}

export function placeTooltip(area: Area | null) {
  if (!area) return { right: 12, bottom: 12 };
  const { x, y, width, height, viewportWidth: w, viewportHeight: h } = area;
  const margin = 12;
  if (w >= 960 && w - x - width >= 375) return { left: x + width + margin, top: Math.max(margin, Math.min(y, h - 305)) };
  if (w >= 960 && x >= 375) return { left: x - 372, top: Math.max(margin, Math.min(y, h - 305)) };
  const topSpace = y;
  const bottomSpace = h - y - height;
  const right = Math.max(margin, Math.min(w - 375, w - x - width));
  if (topSpace >= 260) return { right, bottom: h - y + margin };
  if (bottomSpace >= 260) return { right, top: y + height + margin };
  return y + height / 2 > h / 2 ? { right, top: margin } : { right, bottom: margin };
}
