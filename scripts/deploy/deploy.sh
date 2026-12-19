#!/bin/bash
#***********************************************************************************
# Installs spiderweb from GitHub, to be run by the user "web" on the server
#   ./deploy.sh test            development branch -> /home/web/spiderweb_test (service spiderweb-test)
#   ./deploy.sh prod            master branch      -> /home/web/spiderweb      (service spiderweb)
#   ./deploy.sh prod v2.6       a tag or a branch instead of the default one
#   -y                          as first option: do not ask the confirmation for prod
# The python environment (.venv) is created by uv. local/ (configuration, users, data)
# and the log are not in the repository, so they are never touched by an update.
# If the new version does not start, the previous one is restored.
#***********************************************************************************
set -u
export PATH="$HOME/.local/bin:$PATH"
REPO=https://github.com/coulisse/spiderweb.git
BASE=${SPIDERWEB_BASE:-$HOME}
PY=${SPIDERWEB_PYTHON:-3.12}

ask=1
if [ "${1:-}" == "-y" ]; then ask=0; shift; fi
case "${1:-}" in
	test) dir=$BASE/spiderweb_test; ref=${2:-development}; svc=spiderweb-test; port=5000 ;;
	prod) dir=$BASE/spiderweb;      ref=${2:-master};      svc=spiderweb;      port=8080 ;;
	*) sed -n '2,11p' "$0" | cut -c2-; exit 1 ;;
esac

die() { echo "ERROR: $*" >&2; exit 1; }
command -v uv >/dev/null || die "uv is not installed (curl -LsSf https://astral.sh/uv/install.sh | sh)"
exec 9>"$BASE/.deploy.lock"; flock -n 9 || die "another deploy is running"

if [ "$1" == "prod" ] && [ $ask -eq 1 ]; then
	read -r -p "Deploy '$ref' in PRODUCTION ($dir) and restart $svc? [yes/N] " a
	[ "$a" == "yes" ] || die "cancelled"
fi

# --- source code -------------------------------------------------------------------
if [ -d "$dir" ] && [ ! -d "$dir/.git" ]; then
	# first time: the folder is not a clone (a zip, or does not exist yet): clone and bring the settings
	old="${dir}.before_git_$(date +%Y%m%d_%H%M%S)"
	echo "the current $dir is not a git clone: moved to $old"
	mv "$dir" "$old" || die "move failed"
	git clone --branch "$ref" "$REPO" "$dir" || die "clone failed"
	mkdir -p "$dir/local/cfg" "$dir/local/data" "$dir/local/log"
	if [ -f "$dir/pyproject.toml" ]; then   # layout >= 2.6: everything is in local/
		[ -f "$old/cfg/config.json" ] && cp "$old/cfg/config.json" "$dir/local/cfg/config.json"
		[ -d "$old/data" ] && cp -n "$old"/data/* "$dir/local/data/" 2>/dev/null
	else
		[ -f "$old/cfg/config.json" ] && cp "$old/cfg/config.json" "$dir/cfg/config.json"
		[ -d "$old/data" ] && cp -n "$old"/data/* "$dir/data/" 2>/dev/null
	fi
	if [ -d "$old/log" ]; then   # the log is in local/log from 2.6, in log/ before
		if [ -f "$dir/pyproject.toml" ]; then cp -a "$old/log/." "$dir/local/log/"; else mkdir -p "$dir/log"; cp -a "$old/log/." "$dir/log/"; fi
	fi
	prev=""
elif [ -d "$dir/.git" ]; then
	cd "$dir" || die "cd"
	prev=$(git rev-parse HEAD)
	git fetch --tags --force origin || die "fetch failed"
	if git rev-parse -q --verify "origin/$ref" >/dev/null; then target="origin/$ref"; else target="$ref"; fi
	git checkout -q -f "$ref" 2>/dev/null || git checkout -q -f -B "$ref" "$target" || die "checkout of $ref failed"
	git reset -q --hard "$target" || die "reset failed"
else
	git clone --branch "$ref" "$REPO" "$dir" || die "clone failed"
	prev=""
fi
cd "$dir" || die "cd"
echo "version: $(git rev-parse --short HEAD) ($ref) ${prev:+ <- previous ${prev:0:7}}"

# --- python environment, recreated from scratch by uv -------------------------------
install_env() {
	rm -rf .venv
	if [ -f pyproject.toml ]; then
		uv sync --locked --no-dev --python "$PY"
	else   # old releases: requirements.txt
		uv venv --python "$PY" .venv && uv pip install --python .venv/bin/python -r requirements.txt
	fi
}
install_env || die "python environment failed: the service has not been touched"

# --- service file: the one in the repository (only if changed) ---------------------------
unit="$dir/scripts/deploy/$svc.service"
if [ -f "$unit" ] && ! cmp -s "$unit" "/etc/systemd/system/$svc.service"; then
	echo "updating /etc/systemd/system/$svc.service"
	sudo /usr/bin/install -m 644 "$unit" "/etc/systemd/system/$svc.service" && sudo /usr/bin/systemctl daemon-reload || die "service file not updated"
fi

# --- restart and check ----------------------------------------------------------------
# the application computes the plots before it listens: on a small server it takes minutes (up to 5)
is_up() {
	for _ in $(seq 1 150); do
		sleep 2
		systemctl is-active -q "$svc" || continue
		curl -s -o /dev/null --max-time 5 "http://127.0.0.1:$port/" && return 0
	done
	return 1
}
sudo /usr/bin/systemctl restart "$svc" || die "restart failed"
if is_up; then
	echo "OK: $svc is running"
	exit 0
fi
echo "the new version does not answer: $(journalctl -u "$svc" -n 15 --no-pager 2>/dev/null)" >&2
if [ -n "$prev" ]; then
	echo "restoring ${prev:0:7}" >&2
	git reset -q --hard "$prev" && install_env && sudo /usr/bin/systemctl restart "$svc" && is_up && echo "previous version restored" >&2
fi
exit 1
