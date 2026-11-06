#!/usr/bin/env python3
import json
import os
import subprocess
import sys
from datetime import datetime, timezone, timedelta

# ── Standard Terminal ANSI Colors ────────────────────────
RED = '\033[31m'
GREEN = '\033[32m'
YELLOW = '\033[33m'
BLUE = '\033[34m'
CYAN = '\033[36m'
DIM = '\033[2m'
RESET = '\033[0m'
SEP = f" {DIM}│{RESET} "


def color_for_pct(pct):
    p = int(pct)
    if p >= 67:
        return RED
    elif p >= 34:
        return YELLOW
    else:
        return GREEN


def color_for_daily(daily, today_allowance=1.0):
    try:
        d = float(daily)
        if today_allowance and today_allowance > 0:
            rel = (d / (today_allowance * 100.0)) * 100.0
        else:
            rel = d
        if rel >= 67.0:
            return GREEN
        elif rel >= 34.0:
            return YELLOW
        else:
            return RED
    except Exception:
        return RED


def build_bar(pct, width=7):
    p = max(0, min(100, int(pct)))
    filled = int(p * width / 100)
    empty = width - filled
    bar_color = color_for_pct(pct)
    return f"{bar_color}{'●' * filled}{DIM}{'○' * empty}{RESET}"


def build_daily_bar(val, width=7, today_allowance=1.0):
    p = max(0, min(100, float(val)))
    filled = round(p * width / 100)
    empty = width - filled
    bar_color = color_for_daily(val, today_allowance)
    return f"{bar_color}{'●' * filled}{DIM}{'○' * empty}{RESET}"


