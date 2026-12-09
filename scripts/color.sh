#!/bin/sh
# Terminal colors by role, sourced by the shell scripts; the caller sets color_sh to this
# file's path. The roles come from the table in ../skills/ux/colors.md (Terminal column).
# Plain when the output isn't a terminal, NO_COLOR is set, TERM is dumb or the roles file
# is missing. paint ROLE TEXT [FD]: prints TEXT in the role's color; FD 1 (default) or 2.
# ROLE may also be attribute and color names, e.g. "bold". Its variables all start with color_.

color_on() {
    [ -t "$1" ] && [ -z "${NO_COLOR:-}" ] && [ "${TERM:-}" != dumb ]
}
if color_on 1; then color_1=1; else color_1=; fi
if color_on 2; then color_2=1; else color_2=; fi

# Attribute and color names to SGR codes, e.g. "bold cyan" -> "1;36".
color_codes() {
    color_acc=
    for color_word in "$@"; do
        case $color_word in
            bold) color_n=1 ;;
            red) color_n=31 ;;
            green) color_n=32 ;;
            yellow) color_n=33 ;;
            blue) color_n=34 ;;
            magenta) color_n=35 ;;
            cyan) color_n=36 ;;
            *) continue ;;
        esac
        color_acc=${color_acc:+$color_acc;}$color_n
    done
    printf '%s' "$color_acc"
}

# Roles whose Terminal column in the roles table names a color, as "role=code" lines.
color_roles="$(dirname -- "${color_sh:-.}")/../skills/ux/colors.md"
color_table='
'
if [ -f "$color_roles" ]; then
    color_rows=$(awk -F'|' '
        function trim(s) { gsub(/^ +| +$/, "", s); return s }
        NF == 8 { print trim($2), trim($7) }' "$color_roles")
    while read -r color_role color_name; do
        color_code=$(color_codes "$color_name")
        if [ -n "$color_code" ]; then
            color_table="$color_table$color_role=$color_code
"
        fi
    done <<EOF_ROWS
$color_rows
EOF_ROWS
else
    color_1=''
    color_2=''
fi

paint() {
    case ${3:-1} in
        2) color_active=$color_2 ;;
        *) color_active=$color_1 ;;
    esac
    color_c=
    if [ -n "$color_active" ]; then
        case $color_table in
            *"
$1="*)
                color_c=${color_table#*"
$1="}
                color_c=${color_c%%"
"*}
                ;;
            *)
                # shellcheck disable=SC2086 # names are separate words
                color_c=$(color_codes $1)
                ;;
        esac
    fi
    if [ -z "$color_c" ]; then
        printf '%s' "$2"
    else
        printf '\033[%sm%s\033[0m' "$color_c" "$2"
    fi
}
