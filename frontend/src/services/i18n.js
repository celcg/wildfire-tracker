import { useSyncExternalStore } from "react";
import translations from "../translations.json";

const STORAGE_KEY = "wildfire-language";
const supported = ["es", "gl", "en"];
let language = "es";
try {
  const saved = localStorage.getItem(STORAGE_KEY);
  if (supported.includes(saved)) language = saved;
} catch { /* The selector still works when storage is unavailable. */ }
const listeners = new Set();
const subscribe = (listener) => { listeners.add(listener); return () => listeners.delete(listener); };
export const getLanguage = () => language;
export const getLocale = () => ({ es: "es-ES", gl: "gl-ES", en: "en-GB" })[language];
export const t = (text) => translations[text]?.[language] ?? text;
export function setLanguage(next) {
  if (!supported.includes(next)) return;
  language = next;
  try { localStorage.setItem(STORAGE_KEY, next); } catch { /* Storage is optional. */ }
  document.documentElement.lang = next;
  listeners.forEach((listener) => listener());
}
export function useLanguage() {
  return useSyncExternalStore(subscribe, getLanguage, getLanguage);
}
if (typeof document !== "undefined") document.documentElement.lang = language;
