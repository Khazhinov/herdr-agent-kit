#!/usr/bin/env bash
set -eu
home=$(mktemp -d)
trap 'rm -rf -- "$home"' EXIT
export HOME="$home" HC_TERMINAL_ID=t123 PATH="$home:$PATH"
hook="$PWD/herdr-app/remember-cwd.bash"
cat > "$home/hc" <<'STUB'
#!/bin/bash
printf '{"pid":%s,"created_ms":%s,"labels":{"herdr.space":"test"}}' "$TEST_PID" "${STAMP:-1}"
STUB
chmod +x "$home/hc"
cd "$home"
mkdir 'a $folder'
probe() {
    bash --norc -ic 'export TEST_PID=$$; source "$1"; eval "$2"' bash "$hook" "$1"
}
probe 'cd "a \$folder"; _herdr_save_cwd'
probe '[[ $PWD == "$HOME/a \$folder" ]]'
STAMP=2 probe '[[ $PWD == "$HOME" ]]'
rmdir 'a $folder'
probe '[[ $PWD == "$HOME" && -s $_herdr_record ]]'
mkdir 'a $folder'
probe '[[ $PWD == "$HOME/a \$folder" ]]'
