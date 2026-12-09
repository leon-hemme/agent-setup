#!/usr/bin/env bash
# Lists running Claude Code sessions and ends the ones you choose, including their MCP servers.
# A process cannot tell whether its session is archived, so nothing is ended without being chosen.
#
# Usage:
#   claude-sessions-cleanup.sh            interactive: list, then ask y/n per session
#   claude-sessions-cleanup.sh --list     list only
#   claude-sessions-cleanup.sh PID...     end the given sessions without asking
#
# The session that runs this script (if any) is marked and never ended.
# Title, last activity and prompts come from ~/.claude/sessions/<PID>.json and the session
# transcript; reading them needs jq.

set -u

readonly GRACE_SECONDS=5
readonly SESSION_REGISTRY_DIR="$HOME/.claude/sessions"
readonly PROMPT_PREVIEW_LENGTH=120

# Prints the PIDs of all running Claude Code session processes.
list_session_pids() {
    ps -eo pid=,comm= | awk '$2 == "claude" { print $1 }'
}

# Prints the PID of the Claude session that is an ancestor of this script, or nothing.
find_own_session_pid() {
    local pid=$$
    while [ "$pid" -gt 1 ]; do
        if [ "$(ps -o comm= -p "$pid" 2>/dev/null)" = "claude" ]; then
            echo "$pid"
            return
        fi
        pid=$(ps -o ppid= -p "$pid" 2>/dev/null | tr -d ' ')
        [ -z "$pid" ] && return
    done
}

# Prints all descendant PIDs of the given PID, one per line.
# $1: parent PID
list_descendant_pids() {
    local child
    for child in $(ps -o pid= --ppid "$1" 2>/dev/null); do
        echo "$child"
        list_descendant_pids "$child"
    done
}

# Prints the summed resident memory in MB of the given PIDs.
# $@: PIDs
sum_memory_mb() {
    ps -o rss= -p "$(echo "$@" | tr ' ' ',')" 2>/dev/null | awk '{ sum += $1 } END { printf "%d", sum / 1024 }'
}

# Prints the names of the MCP servers started by a session, comma-separated.
# $@: descendant PIDs of the session
list_mcp_names() {
    local pid
    for pid in "$@"; do
        ps -o args= -p "$pid" 2>/dev/null | grep -oE 'npm exec [^ ]+' | sed 's/npm exec //'
    done | sort -u | paste -sd, -
}

# Prints a field from the session registry file that Claude Code writes per PID, or nothing.
# $1: session PID, $2: field name (e.g. sessionId, name, status)
read_session_registry_field() {
    jq -r --arg field "$2" '.[$field] // empty' "$SESSION_REGISTRY_DIR/$1.json" 2>/dev/null
}

# Prints the path of a session's transcript file, or nothing.
# $1: session ID
find_transcript_file() {
    [ -n "$1" ] && find "$HOME/.claude/projects" -maxdepth 2 -name "$1.jsonl" 2>/dev/null | head -n 1
}

# Prints the first prompt the user typed in a transcript, without IDE/system tags, shortened.
# $1: transcript file
extract_first_prompt() {
    jq -r 'select(.type == "user" and (.isMeta | not)) | .message.content
        | if type == "string" then . else (map(select(.type == "text").text) | join(" ")) end
        | gsub("(?s)<(ide_[a-z_]+|system-reminder|command-message)>.*?</\\1>"; "")
        | gsub("<[^>]+>"; "") | gsub("\\s+"; " ") | ltrimstr(" ")
        | select(length > 0)' "$1" 2>/dev/null | head -n 1 | cut -c1-"$PROMPT_PREVIEW_LENGTH"
}

# Prints the latest prompt recorded in a transcript, shortened.
# $1: transcript file
extract_last_prompt() {
    jq -r 'select(.type == "last-prompt").lastPrompt' "$1" 2>/dev/null | tail -n 1 | tr -s '\n ' ' ' | cut -c1-"$PROMPT_PREVIEW_LENGTH"
}

