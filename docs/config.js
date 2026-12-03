// Site configuration — safe to commit (no secrets here).
window.SITE_CONFIG = {
  title: "Room voltage",
  deviceLabel: "Tapo smart plug",

  // Where readings come from. "auto" means:
  //  - on https://<user>.github.io/<repo>/ → the repo's `data` branch:
  //    https://raw.githubusercontent.com/<user>/<repo>/data/readings.json
  //  - anywhere else (local preview) → data/readings.json next to this page
  // Set an explicit URL here to override.
  dataUrl: "auto",

  // Indian mains: 230 V nominal, supply tolerance +10% / -6%.
  nominalVoltage: 230,
  lowVoltage: 216,
  highVoltage: 253,

  // How often the page re-fetches data (ms).
  refreshMs: 60_000,
};
