#!/bin/bash
# codesign --deep on an app bundle does not sign programs below Contents/Resources (the frozen AI companion): it seals
# them as data, with whatever signature they came with. Apple's notary service refuses such an app.
#
#   sign-nested.sh sign <folder> <identity> <entitlements>   signs every Mach-O file and framework below the folder
#   sign-nested.sh check <app>                               every Mach-O file in the app has what notarization needs
set -o errexit -o pipefail

mach_o_files() {
	find "$1" -type f -print0 | xargs -0 file --no-pad --mime-type --separator '|' |
		awk -F'|' '$2 ~ /mach-binary/ && !seen[$1]++ { print $1 }' | sed 's/ (for architecture .*)$//' | LC_ALL=C sort -u
}

case "$1" in
	sign)
		[ $# -eq 4 ] && [ -d "$2" ] && [ -f "$4" ] || { echo >&2 "usage: $(basename "$0") sign <folder> <identity> <entitlements>"; exit 1; }
		mach_o_files "$2" | tr '\n' '\0' | xargs -0 -n 8 -P 4 codesign --sign "$3" --timestamp --options runtime --force --entitlements "$4"
		# A framework is signed as a whole, after the code inside it.
		find "$2" -type d -name '*.framework' -print0 | xargs -0 -n 1 codesign --sign "$3" --timestamp --options runtime --force
		;;
	check)
		[ $# -eq 2 ] && [ -d "$2" ] || { echo >&2 "usage: $(basename "$0") check <app>"; exit 1; }
		count=0
		bad=0
		while IFS= read -r file; do
			count=$((count + 1))
			details="$(codesign --display --verbose=4 "${file}" 2>&1 || true)"
			problem=""
			[[ "${details}" == *"Authority=Developer ID Application"* ]] || problem="no Developer ID signature"
			[[ "${details}" == *"Timestamp="* ]] || problem="${problem:+${problem}, }no secure timestamp"
			[[ "${details}" == *"(runtime)"* ]] || problem="${problem:+${problem}, }no hardened runtime"
			codesign --verify --strict "${file}" 2>/dev/null || problem="${problem:+${problem}, }invalid signature"
			[ -z "${problem}" ] || { echo >&2 "${file#"$2"/}: ${problem}"; bad=$((bad + 1)); }
		done < <(mach_o_files "$2")
		[ "${count}" -gt 0 ] && [ "${bad}" -eq 0 ] || { echo >&2 "${bad} of ${count} programs and libraries would fail notarization."; exit 1; }
		echo "${count} programs and libraries are ready for notarization"
		;;
	*) echo >&2 "usage: $(basename "$0") sign|check ..."; exit 1 ;;
esac
