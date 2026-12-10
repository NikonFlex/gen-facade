// Кнопка «DXF» у листа фасадов (gf#402): тот же лист — файлом для CAD (LibreCAD, AutoCAD).
// Как query.js и feed.js — логика без DOM: узлы создаёт переданный `doc`, страница отдаёт document.
export function dxfButton(step, meta, runId, doc) {
  if (Number(step) !== 6 || !meta?.sheet_json) return null;
  const link = doc.createElement("a");
  link.setAttribute("class", "btn");
  link.setAttribute("href", `/api/runs/${encodeURIComponent(runId)}/sheet.dxf`);
  link.setAttribute("download", `${runId}.dxf`);
  link.setAttribute("title", "Скачать лист в DXF — открывается в CAD");
  link.textContent = "DXF";
  return link;
}