# Prints a block describing a session: process data, title, last activity, first and last prompt.
# $1: session PID, $2: own session PID (may be empty)
describe_session() {
    local pid=$1 own_pid=$2 descendants marker="" transcript last_activity=""
    descendants=$(list_descendant_pids "$pid" | tr '\n' ' ')
    [ "$pid" = "$own_pid" ] && marker="  (this session, skipped)"
    transcript=$(find_transcript_file "$(read_session_registry_field "$pid" sessionId)")
    [ -n "$transcript" ] && last_activity=$(date -r "$transcript" '+%a %H:%M')
    printf 'PID %s%s\n' "$pid" "$marker"
    printf '  title:         %s (%s)\n' "$(read_session_registry_field "$pid" name)" "$(read_session_registry_field "$pid" status)"
    printf '  started:       %s (age %s), last activity %s\n' \
        "$(ps -o lstart= -p "$pid")" "$(ps -o etime= -p "$pid" | tr -d ' ')" "${last_activity:-unknown}"
    # PID lists split on purpose.
    # shellcheck disable=SC2086
    printf '  resources:     %s MB, CPU %s, mcp: %s\n' \
        "$(sum_memory_mb "$pid" $descendants)" "$(ps -o time= -p "$pid" | tr -d ' ')" "$(list_mcp_names $descendants)"
    printf '  folder:        %s\n' "$(readlink "/proc/$pid/cwd" 2>/dev/null)"
    if [ -n "$transcript" ]; then
        printf '  first prompt:  %s\n' "$(extract_first_prompt "$transcript")"
        printf '  last prompt:   %s\n' "$(extract_last_prompt "$transcript")"
    fi
    echo
}

# Prints a description block for every session.
# $1: own session PID (may be empty)
print_sessions() {
    local pid
    for pid in $(list_session_pids); do
        describe_session "$pid" "$1"
    done
}

# Ends a session gently and then any of its child processes that are still running.
# $1: session PID
end_session() {
    local pid=$1 descendants remaining waited=0
    descendants=$(list_descendant_pids "$pid" | tr '\n' ' ')
    kill -TERM "$pid" 2>/dev/null || {
        echo "$pid: could not be ended (already gone or not yours)"
        return
    }
    while kill -0 "$pid" 2>/dev/null && [ "$waited" -lt "$GRACE_SECONDS" ]; do
        sleep 1
        waited=$((waited + 1))
    done
    # shellcheck disable=SC2086
    [ -n "$descendants" ] && kill -TERM $descendants 2>/dev/null
    sleep 1
    remaining=$(ps -o pid= -p "$(echo "$pid $descendants" | tr -s ' ' ',' | sed 's/,$//')" 2>/dev/null | tr -s ' \n' ' ')
    if [ -z "${remaining// /}" ]; then
        echo "$pid: ended, including its child processes"
    else
        echo "$pid: still running after SIGTERM:$remaining (end manually with: kill -9$remaining)"
    fi
}

# Returns success if the PID belongs to a running Claude session.
# $1: PID
is_session_pid() {
    list_session_pids | grep -qx "$1"
}

main() {
    local own_pid pid answer
    own_pid=$(find_own_session_pid)

    if [ "${1:-}" = "--list" ]; then
        print_sessions "$own_pid"
        return
    fi

    if [ "$#" -gt 0 ]; then
        for pid in "$@"; do
            if [ "$pid" = "$own_pid" ]; then
                echo "$pid: this session, skipped"
            elif ! is_session_pid "$pid"; then
                echo "$pid: not a running Claude session, skipped"
            else
                end_session "$pid"
            fi
        done
        return
    fi

    if [ ! -t 0 ]; then
        echo "No terminal for questions. Use --list, then pass the PIDs to end." >&2
        return 1
    fi

    print_sessions "$own_pid"
    for pid in $(list_session_pids); do
        [ "$pid" = "$own_pid" ] && continue
        read -r -p "End session $pid (started $(ps -o lstart= -p "$pid"))? [y/N] " answer
        [ "$answer" = "y" ] && end_session "$pid"
    done
}

main "$@"
