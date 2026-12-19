#!/usr/bin/env python3
import csv
import io
import os
import re
import shutil
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

WEEKDAYS = ["monday", "tuesday", "wednesday",
            "thursday", "friday", "saturday", "sunday"]
DATE_FORMAT = "%Y%m%d"
ISO_DATE_FORMAT = "%Y-%m-%d"

# Patterns for parsing GTFS trip_short_name into (train_type, train_number)
PARENS_SHORT_NAME_RE = re.compile(
    r"^\s*([A-Za-z0-9]+)\s*\(\s*([A-Za-z]+)\s+(\S+)\s*\)\s*$")
SPACE_SHORT_NAME_RE = re.compile(r"^\s*([A-Za-z]+)\s+(\S+)\s*$")
COMPACT_SHORT_NAME_RE = re.compile(r"^\s*([A-Za-z]+)(\d+)\s*$")


def parse_date(d_str: str) -> datetime:
    return datetime.strptime(d_str.strip(), DATE_FORMAT)


def format_date(dt: datetime) -> str:
    return dt.strftime(DATE_FORMAT)


def parse_departure_date(d_str: str) -> datetime:
    cleaned = d_str.strip()
    for fmt in (ISO_DATE_FORMAT, DATE_FORMAT):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    raise ValueError(f"Unrecognized departure_date format: '{d_str}'")


def parse_trip_short_name(short_name: str) -> List[Tuple[str, str]]:
    """
    Parses trip_short_name into candidate (train_type, train_number) pairs.
    Handles formats like 'IC 1', 'S 1', 'IC1', and 'E (HL 8192)'.
    """
    m = PARENS_SHORT_NAME_RE.match(short_name)
    if m:
        outer_type, inner_type, num = m.groups()
        return [(inner_type.upper(), num), (outer_type.upper(), num)]

    m = SPACE_SHORT_NAME_RE.match(short_name)
    if m:
        t_type, num = m.groups()
        return [(t_type.upper(), num)]

    m = COMPACT_SHORT_NAME_RE.match(short_name)
    if m:
        t_type, num = m.groups()
        return [(t_type.upper(), num)]

    return []


def reconstruct_active_dates(calendar_csv_file, calendar_dates_csv_file):
    """
    Reconstructs the full set of operating dates for every service_id
    from calendar.txt and calendar_dates.txt.
    """
    active_dates_by_service = defaultdict(set)
    existing_services = {}

    # 1. Process calendar.txt
    if calendar_csv_file is not None:
        reader = csv.DictReader(calendar_csv_file)
        for row in reader:
            service_id = row["service_id"].strip()
            existing_services[service_id] = row
            start_dt = parse_date(row["start_date"])
            end_dt = parse_date(row["end_date"])

            active_weekdays = {i for i, day in enumerate(
                WEEKDAYS) if row.get(day, "0").strip() == "1"}

            cur = start_dt
            while cur <= end_dt:
                if cur.weekday() in active_weekdays:
                    active_dates_by_service[service_id].add(cur)
                cur += timedelta(days=1)

    # 2. Process calendar_dates.txt
    if calendar_dates_csv_file is not None:
        reader = csv.DictReader(calendar_dates_csv_file)
        for row in reader:
            service_id = row["service_id"].strip()
            dt = parse_date(row["date"])
            exception_type = row["exception_type"].strip()

            if exception_type == "1":
                active_dates_by_service[service_id].add(dt)
            elif exception_type == "2":
                active_dates_by_service[service_id].discard(dt)

    return active_dates_by_service, existing_services


def choose_service_id_for_date(
    dt: datetime,
    candidate_service_ids: List[str],
    orig_dates_by_service: Dict[str, Set[datetime]],
    trains_by_service: Dict[str, Set[Tuple[str, str]]],
) -> str:
    """
    Picks the best service_id for adding a missing departure date to a train:
    prefers non-shared services, matching weekday, and closest original active date.
    """
    def score(sid: str):
        is_shared = len(trains_by_service.get(sid, set())) > 1
        orig = orig_dates_by_service.get(sid, set())
        same_weekday = any(d.weekday() == dt.weekday() for d in orig)
        min_day_diff = min(abs((d - dt).days)
                           for d in orig) if orig else float("inf")
        return (is_shared, not same_weekday, min_day_diff, sid)

    return min(candidate_service_ids, key=score)


