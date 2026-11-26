// Wires config.js into the page and lists the diagrams. No build step, no dependencies.
(function () {
  const cfg = window.SITE_CONFIG || {};
  const $ = (id) => document.getElementById(id);

  // Same diagrams as the report (docs/report/figures), rendered to PNG.
  const FIGURES = [
    ["architecture", "System overview: one colour per layer; Grafana joins InfluxDB and PostgreSQL on sensor_id."],
    ["ingestion", "One reading from MQTT message to InfluxDB point."],
    ["datamodel", "Readings in InfluxDB, sensor facts and limits in PostgreSQL."],
    ["thresholds", "Per-sensor thresholds: warn_max/crit_max become min/max, so fixed percentage steps hit each sensor's limits."],
    ["alerting", "One multi-dimensional alert rule produces one instance per sensor."],
    ["offline", "Offline detection: fill(0) keeps a silent sensor's series, and its moving average falls to 0."],
    ["modules", "Modules: one folder per service, and a small Python package for simulation."],
    ["scaling", "Staged scaling path."],
  ];

  const figures = $("figures");
  for (const [name, caption] of FIGURES) {
    const fig = document.createElement("figure");
    const img = document.createElement("img");
    img.src = `assets/${name}.png`;
    img.alt = caption;
    img.loading = "lazy";
    const cap = document.createElement("figcaption");
    cap.textContent = caption;
    fig.append(img, cap);
    figures.append(fig);
  }

  if (cfg.repoUrl) {
    $("repo-link").href = cfg.repoUrl;
    $("clone-url").textContent = cfg.repoUrl;
  }

  const url = (cfg.grafanaPublicUrl || "").trim();
  if (url) {
    for (const link of [$("open-dashboard"), $("frame-fallback"), $("dashboard-card")]) {
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener";
    }
    $("open-dashboard").hidden = false;
    if (cfg.embed) {
      $("dashboard").src = url;
      $("dashboard-frame").hidden = false;
      $("frame-note").hidden = false;
    } else {
      $("dashboard-card").hidden = false;
    }
  } else {
    $("not-configured").hidden = false;
  }
})();
