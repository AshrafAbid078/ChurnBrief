const storageKey = "churnbrief-theme";
const themeEvent = "churnbrief:theme";
const darkPreference = "(prefers-color-scheme: dark)";

type Theme = "light" | "dark";

export const themeBootstrap = `
  try {
    const theme = localStorage.getItem(${JSON.stringify(storageKey)});
    if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
  } catch {}
`;

export function getTheme(): Theme {
  const preference = document.documentElement.dataset.theme;
  if (preference === "light" || preference === "dark") return preference;
  return window.matchMedia(darkPreference).matches ? "dark" : "light";
}

export function getServerTheme(): Theme {
  return "light";
}

export function setTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(storageKey, theme);
  } catch {
    // The current page can still switch when storage is unavailable.
  }
  window.dispatchEvent(new Event(themeEvent));
}

export function subscribeTheme(notify: () => void): () => void {
  const preference = window.matchMedia(darkPreference);
  function onStorage(event: StorageEvent) {
    if (event.key !== storageKey && event.key !== null) return;
    if (event.newValue === "light" || event.newValue === "dark") {
      document.documentElement.dataset.theme = event.newValue;
    } else {
      delete document.documentElement.dataset.theme;
    }
    notify();
  }
  preference.addEventListener("change", notify);
  window.addEventListener(themeEvent, notify);
  window.addEventListener("storage", onStorage);
  return () => {
    preference.removeEventListener("change", notify);
    window.removeEventListener(themeEvent, notify);
    window.removeEventListener("storage", onStorage);
  };
}
