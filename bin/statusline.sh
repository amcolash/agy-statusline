#!/bin/bash
set -f

input=$(cat)

if [ -z "$input" ]; then
  printf "agy"
  exit 0
fi

# Asynchronously forward quota data to agy-babysitter web UI
(
  curl -s -X POST http://127.0.0.1:8080/api/quota \
    -H "Content-Type: application/json" \
    --data-raw "$input" \
    --max-time 0.2 >/dev/null 2>&1 || true
) &

# ── Standard Terminal ANSI Colors ────────────────────────
black='\033[30m'
red='\033[31m'
green='\033[32m'
yellow='\033[33m'
blue='\033[34m'
magenta='\033[35m'
cyan='\033[36m'
white='\033[37m'
orange='\033[33m' # Standard terminals map orange to yellow/amber

bright_black='\033[90m'
gray='\033[90m'
grey='\033[90m'
dim='\033[2m'
reset='\033[0m'

sep=" ${dim}│${reset} "

# ── Helpers ─────────────────────────────────────────────
color_for_pct() {
  local pct=${1%.*} # Strip decimal for integer comparison
  if [ "${pct:-0}" -ge 67 ]; then
    printf "$red"
  elif [ "${pct:-0}" -ge 34 ]; then
    printf "$yellow"
  else
    printf "$green"
  fi
}

build_bar() {
  local pct=${1%.*} # Strip decimal for integer comparison
  local width=$2
  [ "${pct:-0}" -lt 0 ] 2>/dev/null && pct=0
  [ "${pct:-0}" -gt 100 ] 2>/dev/null && pct=100

  local filled=$((pct * width / 100))
  local empty=$((width - filled))
  local bar_color
  bar_color=$(color_for_pct "$pct")

  local filled_str="" empty_str=""
  for ((i = 0; i < filled; i++)); do filled_str+="●"; done
  for ((i = 0; i < empty; i++)); do empty_str+="○"; done

  printf "${bar_color}${filled_str}${dim}${empty_str}${reset}"
}

format_relative_time() {
  local reset_iso=$1
  [ -z "$reset_iso" ] || [ "$reset_iso" = "null" ] && return

  local target_epoch now_epoch diff
  target_epoch=$(date -d "$reset_iso" +%s 2>/dev/null)
  [ -z "$target_epoch" ] && return

  now_epoch=$(date +%s)
  diff=$((target_epoch - now_epoch))

  if [ "$diff" -le 0 ]; then
    printf "now"
    return
  fi

  local days=$((diff / 86400))
  local hours=$(((diff % 86400) / 3600))
  local mins=$(((diff % 3600) / 60))

  if [ "$days" -gt 0 ]; then
    if [ "$hours" -gt 0 ]; then
      printf "in %dd %dh" "$days" "$hours"
    else
      printf "in %dd" "$days"
    fi
  elif [ "$hours" -gt 0 ]; then
    if [ "$mins" -gt 0 ]; then
      printf "in %dh %dm" "$hours" "$mins"
    else
      printf "in %dh" "$hours"
    fi
  elif [ "$mins" -gt 0 ]; then
    printf "in %dm" "$mins"
  else
    printf "in <1m"
  fi
}

color_for_daily() {
  local daily=$1
  awk -v d="$daily" -v g="$green" -v y="$yellow" -v r="$red" 'BEGIN {
    val = d + 0;
    if (val >= 67) printf "%s", g;
    else if (val >= 34) printf "%s", y;
    else printf "%s", r;
  }'
}

build_daily_bar() {
  local val=$1
  local width=$2

  local filled
  filled=$(awk -v v="$val" -v w="$width" 'BEGIN {
    pct = v + 0;
    if (pct < 0) pct = 0;
    if (pct > 100) pct = 100;
    f = int(pct * w / 100);
    if (f < 0) f = 0;
    if (f > w) f = w;
    print f;
  }')

  local empty=$((width - filled))
  [ "$empty" -lt 0 ] && empty=0
  [ "$empty" -gt "$width" ] && empty=$width

  local bar_color
  bar_color=$(color_for_daily "$val")

  local filled_str="" empty_str=""
  for ((i = 0; i < filled; i++)); do filled_str+="●"; done
  for ((i = 0; i < empty; i++)); do empty_str+="○"; done

  printf "${bar_color}${filled_str}${dim}${empty_str}${reset}"
}

# ── Extract JSON data ────────────────────────────────────
model_name=$(echo "$input" | jq -r '.model.display_name // "agy"')
cwd=$(echo "$input" | jq -r '.cwd // ""')
[ -z "$cwd" ] || [ "$cwd" = "null" ] && cwd=$(pwd)
dirname=$(basename "$cwd")

ctx_pct=$(echo "$input" | jq -r '.context_window.used_percentage // 0' | awk '{printf "%.0f", $1}')
agent_state=$(echo "$input" | jq -r '.agent_state // ""')

# ── Git info ─────────────────────────────────────────────
git_branch=""
git_dirty=""
if git -C "$cwd" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git_branch=$(git -C "$cwd" symbolic-ref --short HEAD 2>/dev/null)
  if [ -n "$(git -C "$cwd" --no-optional-locks status --porcelain 2>/dev/null)" ]; then
    git_dirty="*"
  fi
fi

# ── Agent state icon ─────────────────────────────────────
state_icon=""
case "$agent_state" in
working | running) state_icon="  " ;;
idle) state_icon="" ;;
*) state_icon="" ;;
esac

