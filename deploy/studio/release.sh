#!/usr/bin/env bash
# Устанавливается администратором в /opt/genfacade. Из GitHub берутся только файлы приложения.
set -euo pipefail
cd /opt/genfacade
exec 9>/run/lock/genfacade-release
flock -n 9 || exit 0
repo=https://github.com/NikonFlex/gen-facade.git
api=https://api.github.com/repos/NikonFlex/gen-facade/actions/workflows/studio.yml/runs
mkdir -p releases
work=$(mktemp -d "$PWD/releases/build-XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
if [[ ${1:-} == --stage ]]; then
    revision=$2
else
    revision=$(curl -fsS --max-time 25 "$api?branch=main&status=success&per_page=1" |
        python3 -c 'import json,sys; print(next((r["head_sha"] for r in json.load(sys.stdin)["workflow_runs"] if r["event"] in ("push","workflow_dispatch")), ""))')
    [[ -n "$revision" ]] || exit 0
    if [[ -f live && $(cat live) == "$revision" ]]; then exit 0; fi
    [[ $(git ls-remote "$repo" refs/heads/main | cut -f1) == "$revision" ]] || exit 0
fi
[[ "$revision" =~ ^[0-9a-f]{40}$ ]] || exit 2
target="$PWD/releases/$revision"
if [[ ! -d "$target" ]]; then
    tmp=$work
    mkdir "$tmp/app"
    if [[ ${1:-} == --stage ]]; then
        tar -xf - -C "$tmp/app"
    else
        git clone -q --depth=1 --no-checkout --branch main "$repo" "$tmp/repo"
        [[ $(git -C "$tmp/repo" rev-parse HEAD) == "$revision" ]]
        git -C "$tmp/repo" archive HEAD genfacade braille tools tests/fixtures pyproject.toml README.md \
            facadebench markup splits docs/data docs/{metrics-results,facadebench-baselines,metrics}.md |
            tar -xf - -C "$tmp/app"
    fi
    mv "$tmp/app" "$target"
fi
mkdir -p "$target"/{outputs,data,tmp}
image=genfacade-studio:cpu
if [[ ! -s "$target/editor.npz" ]]; then
    scratch="$work/editor"
    mkdir "$scratch"
    chown 10001:10001 "$scratch"
    docker run --rm --network none --read-only --tmpfs /tmp --cap-drop ALL \
        -e OPENBLAS_NUM_THREADS=2 -v "$target:/app:ro" -v "$scratch:/editor" \
        "$image" sh -ec '
            cp -R /app /tmp/build
            python -m pip install -q --no-index --no-deps --no-build-isolation --target /editor/pkg /tmp/build
            python -m tools.train_editor /editor'
    cp -R "$scratch"/pkg/genfacade-*.dist-info "$target/"
    install -m 644 "$scratch/editor.npz" "$target/editor.npz"
fi
launch() {
    docker run -d --name "$1" --restart unless-stopped --network host --read-only \
        --tmpfs /tmp:rw,nosuid,size=384m --shm-size=128m --cap-drop ALL \
        --security-opt no-new-privileges --memory=1400m --pids-limit=256 \
        --label "genfacade.revision=$revision" --log-opt max-size=10m --log-opt max-file=3 \
        -e GENFACADE_EDIT_MODEL=/app/editor.npz -e OPENBLAS_NUM_THREADS=1 \
        -v "$PWD/lab/current/data:/app/data:ro" -v "$PWD/lab/current/tmp:/app/tmp:ro" \
        -v "$target:/app:ro" -v "$PWD/outputs:/app/outputs" "$image" \
        python -m uvicorn tools.orange:create --factory --host 127.0.0.1 --port "$2" --no-access-log
}
probe() {
    local base="http://127.0.0.1:$1"
    for path in / /lab /api/runs /api/studio/plans /static/studio/studio.js; do
        curl -fsS --max-time 12 --retry 10 --retry-connrefused --retry-delay 2 "$base$path" >/dev/null || return 1
    done
    curl -fsS --max-time 30 "$base/api/lab/datasets?limit=1" | python3 -c '
import sys, json
data = json.load(sys.stdin)
counts = data.get("counts", {})
sys.exit(not (data.get("items") and counts.get("step1", 0) > 40 and
              all(counts.get(k) for k in ("synthetic", "stroim", "buildingnet"))))' || return 1
    curl -fsS --max-time 15 "$base/api/lab/datasets/overview" | python3 -c '
import sys, json
data = json.load(sys.stdin)
sys.exit(not (data.get("dev82", {}).get("total") and
              any(s["id"] == "manual" and s["disk_count"] for s in data.get("sources", []))))' || return 1
    curl -fsS --max-time 15 "$base/api/lab/datasets/item/manual/st-100804" | python3 -c '
import sys, json
sys.exit(not json.load(sys.stdin).get("facadebench", {}).get("checks_total"))' || return 1
    curl -fsS --max-time 15 "$base/api/lab/datasets/items?source=manual&limit=1" | python3 -c '
import sys, json
sys.exit(not json.load(sys.stdin).get("items"))' || return 1
    curl -fsS --max-time 15 "$base/api/lab/metrics/hub" | python3 -c '
import sys, json
data = json.load(sys.stdin)
sys.exit(not (data.get("houses") and data.get("e2e17", {}).get("cases")))' || return 1
    curl -fsS --max-time 15 "$base/api/lab/metrics" | python3 -c '
import sys, json
data = json.load(sys.stdin)
sys.exit(not all(data.get(k) for k in ("step1_tables", "loss_curves", "reference_tables", "doc_tables")))' || return 1
    curl -fsS --max-time 15 "$base/api/lab/catalog" | python3 -c '
import sys, json
sys.exit(not json.load(sys.stdin).get("sections"))' || return 1
}
remove_container() {
    if docker inspect "$1" >/dev/null 2>&1; then docker rm -f "$1" >/dev/null; fi
}
name=genfacade-web
remove_container "$name-check"
launch "$name-check" 18016
if ! probe 18016; then docker logs --tail 20 "$name-check"; remove_container "$name-check"; exit 1; fi
remove_container "$name-check"
remove_container "$name-old"
if docker inspect "$name" >/dev/null 2>&1; then
    docker stop -t 45 "$name"
    docker rename "$name" "$name-old"
fi
rollback() {
    trap - ERR
    remove_container "$name"
    if docker inspect "$name-old" >/dev/null 2>&1; then
        docker rename "$name-old" "$name"
        docker start "$name"
    fi
}
trap 'rollback; exit 1' ERR
launch "$name" 18015
probe 18015
for path in / /lab; do
    [[ $(curl -sS --max-time 10 --resolve facade.indes-orange.ru:443:127.0.0.1 -o /dev/null -w '%{http_code}' "https://facade.indes-orange.ru$path") == 401 ]]
done
echo "$revision" >live.new
mv live.new live
trap - ERR
echo "Studio and Lab ready $revision"
