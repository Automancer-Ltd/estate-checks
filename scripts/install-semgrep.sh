#!/usr/bin/env bash
# Install the pinned Semgrep from a hash-locked requirements file, bounded and retried.
#
# Every package is checked against requirements/semgrep.txt: Semgrep and every one of its
# dependencies, by exact version and sha256, wheels only (an sdist would run its own build
# code). A dependency that is republished, swapped or newly released cannot run inside a
# consumer's job, where the job's GITHUB_TOKEN and any secrets it reads are present.
# Before this, only Semgrep itself was pinned and every dependency resolved fresh per run.
#
# On 19 Oct 2026 automancer-ops run 39334640234 hung 9m23s in "Set up Semgrep" (normally ~10s)
# until the job hit its 10-minute cap, so each attempt runs under timeout(1) and is retried.
#
# Usage: install-semgrep.sh <version>
# Env: SEMGREP_INSTALL_ATTEMPTS (3), SEMGREP_INSTALL_TIMEOUT seconds per attempt (120),
#      SEMGREP_BIN_DIR where the semgrep command is linked ($HOME/.local/bin),
#      SEMGREP_VENV the environment it is installed into (under $HOME/.local/share).
set -euo pipefail

version="${1:?usage: install-semgrep.sh <version>}"
attempts="${SEMGREP_INSTALL_ATTEMPTS:-3}"
attempt_seconds="${SEMGREP_INSTALL_TIMEOUT:-120}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
requirements="$root/requirements/semgrep.txt"
uv_requirements="$root/requirements/uv.txt"
bin_dir="${SEMGREP_BIN_DIR:-$HOME/.local/bin}"
venv="${SEMGREP_VENV:-$HOME/.local/share/estate-checks/semgrep-$version}"
bootstrap="${venv}.bootstrap"

locked="$(sed -n 's/^semgrep==\([^ ]*\).*/\1/p' "$requirements")"
if [ "$version" != "$locked" ]; then
  echo "install-semgrep: semgrep $version has no hash lock; requirements/semgrep.txt pins $locked." >&2
  echo "install-semgrep: use the action's default semgrep-version, or install semgrep $version on the runner first." >&2
  exit 1
fi

# The attempt runs in a child bash, so it needs these in its environment.
export requirements uv_requirements venv bootstrap
export UV_HTTP_TIMEOUT=30
export PIP_DEFAULT_TIMEOUT=15 PIP_RETRIES=1

install_once() {
  rm -rf "$venv" "$bootstrap"
  if command -v uv >/dev/null 2>&1; then
    # 3.12: every locked wheel exists for it, and uv fetches it if the runner lacks it.
    # The newest Python a runner offers can predate a dependency's wheels (3.15, Dec 2026).
    uv venv --quiet --python 3.12 "$venv"
    uv pip install --quiet --python "$venv/bin/python" --require-hashes --only-binary ':all:' -r "$requirements"
  else
    # No uv: python3 can be newer than every locked wheel (3.15 on automancer-bd's
    # Blacksmith runner, 19 Dec 2026, left pip no ruamel-yaml-clib wheel). The uv
    # wheel is py3-none, so it installs on any python3; bootstrapping it into a
    # throwaway venv lets uv fetch the same Python 3.12 the uv path uses.
    python3 -m venv "$bootstrap"
    "$bootstrap/bin/python" -m pip install --quiet --disable-pip-version-check \
      --require-hashes --only-binary ':all:' -r "$uv_requirements"
    "$bootstrap/bin/uv" venv --quiet --python 3.12 "$venv"
    "$bootstrap/bin/uv" pip install --quiet --python "$venv/bin/python" \
      --require-hashes --only-binary ':all:' -r "$requirements"
    rm -rf "$bootstrap"
  fi
}

attempt=1
while [ "$attempt" -le "$attempts" ]; do
  # -k: if the installer ignores TERM, KILL it shortly after.
  if timeout -k 5 "$attempt_seconds" bash -c "$(declare -f install_once); set -euo pipefail; install_once"; then
    mkdir -p "$bin_dir"
    # `semgrep` hands most commands to `pysemgrep`, found by name on PATH with its own
    # directory appended last: link the locked one beside it, or a pysemgrep already
    # on the runner's PATH runs instead of the hash-checked install (t41533).
    ln -sf "$venv/bin/semgrep" "$bin_dir/semgrep"
    ln -sf "$venv/bin/pysemgrep" "$bin_dir/pysemgrep"
    echo "install-semgrep: semgrep ${version} installed, every package hash-checked (attempt ${attempt})"
    exit 0
  fi
  echo "install-semgrep: attempt ${attempt}/${attempts} failed or timed out after ${attempt_seconds}s" >&2
  attempt=$((attempt + 1))
  [ "$attempt" -gt "$attempts" ] || sleep 2
done

echo "install-semgrep: could not install semgrep ${version} after ${attempts} attempts of ${attempt_seconds}s" >&2
exit 1
