// @ts-check
// Сгенерировано tools/gen_openapi_ts.py --write
import { refusedFrom } from "/static/refusal.js";

/** @typedef {import("./openapi").paths} Paths */

export async function readJson(url, init = {}) {
  const res = await fetch(url, init);
  if (!res.ok) throw await refusedFrom(res);
  return res.json();
}

/** @overload
 * @param {"GET"} method
 * @param {"/api/catalog"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/catalog"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/data"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/data"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/data/{source}/samples"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/data/{source}/samples"]["get"]["parameters"]["path"], query?: Paths["/api/data/{source}/samples"]["get"]["parameters"]["query"]}} options
 * @returns {Promise<Paths["/api/data/{source}/samples"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/frontier-preview/cell/{cell_id}"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/frontier-preview/cell/{cell_id}"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/frontier-preview/cell/{cell_id}"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/frontier-preview/cell/{cell_id}/house3d"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/frontier-preview/cell/{cell_id}/house3d"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/frontier-preview/cell/{cell_id}/house3d"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/frontier-preview/index"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/frontier-preview/index"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/catalog"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/lab/catalog"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/catalog-3d"} path
 * @param {{signal?: AbortSignal, query: Paths["/api/lab/catalog-3d"]["get"]["parameters"]["query"]}} options
 * @returns {Promise<Paths["/api/lab/catalog-3d"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/datasets"} path
 * @param {{signal?: AbortSignal, query?: Paths["/api/lab/datasets"]["get"]["parameters"]["query"]}} [options]
 * @returns {Promise<Paths["/api/lab/datasets"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/datasets/item/{source}/{item_id}"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/lab/datasets/item/{source}/{item_id}"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/lab/datasets/item/{source}/{item_id}"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/datasets/item/{source}/{item_id}/house3d"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/lab/datasets/item/{source}/{item_id}/house3d"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/lab/datasets/item/{source}/{item_id}/house3d"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/datasets/items"} path
 * @param {{signal?: AbortSignal, query?: Paths["/api/lab/datasets/items"]["get"]["parameters"]["query"]}} [options]
 * @returns {Promise<Paths["/api/lab/datasets/items"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/datasets/overview"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/lab/datasets/overview"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/metrics"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/lab/metrics"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/metrics/blender/{house_id}/diff"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/lab/metrics/blender/{house_id}/diff"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/lab/metrics/blender/{house_id}/diff"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/metrics/blender/{method}/{house_id}/house3d"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/lab/metrics/blender/{method}/{house_id}/house3d"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/lab/metrics/blender/{method}/{house_id}/house3d"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/metrics/e2e/{case_id}/house3d"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/lab/metrics/e2e/{case_id}/house3d"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/lab/metrics/e2e/{case_id}/house3d"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/metrics/house/{mode}/{house_id}/diff"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/lab/metrics/house/{mode}/{house_id}/diff"]["get"]["parameters"]["path"], query?: Paths["/api/lab/metrics/house/{mode}/{house_id}/diff"]["get"]["parameters"]["query"]}} options
 * @returns {Promise<Paths["/api/lab/metrics/house/{mode}/{house_id}/diff"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/metrics/house/{mode}/{method}/{house_id}/house3d"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/lab/metrics/house/{mode}/{method}/{house_id}/house3d"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/lab/metrics/house/{mode}/{method}/{house_id}/house3d"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/metrics/hub"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/lab/metrics/hub"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/runs"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/lab/runs"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/runs/{run_id}"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/lab/runs/{run_id}"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/lab/runs/{run_id}"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/samples/{source}/{sample_id}/house3d"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/lab/samples/{source}/{sample_id}/house3d"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/lab/samples/{source}/{sample_id}/house3d"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/lab/stroim/{house_id}/house3d"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/lab/stroim/{house_id}/house3d"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/lab/stroim/{house_id}/house3d"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/markup"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/markup"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/markup/{house}/build"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/markup/{house}/build"]["post"]["parameters"]["path"], body: Paths["/api/markup/{house}/build"]["post"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/markup/{house}/build"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/markup/{house}/decision"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/markup/{house}/decision"]["post"]["parameters"]["path"], body: Paths["/api/markup/{house}/decision"]["post"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/markup/{house}/decision"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/markup/{house}/open"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/markup/{house}/open"]["post"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/markup/{house}/open"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/markup/{house}/preview"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/markup/{house}/preview"]["post"]["parameters"]["path"], body: Paths["/api/markup/{house}/preview"]["post"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/markup/{house}/preview"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/newhouse"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/newhouse"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/options"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/options"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/plans"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/plans"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/research-memory/gaps"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/research-memory/gaps"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/research-memory/search"} path
 * @param {{signal?: AbortSignal, query: Paths["/api/research-memory/search"]["get"]["parameters"]["query"]}} options
 * @returns {Promise<Paths["/api/research-memory/search"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/research-memory/source/{source_id}"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/research-memory/source/{source_id}"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/research-memory/source/{source_id}"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/restyle/options"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/restyle/options"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/review"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/review"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"PUT"} method
 * @param {"/api/review/{mode}/{house}/{slot}"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/review/{mode}/{house}/{slot}"]["put"]["parameters"]["path"], body: Paths["/api/review/{mode}/{house}/{slot}"]["put"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/review/{mode}/{house}/{slot}"]["put"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/review/{mode}/{house}/{slot}/house3d"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/review/{mode}/{house}/{slot}/house3d"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/review/{mode}/{house}/{slot}/house3d"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/rules"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/rules"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/runs"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/runs"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/runs"} path
 * @param {{signal?: AbortSignal, body: Paths["/api/runs"]["post"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/runs"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/runs/upload"} path
 * @param {{signal?: AbortSignal, body: Paths["/api/runs/upload"]["post"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/runs/upload"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/runs/{run_id}"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/runs/{run_id}"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/runs/{run_id}"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/runs/{run_id}/edit"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/runs/{run_id}/edit"]["post"]["parameters"]["path"], body: Paths["/api/runs/{run_id}/edit"]["post"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/runs/{run_id}/edit"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/runs/{run_id}/edit-reference"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/runs/{run_id}/edit-reference"]["post"]["parameters"]["path"], body: Paths["/api/runs/{run_id}/edit-reference"]["post"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/runs/{run_id}/edit-reference"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/runs/{run_id}/house3d"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/runs/{run_id}/house3d"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/runs/{run_id}/house3d"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/runs/{run_id}/pipeline"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/runs/{run_id}/pipeline"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/runs/{run_id}/pipeline"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/runs/{run_id}/restyle"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/runs/{run_id}/restyle"]["post"]["parameters"]["path"], body: Paths["/api/runs/{run_id}/restyle"]["post"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/runs/{run_id}/restyle"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/runs/{run_id}/schedule"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/runs/{run_id}/schedule"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/runs/{run_id}/schedule"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/runs/{run_id}/versions"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/runs/{run_id}/versions"]["get"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/runs/{run_id}/versions"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/runs/{run_id}/versions/{version}/restore"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/runs/{run_id}/versions/{version}/restore"]["post"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/runs/{run_id}/versions/{version}/restore"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/samples"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/samples"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/samples/{source}/{sample_id}"} path
 * @param {{signal?: AbortSignal, params: Paths["/api/samples/{source}/{sample_id}"]["post"]["parameters"]["path"]}} options
 * @returns {Promise<Paths["/api/samples/{source}/{sample_id}"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/spec"} path
 * @param {{signal?: AbortSignal, body: Paths["/api/spec"]["post"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/spec"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/spec/text"} path
 * @param {{signal?: AbortSignal, body: Paths["/api/spec/text"]["post"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/spec/text"]["post"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/studio"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/studio"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/studio/plans"} path
 * @param {{signal?: AbortSignal}} [options]
 * @returns {Promise<Paths["/api/studio/plans"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"GET"} method
 * @param {"/api/study/next"} path
 * @param {{signal?: AbortSignal, query?: Paths["/api/study/next"]["get"]["parameters"]["query"]}} [options]
 * @returns {Promise<Paths["/api/study/next"]["get"]["responses"][200]["content"]["application/json"]>}
 */

/** @overload
 * @param {"POST"} method
 * @param {"/api/study/vote"} path
 * @param {{signal?: AbortSignal, body: Paths["/api/study/vote"]["post"]["requestBody"]["content"]["application/json"]}} options
 * @returns {Promise<Paths["/api/study/vote"]["post"]["responses"][200]["content"]["application/json"]>}
 */
export function api(method, path, options = {}) {
  const { params, query, body, signal } = options;
  const url = path.replace(/\{(\w+)\}/g, (_, key) => encodeURIComponent(params[key]));
  const entries = query
    ? Object.entries(query)
        .filter(([, v]) => v !== undefined && v !== null)
        .map(([k, v]) => [k, String(v)])
    : [];
  const search = entries.length ? "?" + new URLSearchParams(entries) : "";
  const headers = body === undefined ? {} : { "Content-Type": "application/json" };
  return readJson(url + search, { method, signal, headers, body: JSON.stringify(body) });
}
