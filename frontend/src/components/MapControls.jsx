import { useEffect } from "react";
import { ZoomControl, useMap } from "react-leaflet";
import { t, useLanguage } from "../services/i18n";

/** Leaflet writes these labels itself, outside React, and only in English. */
export function MapControls() {
  const language = useLanguage();
  const map = useMap();

  useEffect(() => {
    const labelCloseButtons = () => {
      map.getPane("popupPane")
        .querySelectorAll(".leaflet-popup-close-button")
        .forEach((button) => button.setAttribute("aria-label", t("Close popup")));
    };
    const { attributionControl } = map;
    attributionControl.setPrefix(
      attributionControl.options.prefix.replace(
        /title="[^"]*"/,
        `title="${t("A JavaScript library for interactive maps")}"`,
      ),
    );
    labelCloseButtons();
    map.on("popupopen", labelCloseButtons);
    return () => map.off("popupopen", labelCloseButtons);
  }, [language, map]);

  // Leaflet reads the titles only on creation, so a new language needs a new control.
  return (
    <ZoomControl
      key={language}
      zoomInTitle={t("Zoom in")}
      zoomOutTitle={t("Zoom out")}
    />
  );
}