def format_relative_time(reset_iso):
    if not reset_iso or reset_iso == "null":
        return ""
    try:
        dt = datetime.fromisoformat(reset_iso.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        diff = int((dt - now).total_seconds())
        if diff <= 0:
            return "now"

        days = diff // 86400
        hours = (diff % 86400) // 3600
        mins = (diff % 3600) // 60

        if days > 0:
            return f"in {days}d {hours}h" if hours > 0 else f"in {days}d"
        elif hours > 0:
            return f"in {hours}h {mins}m" if mins > 0 else f"in {hours}h"
        elif mins > 0:
            return f"in {mins}m"
        else:
            return "in <1m"
    except Exception:
        return ""


def get_git_info(cwd):
    try:
        p = subprocess.run(
            ["git", "-C", cwd, "symbolic-ref", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=1,
        )
        if p.returncode != 0:
            return "", ""
        branch = p.stdout.strip()
        status_p = subprocess.run(
            ["git", "-C", cwd, "--no-optional-locks", "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=1,
        )
        dirty = "*" if status_p.stdout.strip() else ""
        return branch, dirty
    except Exception:
        return "", ""


def resolve_quota_keys(model_id, model_name, quotas):
    """Detects model pool and matches the corresponding 5h and weekly quota buckets."""
    target = f"{model_id} {model_name}".lower()

    # 1. Gemini Argon / Reasoning models (e.g. Gemini 4 Argon)
    if "argon" in target:
        qwk_key = next((k for k in quotas if "argon" in k and "weekly" in k), "gemini-argon-wtu-weekly")
        q5h_key = next((k for k in quotas if "argon" in k and "5h" in k), None)
        return "gemini-argon", q5h_key, qwk_key

    # 2. Third-party models (Claude, Anthropic, GPT-OSS, etc.)
    if any(x in target for x in ("claude", "anthropic", "gpt", "oss", "3p")):
        qwk_key = next((k for k in quotas if "3p" in k and "weekly" in k), "3p-weekly")
        q5h_key = next((k for k in quotas if "3p" in k and "5h" in k), "3p-5h")
        return "3p", q5h_key, qwk_key

    # 3. Default: Gemini Flash models (Gemini 3.8 Flash, 3.7 Flash, etc.)
    qwk_key = next((k for k in quotas if "gemini" in k and "weekly" in k and "argon" not in k), "gemini-weekly")
    q5h_key = next((k for k in quotas if "gemini" in k and "5h" in k and "argon" not in k), "gemini-5h")
    return "gemini-flash", q5h_key, qwk_key


def main():
    input_str = sys.stdin.read()
    if not input_str.strip():
        sys.stdout.write("agy")
        return

    try:
        data = json.loads(input_str)
    except Exception:
        sys.stdout.write("agy")
        return

    # ── Extract JSON data ────────────────────────────────────
    model_info = data.get("model") or {}
    model_name = model_info.get("display_name", "agy")
    model_id = str(model_info.get("id", "")).lower()

    cwd = data.get("cwd") or os.getcwd()
    dirname = os.path.basename(cwd)

    ctx_used_raw = data.get("context_window", {}).get("used_percentage")
    ctx_pct = round(ctx_used_raw or 0)
    git_branch, git_dirty = get_git_info(cwd)

    # ── Detect model pool & quota keys ────────────────────────
    quotas = data.get("quota") or {}
    pool_id, q5h_key, qwk_key = resolve_quota_keys(model_id, model_name, quotas)
    pool_label = "Quota"

    q5h = quotas.get(q5h_key) or {} if q5h_key else {}
    qwk = quotas.get(qwk_key) or {} if qwk_key else {}

    bar_width = 7
    q5h_obj = None
    qwk_obj = None
    daily_obj = None

    # 5h quota
    q5h_str = ""
    if "remaining_fraction" in q5h and q5h["remaining_fraction"] is not None:
        q5h_rem = float(q5h["remaining_fraction"])
        q5h_pct = (1.0 - q5h_rem) * 100.0
        q5h_bar = build_bar(q5h_pct, bar_width)
        q5h_color = color_for_pct(q5h_pct)
        q5h_rel = format_relative_time(q5h.get("reset_time"))
        q5h_str = f"{pool_label} 5h {q5h_bar}  {q5h_color}{q5h_pct:.2f}%{RESET}"
        if q5h_rel:
            q5h_str += f" {DIM}⟳{RESET} {q5h_rel}"
        q5h_obj = {
            "usedPercentage": round(max(0.0, min(100.0, q5h_pct)), 2),
            "remainingFraction": q5h_rem,
            "resetTime": q5h.get("reset_time") or None,
            "resetRelative": q5h_rel,
        }

    # weekly quota
    qwk_str = ""
    if "remaining_fraction" in qwk and qwk["remaining_fraction"] is not None:
        qwk_rem = float(qwk["remaining_fraction"])
        qwk_pct = (1.0 - qwk_rem) * 100.0
        qwk_bar = build_bar(qwk_pct, bar_width)
        qwk_color = color_for_pct(qwk_pct)
        qwk_rel = format_relative_time(qwk.get("reset_time"))
        qwk_str = f"{pool_label} 7d {qwk_bar}  {qwk_color}{qwk_pct:.2f}%{RESET}"
        if qwk_rel:
            qwk_str += f" {DIM}⟳{RESET} {qwk_rel}"
        qwk_obj = {
            "usedPercentage": round(max(0.0, min(100.0, qwk_pct)), 2),
            "remainingFraction": qwk_rem,
            "resetTime": qwk.get("reset_time") or None,
            "resetRelative": qwk_rel,
        }

    # daily remaining quota calculation (100% = 1 day allowance = 1/7th weekly quota)
    # anchored to local human calendar days, accounting for partial days when the cycle resets
    daily_str = ""
    qwk_reset_iso = qwk.get("reset_time")
    if (
        "remaining_fraction" in qwk
        and qwk["remaining_fraction"] is not None
        and qwk_reset_iso
        and qwk_reset_iso != "null"
    ):
        try:
            reset_dt = datetime.fromisoformat(qwk_reset_iso.replace("Z", "+00:00"))
            start_dt = reset_dt - timedelta(days=7)
            now_dt = datetime.now(timezone.utc)

            start_local = start_dt.astimezone()
            reset_local = reset_dt.astimezone()
            now_local = now_dt.astimezone()

            start_date = start_local.date()
            reset_date = reset_local.date()
            now_date = now_local.date()

            # If reset happens at exactly midnight local time, there are 7 full calendar days
            if reset_local.time().hour == 0 and reset_local.time().minute == 0 and reset_local.time().second == 0:
                day_num = (now_date - start_date).days + 1
                day_num = max(1, min(7, day_num))
                today_allowance = 1.0
                accum_budget = float(day_num)
            else:
                # Cycle spans across local calendar dates with partial days at the start and end:
                # 1) Start date: from start_local until midnight (e.g. Friday evening ~7h = 7/24)
                start_midnight = datetime.combine(
                    start_date + timedelta(days=1), datetime.min.time(), tzinfo=start_local.tzinfo
                )
                day_0_allowance = (start_midnight - start_local).total_seconds() / 86400.0

                # 2) Reset date: from midnight until reset_local (e.g. Friday morning/afternoon ~17h = 17/24)
                reset_midnight = datetime.combine(
                    reset_date, datetime.min.time(), tzinfo=reset_local.tzinfo
                )
                day_last_allowance = (reset_local - reset_midnight).total_seconds() / 86400.0

                if now_local >= reset_local:
                    today_allowance = day_last_allowance
                    accum_budget = 7.0
                elif now_date == reset_date:
                    today_allowance = day_last_allowance
                    accum_budget = 7.0
                elif now_date <= start_date:
                    today_allowance = day_0_allowance
                    accum_budget = day_0_allowance
                else:
                    # Intermediate full calendar days (e.g. Sat, Sun, Mon, Tue, Wed, Thu)
                    full_days_passed = (now_date - start_date).days
                    today_allowance = 1.0
                    accum_budget = min(7.0, day_0_allowance + full_days_passed * 1.0)

            qwk_rem = float(qwk["remaining_fraction"])
            used_fraction = 1.0 - qwk_rem
            used_days = used_fraction * 7.0

            daily_left_days = accum_budget - used_days
            total_rem_days = qwk_rem * 7.0
            if daily_left_days > total_rem_days:
                daily_left_days = total_rem_days

            daily_pct = daily_left_days * 100.0
            daily_bar = build_daily_bar(daily_pct, bar_width, today_allowance)
            daily_color = color_for_daily(daily_pct, today_allowance)
            daily_str = f"Daily Left {daily_bar}  {daily_color}{daily_pct:.2f}%{RESET}"
            daily_obj = {
                "percentage": round(daily_pct, 2),
                "remainingDays": round(daily_left_days, 2),
                "todayAllowance": round(today_allowance, 4),
            }
        except Exception:
            pass

    # Asynchronously forward computed quota data to agy-babysitter web UI
    try:
        forward_payload = json.dumps(
            {
                "model": model_name,
                "modelId": model_info.get("id", ""),
                "pool": pool_id,
                "contextWindowUsed": ctx_used_raw,
                "dailyLeft": daily_obj,
                "quota7d": qwk_obj,
                "quota5h": q5h_obj,
            }
        )
        subprocess.Popen(
            [
                "curl",
                "-s",
                "-X",
                "POST",
                "http://127.0.0.1:8080/api/quota",
                "-H",
                "Content-Type: application/json",
                "--data-raw",
                forward_payload,
                "--max-time",
                "0.2",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass

    # ── Assemble Two Line Output ────────────────────────────
    ctx_color = color_for_pct(ctx_pct)
    line1 = f"Context: {ctx_color}{ctx_pct}%{RESET}"
    if daily_str:
        line1 += f"{SEP}{daily_str}"
    line1 += f"{SEP}{CYAN}{dirname}{RESET}"
    if git_branch:
        line1 += f" {GREEN}({git_branch}{RED}{git_dirty}{GREEN}){RESET}"
    line1 += f"{SEP}{BLUE}{model_name}{RESET}"

    quota_items = []
    if q5h_str:
        quota_items.append(q5h_str)
    if qwk_str:
        quota_items.append(qwk_str)

    line2 = SEP.join(quota_items)
    if line2:
        print(f"{line1}\n{line2}")
    else:
        print(line1)


if __name__ == "__main__":
    main()
