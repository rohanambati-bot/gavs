"use client";

import { useEffect, useState } from "react";

/** Let the document finish loading before starting optional work. */
export function afterWindowLoad(callback: () => void) {
  if (document.readyState === "complete") {
    callback();
    return () => {};
  }

  let task: ReturnType<typeof setTimeout> | undefined;
  const loaded = () => { task = setTimeout(callback, 0); };
  window.addEventListener("load", loaded, { once: true });
  return () => {
    window.removeEventListener("load", loaded);
    clearTimeout(task);
  };
}

export function useWindowLoaded() {
  const [loaded, setLoaded] = useState(false);
  useEffect(() => afterWindowLoad(() => setLoaded(true)), []);
  return loaded;
}
