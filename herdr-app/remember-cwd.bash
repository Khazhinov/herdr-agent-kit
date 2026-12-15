# Source from interactive Bash. Remember only the top-level Herdr shell.
[[ $- == *i* && ${HC_TERMINAL_ID-} =~ ^t[a-z0-9]+$ && -z ${_herdr_record-} ]] || return 0
for _herdr_try in 1 2 3; do
    _herdr_key=$(timeout 2 hc get "$HC_TERMINAL_ID" --json 2>/dev/null |
    python3 -c 'import json,sys
t=json.load(sys.stdin)
if t["pid"] == int(sys.argv[1]) and t["labels"].get("herdr.space"):
    print(t["created_ms"])' "$$" 2>/dev/null)
    [[ $_herdr_key =~ ^[0-9]+$ ]] && break
    sleep 0.2
done
[[ $_herdr_key =~ ^[0-9]+$ ]] || return 0
_herdr_dir="$HOME/.local/state/herdr-cwd"
mkdir -p -m 700 -- "$_herdr_dir" || return 0
_herdr_record="$_herdr_dir/$HC_TERMINAL_ID-$_herdr_key"
_herdr_last=
if [[ $PWD == "$HOME" && -f $_herdr_record ]] &&
    IFS= read -r -d '' _herdr_last < "$_herdr_record" && [[ $_herdr_last == /* ]]; then
    # DrvFS can appear after the restored shell. Wait only for a missing mount.
    if [[ $_herdr_last =~ ^(/mnt/[[:alpha:]])/ ]]; then
        _herdr_mount=${BASH_REMATCH[1]}
        for (( _herdr_try=0; _herdr_try<20; _herdr_try++ )); do
            [[ -d $_herdr_last ]] && break
            mountpoint -q -- "$_herdr_mount" && break
            sleep 0.5
        done
    fi
    if ! builtin cd -- "$_herdr_last" 2>/dev/null; then
        printf 'Herdr folder unavailable: %q\n' "$_herdr_last" >&2
    fi
fi

_herdr_save_cwd() {
    local rc=$?
    if [[ $PWD != "$HOME" && $PWD != "$_herdr_last" && -d $PWD ]]; then
        (umask 077
         printf '%s\0' "$PWD" > "$_herdr_record.$$" &&
             command mv -f -- "$_herdr_record.$$" "$_herdr_record") && _herdr_last=$PWD
    fi
    return "$rc"
}
PROMPT_COMMAND+=(_herdr_save_cwd)
_herdr_save_cwd
