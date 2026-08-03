#!/usr/bin/env bash
# tailor.sh "<Company>" <jd-file> [--allow-vendor-names]
#
# Thin wrapper so the common case is one line. Everything it does is available
# as `resume-tailor tailor ...`; this just finds the project's virtualenv first
# so you do not have to remember to activate it.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ $# -lt 2 ]]; then
  echo "usage: $(basename "$0") \"<Company>\" <jd-file> [--allow-vendor-names]" >&2
  exit 2
fi

python="$here/.venv/bin/python"
[[ -x "$python" ]] || python="$(command -v python3)"

cd "$here"
exec "$python" -m resume_tailor tailor "$@"
