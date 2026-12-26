import { setLanguage, useLanguage } from "../services/i18n";

const LANGUAGES = {
  es: { name: "Español", short: "ES" },
  gl: { name: "Galego", short: "GL" },
  en: { name: "English", short: "EN" },
};

export function LanguageSelector() {
  const language = useLanguage();
  const { name, short } = LANGUAGES[language];

  return (
    <label className="language-selector">
      <span className="language-selector__name" lang={language} aria-hidden="true">{name}</span>
      <span className="language-selector__code" aria-hidden="true">{short}</span>
      <select aria-label="Idioma / Lingua / Language" value={language}
        onChange={(event) => setLanguage(event.target.value)}>
        {Object.entries(LANGUAGES).map(([code, option]) => (
          <option value={code} lang={code} key={code}>{option.name}</option>
        ))}
      </select>
    </label>
  );
}