def validate_and_enforce_departures(
    active_dates_by_service: Dict[str, Set[datetime]],
    existing_services: Dict[str, dict],
    trips_csv_file,
    departures_path: str,
):
    """
    Validates GTFS operating dates against departure_dates.csv, prints warnings
    for any mismatches, and enforces departure_dates.csv active dates onto
    active_dates_by_service so they are reflected in calendar.txt / calendar_dates.txt.
    """
    csv_dates_by_train: Dict[Tuple[str, str], Set[datetime]] = defaultdict(set)
    with open(departures_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            date_str = (row.get("departure_date") or "").strip()
            train_num = (row.get("train_number") or "").strip()
            train_type = (row.get("train_type") or "").strip().upper()
            if not (date_str and train_num and train_type):
                continue
            dt = parse_departure_date(date_str)
            csv_dates_by_train[(train_type, train_num)].add(dt)

    gtfs_dates_by_train: Dict[Tuple[str, str],
                              Set[datetime]] = defaultdict(set)
    services_by_train: Dict[Tuple[str, str], Set[str]] = defaultdict(set)
    trains_by_service: Dict[str, Set[Tuple[str, str]]] = defaultdict(set)
    unparseable_short_names: Set[str] = set()

    # Snapshot original active dates before enforcement
    orig_dates_by_service: Dict[str, Set[datetime]] = {
        sid: set(dates) for sid, dates in active_dates_by_service.items()
    }

    reader = csv.DictReader(trips_csv_file)
    for row in reader:
        service_id = (row.get("service_id") or "").strip()
        short_name = (row.get("trip_short_name") or "").strip()
        trip_dates = orig_dates_by_service.get(service_id, set())

        if not short_name:
            continue

        candidates = parse_trip_short_name(short_name)
        if not candidates:
            if trip_dates:
                unparseable_short_names.add(short_name)
            continue

        # Prefer a candidate key that exists in departure_dates.csv if available
        matched_key = next(
            (c for c in candidates if c in csv_dates_by_train), candidates[0])
        gtfs_dates_by_train[matched_key].update(trip_dates)
        services_by_train[matched_key].add(service_id)
        trains_by_service[service_id].add(matched_key)

    for short_name in sorted(unparseable_short_names):
        print(
            f"WARNING: Could not parse trip_short_name '{short_name}' in trips.txt.")

    all_trains = sorted(
        set(csv_dates_by_train.keys()) | set(
            gtfs_dates_by_train.keys()) | set(services_by_train.keys()),
        key=lambda k: (k[0], int(k[1]) if k[1].isdigit()
                       else float("inf"), k[1]),
    )

    # 1. Print mismatch warnings
    mismatch_count = 0
    for train_type, train_num in all_trains:
        csv_dates = csv_dates_by_train.get((train_type, train_num), set())
        gtfs_dates = gtfs_dates_by_train.get((train_type, train_num), set())

        missing_in_gtfs = sorted(csv_dates - gtfs_dates)
        extra_in_gtfs = sorted(gtfs_dates - csv_dates)

        if missing_in_gtfs:
            mismatch_count += 1
            dates_str = ", ".join(dt.strftime(ISO_DATE_FORMAT)
                                  for dt in missing_in_gtfs)
            if not services_by_train.get((train_type, train_num)):
                print(
                    f"WARNING: Train {train_type} {train_num} is listed in {departures_path} "
                    f"but has no trips in GTFS trips.txt; cannot enforce dates ({dates_str})"
                )
            elif not gtfs_dates:
                print(
                    f"WARNING: Train {train_type} {train_num} is listed in {departures_path} "
                    f"but has no active trips in GTFS (dates: {dates_str})"
                )
            else:
                print(
                    f"WARNING: Train {train_type} {train_num} is listed in {departures_path} "
                    f"but missing from GTFS on dates: {dates_str}"
                )

        if extra_in_gtfs:
            mismatch_count += 1
            dates_str = ", ".join(dt.strftime(ISO_DATE_FORMAT)
                                  for dt in extra_in_gtfs)
            if not csv_dates:
                print(
                    f"WARNING: Train {train_type} {train_num} is active in GTFS "
                    f"but completely missing from {departures_path} (dates: {dates_str})"
                )
            else:
                print(
                    f"WARNING: Train {train_type} {train_num} is active in GTFS "
                    f"on dates missing from {departures_path}: {dates_str}"
                )

    if mismatch_count == 0 and not unparseable_short_names:
        print(
            f"Departure validation passed: no mismatches found against {departures_path}.")

    # 2. Enforce active dates from departure_dates.csv onto active_dates_by_service
    # First, restrict existing dates for every service associated with parsed trains
    for sid, trains in sorted(trains_by_service.items()):
        if len(trains) == 1:
            train_key = next(iter(trains))
            allowed_dates = csv_dates_by_train.get(train_key, set())
            active_dates_by_service[sid] = set(
                active_dates_by_service.get(sid, set()) & allowed_dates)
        else:
            # Shared service_id across multiple trains: intersect allowed dates and warn on conflict
            allowed_sets = [csv_dates_by_train.get(t, set()) for t in trains]
            common_allowed = set.intersection(*allowed_sets)
            any_allowed = set.union(*allowed_sets)
            if common_allowed != any_allowed:
                trains_str = ", ".join(
                    f"{t[0]} {t[1]}" for t in sorted(trains))
                print(
                    f"WARNING: service_id '{sid}' is shared by multiple trains ({trains_str}) "
                    f"with differing dates in {departures_path}; keeping only dates common to all."
                )
            active_dates_by_service[sid] = set(
                active_dates_by_service.get(sid, set()) & common_allowed)

        # Preserve original date bounds if a calendar_dates-only service ends up with 0 active days
        if not active_dates_by_service[sid] and sid not in existing_services and orig_dates_by_service.get(sid):
            orig_dates = orig_dates_by_service[sid]
            existing_services[sid] = {
                "start_date": format_date(min(orig_dates)),
                "end_date": format_date(max(orig_dates)),
            }

    # Next, add any dates present in departure_dates.csv that are not yet covered by the train's services
    for train_key in all_trains:
        sids = sorted(services_by_train.get(train_key, set()))
        if not sids:
            continue

        csv_dates = csv_dates_by_train.get(train_key, set())
        current_dates = set()
        for sid in sids:
            current_dates.update(active_dates_by_service.get(sid, set()))

        for dt in sorted(csv_dates - current_dates):
            target_sid = choose_service_id_for_date(
                dt, sids, orig_dates_by_service, trains_by_service)
            active_dates_by_service[target_sid].add(dt)


def optimize_calendar(active_dates_by_service, existing_services):
    """
    Converts active dates into optimal weekday flags (calendar.txt)
    and minimized exceptions (calendar_dates.txt).
    """
    new_calendar_rows = []
    new_calendar_dates_rows = []

    for service_id, active_dates in active_dates_by_service.items():
        if not active_dates:
            # Service exists but has 0 active days; keep original date bounds if available
            orig = existing_services.get(service_id, {})
            start_date = orig.get("start_date", "19700101")
            end_date = orig.get("end_date", "19700101")
            cal_row = {day: "0" for day in WEEKDAYS}
            cal_row["service_id"] = service_id
            cal_row["start_date"] = start_date
            cal_row["end_date"] = end_date
            new_calendar_rows.append(cal_row)
            continue

        start_dt = min(active_dates)
        end_dt = max(active_dates)

        # Count total vs. active occurrences for each day of the week
        total_by_weekday = defaultdict(int)
        active_by_weekday = defaultdict(int)
        all_dates_by_weekday = defaultdict(list)

        cur = start_dt
        while cur <= end_dt:
            w = cur.weekday()
            total_by_weekday[w] += 1
            all_dates_by_weekday[w].append(cur)
            if cur in active_dates:
                active_by_weekday[w] += 1
            cur += timedelta(days=1)

        cal_row = {
            "service_id": service_id,
            "start_date": format_date(start_dt),
            "end_date": format_date(end_dt),
        }

        # Optimize weekday flags and exceptions
        for w, day_name in enumerate(WEEKDAYS):
            total_count = total_by_weekday[w]
            active_count = active_by_weekday[w]

            # If service runs on > 50% of the occurrences, flag=1 minimizes exceptions
            if total_count > 0 and active_count > (total_count / 2):
                cal_row[day_name] = "1"
                # Add exception_type=2 for dates it does NOT run
                for dt in all_dates_by_weekday[w]:
                    if dt not in active_dates:
                        new_calendar_dates_rows.append({
                            "service_id": service_id,
                            "date": format_date(dt),
                            "exception_type": "2"
                        })
            else:
                cal_row[day_name] = "0"
                # Add exception_type=1 for dates it DOES run
                for dt in all_dates_by_weekday[w]:
                    if dt in active_dates:
                        new_calendar_dates_rows.append({
                            "service_id": service_id,
                            "date": format_date(dt),
                            "exception_type": "1"
                        })

        new_calendar_rows.append(cal_row)

    # Sort outputs deterministically
    new_calendar_rows.sort(key=lambda r: r["service_id"])
    new_calendar_dates_rows.sort(key=lambda r: (r["service_id"], r["date"]))

    return new_calendar_rows, new_calendar_dates_rows


def process_gtfs(input_path: str, output_path: str, departures_path: Optional[str] = None):
    """
    Tidies GTFS calendar files from a directory or .zip archive,
    and optionally validates/enforces departures against a CSV file.
    """
    in_p = Path(input_path)
    out_p = Path(output_path)

    if in_p.is_file() and in_p.suffix.lower() == ".zip":
        with zipfile.ZipFile(in_p, "r") as zin:
            cal_file = io.TextIOWrapper(zin.open(
                "calendar.txt"), "utf-8-sig") if "calendar.txt" in zin.namelist() else None
            cal_dates_file = io.TextIOWrapper(zin.open(
                "calendar_dates.txt"), "utf-8-sig") if "calendar_dates.txt" in zin.namelist() else None

            active_dates, existing_services = reconstruct_active_dates(
                cal_file, cal_dates_file)

            if departures_path is not None:
                if "trips.txt" in zin.namelist():
                    with io.TextIOWrapper(zin.open("trips.txt"), "utf-8-sig") as trips_file:
                        validate_and_enforce_departures(
                            active_dates, existing_services, trips_file, departures_path)
                else:
                    print(
                        "WARNING: trips.txt not found in input GTFS archive; skipping departure validation and enforcement.")

            new_cal, new_cal_dates = optimize_calendar(
                active_dates, existing_services)

            # Write output zip preserving other GTFS files
            with zipfile.ZipFile(out_p, "w", compression=zipfile.ZIP_DEFLATED) as zout:
                for item in zin.infolist():
                    if item.filename not in ["calendar.txt", "calendar_dates.txt"]:
                        zout.writestr(item, zin.read(item.filename))

                # Write optimized calendar.txt
                cal_buf = io.StringIO()
                cal_fieldnames = ["service_id"] + \
                    WEEKDAYS + ["start_date", "end_date"]
                writer = csv.DictWriter(
                    cal_buf, fieldnames=cal_fieldnames, lineterminator="\n")
                writer.writeheader()
                writer.writerows(new_cal)
                zout.writestr("calendar.txt", cal_buf.getvalue())

                # Write optimized calendar_dates.txt (if there are exceptions)
                if new_cal_dates:
                    dates_buf = io.StringIO()
                    writer = csv.DictWriter(dates_buf, fieldnames=[
                                            "service_id", "date", "exception_type"], lineterminator="\n")
                    writer.writeheader()
                    writer.writerows(new_cal_dates)
                    zout.writestr("calendar_dates.txt", dates_buf.getvalue())

    elif in_p.is_dir():
        out_p.mkdir(parents=True, exist_ok=True)

        cal_path = in_p / "calendar.txt"
        dates_path = in_p / "calendar_dates.txt"

        cal_file = open(
            cal_path, "r", encoding="utf-8-sig") if cal_path.exists() else None
        dates_file = open(
            dates_path, "r", encoding="utf-8-sig") if dates_path.exists() else None

        active_dates, existing_services = reconstruct_active_dates(
            cal_file, dates_file)
        if cal_file:
            cal_file.close()
        if dates_file:
            dates_file.close()

        if departures_path is not None:
            trips_path = in_p / "trips.txt"
            if trips_path.exists():
                with open(trips_path, "r", encoding="utf-8-sig") as trips_file:
                    validate_and_enforce_departures(
                        active_dates, existing_services, trips_file, departures_path)
            else:
                print(
                    "WARNING: trips.txt not found in input GTFS directory; skipping departure validation and enforcement.")

        new_cal, new_cal_dates = optimize_calendar(
            active_dates, existing_services)

        # Copy over all other GTFS files
        for f in in_p.glob("*.txt"):
            if f.name not in ["calendar.txt", "calendar_dates.txt"]:
                shutil.copy(f, out_p / f.name)

        # Write new calendar.txt
        with open(out_p / "calendar.txt", "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=[
                                    "service_id"] + WEEKDAYS + ["start_date", "end_date"], lineterminator="\n")
            writer.writeheader()
            writer.writerows(new_cal)

        # Write new calendar_dates.txt
        if new_cal_dates:
            with open(out_p / "calendar_dates.txt", "w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(
                    f, fieldnames=["service_id", "date", "exception_type"], lineterminator="\n")
                writer.writeheader()
                writer.writerows(new_cal_dates)
        elif (out_p / "calendar_dates.txt").exists():
            (out_p / "calendar_dates.txt").unlink()

    print(f"Successfully processed GTFS dataset and saved to: {output_path}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Tidy and optimize GTFS calendar definitions.")
    parser.add_argument("--input", "-i", required=True,
                        help="Path to input GTFS .zip or directory")
    parser.add_argument("--output", "-o", required=True,
                        help="Path to output GTFS .zip or directory")
    parser.add_argument(
        "--departures",
        "-d",
        required=False,
        default=None,
        help="Path to departure_dates.csv to validate and enforce GTFS train departures",
    )
    args = parser.parse_args()

    process_gtfs(args.input, args.output, args.departures)
