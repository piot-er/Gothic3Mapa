// Konwertuje dane z RumoOr/Gothic-3-Interactive-Map (BSD-2) do formatu aplikacji.
// Użycie: node konwertuj.js <folder_z_pobranymi> <folder_web>
const fs = require("fs"), path = require("path"), vm = require("vm");
const [src, web] = process.argv.slice(2);

const ctx = {};
vm.runInNewContext(fs.readFileSync(path.join(src, "data_pl.js"), "utf8") +
  "\n;this.M = jsonMenu; this.D = jsonData; this.L = localization;", ctx, {timeout: 5000});

const MAPS = {
  world:    {name: "Mapa świata", lat: [-214000, 199000], lng: [-242500, 157000]},
  alshedim: {name: "Al Shedim",   lat: [-178000, -138000], lng: [-62000, -22000]},
};
const typeId = f => f.properties.type + (f.properties.type !== "teleporter" ? "_" + parseInt(f.properties.tag) : "");
const inside = (m, c) => c[0] >= m.lng[0] && c[0] <= m.lng[1] && c[1] >= m.lat[0] && c[1] <= m.lat[1];

const categories = [], catMap = {};
for (const g of ctx.M) for (const it of g.items) {
  const c = {id: it.id, name: it.name, group: g.title, color: g.color, icon: "ic_marker_" + it.id + ".png",
             on: !!it.checked, onMap: it.map || "all"};
  if (it.id === "location") c.icon = null;
  categories.push(c); catMap[it.id] = c;
}

const markers = [], skipped = {};
for (const f of ctx.D) {
  const p = f.properties, co = f.geometry.coordinates;
  const cat = p.label ? "location" : typeId(f);
  if (!catMap[cat]) { skipped[cat] = (skipped[cat] || 0) + 1; continue; }
  for (const [mid, m] of Object.entries(MAPS)) {
    if (p.map && p.map !== mid) continue;
    if (!inside(m, co)) continue;
    markers.push({
      id: mid + ":" + co[0] + "_" + co[1],
      map: mid,
      x: +((co[0] - m.lng[0]) / (m.lng[1] - m.lng[0])).toFixed(6),
      y: +((m.lat[1] - co[1]) / (m.lat[1] - m.lat[0])).toFixed(6),
      cat,
      name: p.name + (p.index > -1 && p.type !== "npc" && !p.label ? " #" + (p.index + 1) : ""),
      count: p.count > 1 ? p.count : undefined,
      note: p.description ? String(p.description).replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]+>/g, "") : undefined,
      label: p.label ? true : undefined,
      screen: p.screen || undefined,
    });
  }
}

const out = {source: "RumoOr/Gothic-3-Interactive-Map (BSD-2-Clause)", maps: Object.fromEntries(Object.entries(MAPS).map(([k, v]) => [k, v.name])), categories, markers};
fs.mkdirSync(path.join(web, "dane"), {recursive: true});
fs.writeFileSync(path.join(web, "dane", "g3data.json"), JSON.stringify(out));

const per = {};
for (const m of markers) per[m.cat] = (per[m.cat] || 0) + 1;
console.log("markers:", markers.length, "world:", markers.filter(m => m.map === "world").length, "alshedim:", markers.filter(m => m.map === "alshedim").length);
console.log("skipped:", JSON.stringify(skipped));
for (const c of categories) console.log(c.group.padEnd(14), c.id.padEnd(16), String(per[c.id] || 0).padStart(5), c.name, c.on ? "(on)" : "");
