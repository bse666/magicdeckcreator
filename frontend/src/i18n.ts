import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./locales/en.json";
import de from "./locales/de.json";

// English is the default and fallback. Other languages are optional files in
// ./locales that may translate only some strings.
export const resources = {
  en: { translation: en },
  de: { translation: de },
} as const;

void i18n.use(initReactI18next).init({
  resources,
  lng: navigator.language.split("-")[0],
  fallbackLng: "en",
  interpolation: { escapeValue: false },
});

export default i18n;