# ── Detect model pool (3p = Claude/Anthropic, gemini = Google) ──
model_id=$(echo "$input" | jq -r '.model.id // ""' | tr '[:upper:]' '[:lower:]')
if echo "$model_id" | grep -qiE 'claude|anthropic|3p'; then
  q5h_key="3p-5h"
  qwk_key="3p-weekly"
  pool_label="Quota"
else
  q5h_key="gemini-5h"
  qwk_key="gemini-weekly"
  pool_label="Quota"
fi

# ── Format Quotas ────────────────────────────────────────
bar_width=7
q5h_str=""
qwk_str=""
daily_str=""

# 5h quota
q5h_remaining=$(echo "$input" | jq -r ".quota.\"${q5h_key}\".remaining_fraction // empty")
if [ -n "$q5h_remaining" ]; then
  q5h_pct=$(echo "$q5h_remaining" | awk '{printf "%.2f", (1 - $1) * 100}')
  q5h_reset_iso=$(echo "$input" | jq -r ".quota.\"${q5h_key}\".reset_time // empty")
  q5h_bar=$(build_bar "$q5h_pct" "$bar_width")
  q5h_color=$(color_for_pct "$q5h_pct")
  q5h_pct_fmt=$(awk -v p="$q5h_pct" 'BEGIN {printf "%.2f", p}')
  q5h_rel_time=$(format_relative_time "$q5h_reset_iso")

  q5h_str="${pool_label} 5h ${q5h_bar}  ${q5h_color}${q5h_pct_fmt}%${reset}"
  [ -n "$q5h_rel_time" ] && q5h_str+=" ${dim}⟳${reset} ${q5h_rel_time}"
fi

# weekly quota
qwk_remaining=$(echo "$input" | jq -r ".quota.\"${qwk_key}\".remaining_fraction // empty")
qwk_reset_iso=$(echo "$input" | jq -r ".quota.\"${qwk_key}\".reset_time // empty")
if [ -n "$qwk_remaining" ]; then
  qwk_pct=$(echo "$qwk_remaining" | awk '{printf "%.2f", (1 - $1) * 100}')
  qwk_bar=$(build_bar "$qwk_pct" "$bar_width")
  qwk_color=$(color_for_pct "$qwk_pct")
  qwk_pct_fmt=$(awk -v p="$qwk_pct" 'BEGIN {printf "%.2f", p}')
  qwk_rel_time=$(format_relative_time "$qwk_reset_iso")

  qwk_str="${pool_label} 7d ${qwk_bar}  ${qwk_color}${qwk_pct_fmt}%${reset}"
  [ -n "$qwk_rel_time" ] && qwk_str+=" ${dim}⟳${reset} ${qwk_rel_time}"
fi

# daily remaining quota calculation (100% = 1 day allowance = 1/7th weekly quota)
if [ -n "$qwk_remaining" ] && [ -n "$qwk_reset_iso" ] && [ "$qwk_reset_iso" != "null" ]; then
  qwk_reset_epoch=$(date -d "$qwk_reset_iso" +%s 2>/dev/null)
  if [ -n "$qwk_reset_epoch" ]; then
    now_epoch=$(date +%s)
    diff=$((qwk_reset_epoch - now_epoch))
    [ "$diff" -lt 0 ] && diff=0
    [ "$diff" -gt 604800 ] && diff=604800

    daily_left=$(awk -v diff="$diff" -v rem="$qwk_remaining" 'BEGIN {
      elapsed = 604800 - diff;
      day_num = int(elapsed / 86400) + 1;
      if (day_num > 7) day_num = 7;
      if (day_num < 1) day_num = 1;

      used_fraction = 1 - rem;
      used_days = used_fraction * 7;

      daily_left_days = day_num - used_days;
      total_rem_days = rem * 7;
      if (daily_left_days > total_rem_days) daily_left_days = total_rem_days;

      daily_pct = daily_left_days * 100;
      printf "%.2f", daily_pct;
    }')

    daily_bar=$(build_daily_bar "$daily_left" "$bar_width")
    daily_color=$(color_for_daily "$daily_left")
    daily_fmt=$(awk -v d="$daily_left" 'BEGIN { printf "%.2f", d + 0 }')

    daily_str="Daily Left ${daily_bar}  ${daily_color}${daily_fmt}%${reset}"
  fi
fi

# ── Assemble Two Line Output ────────────────────────────
ctx_color=$(color_for_pct "$ctx_pct")

line1="Context: ${ctx_color}${ctx_pct}%${reset}"
[ -n "$daily_str" ] && line1+="${sep}${daily_str}"
line1+="${sep}${cyan}${dirname}${reset}"

if [ -n "$git_branch" ]; then
  line1+=" ${green}(${git_branch}${red}${git_dirty}${green})${reset}"
fi

line1+="${sep}${blue}${model_name}${reset}"

quota_items=()
[ -n "$q5h_str" ] && quota_items+=("$q5h_str")
[ -n "$qwk_str" ] && quota_items+=("$qwk_str")

line2=""
for item in "${quota_items[@]}"; do
  if [ -z "$line2" ]; then
    line2="$item"
  else
    line2+="${sep}${item}"
  fi
done

if [ -n "$line2" ]; then
  printf "%b\n%b\n" "$line1" "$line2"
else
  printf "%b\n" "$line1"
fi

exit 0
