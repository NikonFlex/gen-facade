#!/usr/bin/env bash
# Временная установка с имитацией Docker и HTTP. Проверяем состояние после отказа.
set -euo pipefail
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
sed -e 's|^cd /opt/genfacade$|cd "$dir"|' -e 's|/run/lock/genfacade-release|"$dir/lock"|' deploy/studio/release.sh >"$dir/install"
export dir
revision=1234567890123456789012345678901234567890
mkdir -p "$dir/releases/$revision"
echo model >"$dir/releases/$revision/editor.npz"
echo previous >"$dir/live"
echo previous >"$dir/genfacade-web"
docker() {
    case "$1" in
        run) echo candidate >"$4" ;;
        inspect) test -f "$2" ;;
        rm) rm "$3" ;;
        stop) mv "$4" "$4.stopped"; touch "$4" ;;
        rename) mv "$2" "$3"; if [[ -f "$2.stopped" ]]; then mv "$2.stopped" "$3.stopped"; fi ;;
        start) mv "$2.stopped" "$2" ;;
        logs) : ;;
        *) exit 2 ;;
    esac
}
curl() {
    case "${!#}" in
        */api/lab/datasets/overview) if [[ "$failure" == overview ]]; then echo "{}"; else echo '{"sources":[{"id":"manual","disk_count":146}],"dev82":{"total":82}}'; fi ;;
        */api/lab/datasets/item/manual/st-100804) if [[ "$failure" == detail ]]; then echo "{}"; else echo '{"facadebench":{"checks_total":47}}'; fi ;;
        */api/lab/datasets/items*) if [[ "$failure" == manual ]]; then echo "{}"; else echo '{"items":[{"id":"st-100804"}]}'; fi ;;
        */api/lab/metrics/hub) if [[ "$failure" == hub ]]; then echo "{}"; else echo '{"houses":[{}],"e2e17":{"cases":[{}]}}'; fi ;;
        */api/lab/datasets*) if [[ "$failure" == datasets ]]; then echo "{}"; else echo '{"counts":{"synthetic":1,"step1":4800,"stroim":1,"buildingnet":1},"items":[{}]}'; fi ;;
        */api/lab/metrics*) if [[ "$failure" == metrics ]]; then echo "{}"; else echo '{"doc_tables":[{}],"step1_tables":[{}],"loss_curves":[{}],"reference_tables":[{}]}'; fi ;;
        */api/lab/catalog*) echo '{"sections":[{}]}' ;;
        https:*) if [[ "$failure" == auth ]]; then echo 200; else echo 401; fi ;;
        *18016*) [[ "$failure" != check ]] ;;
        *18015*) [[ "$failure" != live ]] ;;
        *) exit 2 ;;
    esac
}
export -f docker curl
for failure in check live auth datasets metrics overview manual detail hub; do
    export failure
    if bash "$dir/install" --stage "$revision"; then exit 1; fi
    grep -qx previous "$dir/live"
    grep -qx previous "$dir/genfacade-web"
done
export failure=none
bash "$dir/install" --stage "$revision"
grep -qx "$revision" "$dir/live"
grep -qx candidate "$dir/genfacade-web"
