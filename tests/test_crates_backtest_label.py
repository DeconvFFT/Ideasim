"""The label of frame section 5: organic downloads S over [D0+3, D0+59], read per version, exact for every item.

The fake registry (crates_fakes.FakeRegistry) serves downloads the way crates.io does: the crate-level endpoint
itemises only the 5 newest versions, older days come only from the archive, and an archive file appears 91 days after
its date at 23:30 UTC. Every expected number here is worked out by hand or by the literal sum written in the test."""
import datetime as dt
import json
from types import SimpleNamespace

import pytest

from crates_fakes import FakeClock, FakeRegistry
from crates_backtest import label as L
from crates_backtest.client import Client


def at(iso):
    return FakeClock(dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def setup(tmp_path, when="2026-12-16T12:00:00Z"):
    clock = at(when)
    reg = FakeRegistry(clock)
    return reg, Client(tmp_path, transport=reg, clock=clock), clock


def tiny(reg):
    """D0 = 2026-10-01, horizon to 2026-11-29. By hand: S = 28 * 10 + 4 + 8 * 7 = 340, raw = 31 * 10 + 4 + 11 * 7 = 391.
    """
    reg.add("tiny", [("0.1.0", "2026-10-01T10:00:00Z"), ("0.2.0", "2026-10-10T08:00:00Z")])
    reg.set_daily("tiny", "0.1.0", "2026-10-01", [10] * 31)          # 10-01..10-31; 10-01..10-03 are spike days
    reg.set_daily("tiny", "0.1.0", "2026-11-29", [4, 1000])           # D0+59 counts, D0+60 does not
    reg.set_daily("tiny", "0.2.0", "2026-10-10", [7] * 11)            # 10-10..10-20; 10-10..10-12 are spike days


def literal(reg, name, d0):
    """S and raw straight from the definition, over every version created by D0+59."""
    hi = d0 + dt.timedelta(days=59)
    s = raw = 0
    for v in reg.crates[name]["versions"]:
        p = dt.date.fromisoformat(v["created_at"][:10])
        if p > hi:
            continue
        for t, n in reg.daily.get((name, v["num"]), {}).items():
            t = dt.date.fromisoformat(t)
            if d0 <= t <= hi:
                raw += n
                if t >= d0 + dt.timedelta(days=3) and not p <= t <= p + dt.timedelta(days=2):
                    s += n
    return s, raw


def test_the_outcome_definition_is_the_frames_text_word_for_word():
    assert L.OUTCOME_DEFINITION == (
        "y = 1 if organic downloads S >= 500, where S = sum over versions v and UTC dates t in [D0+3, D0+59] of "
        "crates.io daily downloads(v, t), leaving out each version's own publish date and the two following dates; "
        "D0 = UTC date of the crate's first publish. Fixed 2026-12-15 before any eligible label was read.")
    assert (L.THRESHOLD, L.SENSITIVITY_S, L.SENSITIVITY_RAW) == (500, 1650, 1000)


def test_a_failure_gets_its_exact_s_and_raw_count(tmp_path):
    reg, client, _ = setup(tmp_path)
    tiny(reg)
    lab = L.Labeler(client)(SimpleNamespace(name="tiny"))
    assert (lab["y"], lab["S"], lab["raw"]) == (0, 340, 391)
    assert (lab["d0"], lab["outcome_date"], lab["versions_in_horizon"]) == ("2026-10-01", "2026-11-29", 2)
    assert lab["sensitivity"] == {"S_ge_1650": False, "raw_ge_1000": False}
    assert lab["raw_wait"] is None and lab["archive_dates"] == []
    assert reg.calls == ["https://crates.io/api/v1/crates/tiny", "https://crates.io/api/v1/crates/tiny/downloads"]


def test_versions_the_crate_endpoint_lumps_are_read_one_by_one_and_extra_downloads_is_never_used(tmp_path):
    reg, client, _ = setup(tmp_path)
    nums = ["0.1.0", "0.2.0", "0.3.0", "0.4.0", "0.5.0", "0.6.0", "0.7.0"]
    days = ["2026-10-01", "2026-10-05", "2026-10-10", "2026-10-20", "2026-10-30", "2026-11-10", "2026-11-25"]
    reg.add("many", [(n, d + "T09:00:00Z") for n, d in zip(nums, days)]
            + [("0.8.0", "2026-12-05T09:00:00Z"), ("0.1.1", "2026-12-06T09:00:00Z")])
    for i, (n, d) in enumerate(zip(nums + ["0.8.0", "0.1.1"], days + ["2026-12-05", "2026-12-06"])):
        start = dt.date.fromisoformat(d)
        reg.set_daily("many", n, d, [(i + 1) * (k % 4 + 1) for k in range((dt.date(2026, 12, 15) - start).days)])
    lab = L.Labeler(client)(SimpleNamespace(name="many"))
    assert (lab["S"], lab["raw"]) == literal(reg, "many", dt.date(2026, 10, 1))
    assert lab["y"] == int(lab["S"] >= 500) and lab["versions_in_horizon"] == 7
    per_version = sorted(u.split("/")[-2] for u in reg.calls if u.count("/") == 8)
    assert per_version == ["0.1.0", "0.2.0", "0.3.0"]  # lumped and in the horizon; 0.1.1 came after it
    used = [s["url"] for s in lab["sources"]]
    assert used == ["https://crates.io/api/v1/crates/many/downloads"] + [
        f"https://crates.io/api/v1/crates/many/{n}/downloads" for n in ("0.1.0", "0.2.0", "0.3.0")]
    assert all(len(s["sha256"]) == 64 and s["retrieved_at"].startswith("2026-12-16") for s in lab["sources"])


def test_a_version_number_with_build_metadata_keeps_its_plus_sign_in_the_url(tmp_path):
    reg, client, _ = setup(tmp_path)
    nums = [f"0.{i}.0+lib-5.6.0" for i in range(1, 8)]
    reg.add("meta", [(n, f"2026-10-0{i}T09:00:00Z") for i, n in enumerate(nums, 1)])
    for n in nums:
        reg.set_daily("meta", n, "2026-10-08", [3] * 20)
    lab = L.Labeler(client)(SimpleNamespace(name="meta"))
    assert (lab["S"], lab["raw"]) == literal(reg, "meta", dt.date(2026, 10, 1))
    assert "https://crates.io/api/v1/crates/meta/0.1.0+lib-5.6.0/downloads" in reg.calls


def test_dates_before_the_api_window_come_from_the_archive_files_each_fetched_once(tmp_path):
    reg, client, _ = setup(tmp_path)
    for name in ("older", "older2"):
        reg.add(name, [("0.1.0", "2026-07-10T09:00:00Z"), ("0.2.0", "2026-08-01T09:00:00Z")])
        reg.set_daily(name, "0.1.0", "2026-07-10", [20] * 70)
        reg.set_daily(name, "0.2.0", "2026-08-01", [5] * 60)
    lab = L.Labeler(client)
    a, b = lab(SimpleNamespace(name="older")), lab(SimpleNamespace(name="older2"))
    assert (a["S"], a["raw"]) == literal(reg, "older", dt.date(2026, 7, 10)) == (b["S"], b["raw"])
    assert a["S"] == 57 * 20 + 35 * 5 and a["y"] == 1  # 0.2.0 counts 08-04..09-07
    arch = [u for u in reg.calls if "/archive/" in u]
    assert len(arch) == len(set(arch)) == 60  # D0..D0+59, once for both crates
    assert a["archive_dates"][0] == "2026-07-10" and a["archive_dates"][-1] == "2026-09-07"
    assert not any(u.endswith("/downloads") for u in reg.calls)  # the whole horizon is older than the API window


def test_s_that_needs_a_date_in_the_two_day_gap_waits_and_is_never_imputed(tmp_path):
    # Build day 2027-01-02: the API holds dates from 10-05 on, the archive up to 10-02. tiny needs 10-04 for S.
    reg, client, clock = setup(tmp_path, "2027-01-02T12:00:00Z")
    tiny(reg)
    with pytest.raises(L.LabelWait) as e:
        L.Labeler(client)(SimpleNamespace(name="tiny"))
    w = e.value.waits
    assert [(x.name, x.part, x.dates, x.until) for x in w] == [
        ("tiny", "S", ("2026-10-04",), "2027-01-03T23:45:00Z")]
    assert "tiny" in str(e.value) and "2027-01-03T23:45:00Z" in str(e.value)
    assert not any(u.endswith(("2026-10-03.csv", "2026-10-04.csv")) for u in reg.calls)  # not due: never asked
    n = len(reg.calls)
    clock.t = dt.datetime(2027, 1, 4, tzinfo=dt.timezone.utc).timestamp()
    lab = L.Labeler(client)(SimpleNamespace(name="tiny"))
    assert (lab["y"], lab["S"], lab["raw"]) == (0, 340, 391)  # the same as from the API alone
    assert sorted(u.rsplit("/", 1)[1] for u in reg.calls[n:]) == ["2026-10-03.csv", "2026-10-04.csv"]


def test_a_y_that_the_readable_days_already_prove_does_not_wait_but_its_s_does(tmp_path):
    # Build day 2027-01-02 again: 10-03 and 10-04 are in the gap for every crate with D0 = 10-01.
    reg, client, clock = setup(tmp_path, "2027-01-02T12:00:00Z")
    reg.add("small", [("0.1.0", "2026-10-01T10:00:00Z")])
    reg.set_daily("small", "0.1.0", "2026-10-01", [2] * 70)          # 140 all-time downloads: y = 0 for sure
    reg.add("big", [("0.1.0", "2026-10-01T10:00:00Z")])
    reg.set_daily("big", "0.1.0", "2026-10-01", [40] * 70)           # 40 * 56 readable days of S: y = 1 for sure
    lab = L.Labeler(client)
    small, big = lab(SimpleNamespace(name="small")), lab(SimpleNamespace(name="big"))
    assert (small["y"], small["S"], small["y_proof"]) == (0, None, "all-time downloads under 500")
    assert (big["y"], big["S"], big["y_proof"]) == (1, None, "S over the readable days is 500 or more")
    for x in (small, big):
        assert x["S_wait"] == {"dates": ["2026-10-04"], "until": "2027-01-03T23:45:00Z"}
        assert x["raw"] is None and x["spike"] is None and x["sensitivity"]["S_ge_1650"] is None
    clock.t = dt.datetime(2027, 1, 4, tzinfo=dt.timezone.utc).timestamp()
    small, big = lab(SimpleNamespace(name="small")), lab(SimpleNamespace(name="big"))
    assert (small["y"], small["S"], small["S_wait"], small["y_proof"]) == (0, 57 * 2, None, None)
    assert (big["y"], big["S"], big["raw"]) == (1, 57 * 40, 60 * 40)


def test_all_time_downloads_prove_y_0_only_when_read_after_the_horizon_settled(tmp_path):
    reg, client, clock = setup(tmp_path, "2026-11-30T12:00:00Z")  # D0+59 = 11-29, settled from 12-01
    reg.add("small", [("0.1.0", "2026-10-01T10:00:00Z")])
    reg.set_daily("small", "0.1.0", "2026-10-01", [2] * 70)
    with pytest.raises(L.LabelWait):  # the crate record is kept, read one day after the horizon
        L.Labeler(client)(SimpleNamespace(name="small"))
    clock.t = dt.datetime(2027, 1, 2, 12, tzinfo=dt.timezone.utc).timestamp()  # 10-04 in the gap
    with pytest.raises(L.LabelWait) as e:
        L.Labeler(client)(SimpleNamespace(name="small"))
    assert [(x.part, x.dates) for x in e.value.waits] == [("S", ("2026-10-04",))]


def test_a_raw_count_that_needs_a_gap_date_waits_without_holding_up_s(tmp_path):
    reg, client, clock = setup(tmp_path, "2026-12-31T12:00:00Z")  # API from 10-03; 10-01 and 10-02 in the gap
    tiny(reg)
    lab = L.Labeler(client)(SimpleNamespace(name="tiny"))
    assert (lab["y"], lab["S"], lab["raw"]) == (0, 340, None)
    assert lab["raw_wait"] == {"dates": ["2026-10-01", "2026-10-02"], "until": "2027-01-01T23:45:00Z"}
    assert lab["sensitivity"] == {"S_ge_1650": False, "raw_ge_1000": None}
    n = len(reg.calls)
    clock.t = dt.datetime(2027, 1, 2, 1, tzinfo=dt.timezone.utc).timestamp()
    lab = L.Labeler(client)(SimpleNamespace(name="tiny"))
    assert (lab["S"], lab["raw"], lab["raw_wait"]) == (340, 391, None)
    assert [u.rsplit("/", 1)[1] for u in reg.calls[n:]] == ["2026-10-01.csv", "2026-10-02.csv"]


def test_an_archive_file_that_is_due_but_missing_is_not_kept_and_waits_a_day(tmp_path):
    reg, client, clock = setup(tmp_path, "2027-01-02T12:00:00Z")
    tiny(reg)
    with pytest.raises(L.LabelWait):  # the build day: the API answer is kept, 10-04 is in the gap
        L.Labeler(client)(SimpleNamespace(name="tiny"))

    def late(url, headers):
        if url.endswith("2026-10-04.csv"):
            reg.calls.append(url)
            return 404, b"late"
        return reg(url, headers)

    client.transport = late
    clock.t = dt.datetime(2027, 1, 4, tzinfo=dt.timezone.utc).timestamp()
    with pytest.raises(L.LabelWait) as e:
        L.Labeler(client)(SimpleNamespace(name="tiny"))
    url = "https://static.crates.io/archive/version-downloads/2026-10-04.csv"
    assert client.store.get(url) is None
    assert [(x.part, x.dates, x.until) for x in e.value.waits] == [("S", ("2026-10-04",), "2027-01-05T00:00:00Z")]


def test_a_horizon_that_has_not_settled_waits_before_any_downloads_request(tmp_path):
    reg, client, _ = setup(tmp_path, "2026-11-30T12:00:00Z")  # D0+59 = 11-29; settled from 12-01
    tiny(reg)
    with pytest.raises(L.LabelWait) as e:
        L.Labeler(client)(SimpleNamespace(name="tiny"))
    assert [(x.part, x.until) for x in e.value.waits] == [("S", "2026-12-01T00:00:00Z")]
    assert reg.calls == ["https://crates.io/api/v1/crates/tiny"]


def test_sensitivity_labels_and_the_spike_flag(tmp_path):
    reg, client, _ = setup(tmp_path)
    reg.add("spiky", [("0.1.0", "2026-10-01T10:00:00Z")])
    reg.set_daily("spiky", "0.1.0", "2026-10-01", [300, 300, 300, 2] + [2] * 20)
    reg.set_daily("spiky", "0.1.0", "2026-10-30", [600, 500, 400])      # 1,500 of S on 3 dates
    reg.add("flat", [("0.1.0", "2026-10-01T10:00:00Z")])
    reg.set_daily("flat", "0.1.0", "2026-10-01", [30] * 60)
    lab = L.Labeler(client)
    s, f = lab(SimpleNamespace(name="spiky")), lab(SimpleNamespace(name="flat"))
    assert (s["S"], s["raw"]) == (1500 + 21 * 2, 900 + 21 * 2 + 1500)
    assert s["sensitivity"] == {"S_ge_1650": False, "raw_ge_1000": True}
    assert s["spike"] == {"top3_S": 1500, "flag": True}
    assert (f["S"], f["raw"]) == (57 * 30, 60 * 30)
    assert f["sensitivity"] == {"S_ge_1650": True, "raw_ge_1000": True}
    assert f["spike"] == {"top3_S": 90, "flag": False}


@pytest.mark.parametrize("rest, flag", [([10] * 30, False), ([10] * 29 + [9], True)])
def test_the_spike_flag_needs_more_than_half_of_s_on_three_dates(tmp_path, rest, flag):
    reg, client, _ = setup(tmp_path)
    reg.add("half", [("0.1.0", "2026-10-01T10:00:00Z")])
    reg.set_daily("half", "0.1.0", "2026-10-01", [0, 0, 0, 100, 100, 100] + rest)  # 10-01..10-03 are spike days
    x = L.Labeler(client)(SimpleNamespace(name="half"))
    assert (x["y"], x["S"], x["spike"]) == (1, 300 + sum(rest), {"top3_S": 300, "flag": flag})  # 300 of 600 is half


def test_the_thresholds_are_inclusive_and_a_version_of_the_last_day_counts_in_raw(tmp_path):
    reg, client, _ = setup(tmp_path)  # D0 = 10-01, every horizon date in the API window
    for name, daily in {"edge": [0, 0, 0, 500], "s1650": [0, 0, 0, 1650], "raw1000": [1000]}.items():
        reg.add(name, [("0.1.0", "2026-10-01T10:00:00Z")])
        reg.set_daily(name, "0.1.0", "2026-10-01", daily + [0] * (70 - len(daily)))
    reg.add("last", [("0.1.0", "2026-10-01T10:00:00Z"), ("0.2.0", "2026-11-29T10:00:00Z")])  # 0.2.0 on D0+59
    reg.set_daily("last", "0.1.0", "2026-10-01", [1] * 70)
    reg.set_daily("last", "0.2.0", "2026-11-29", [7] * 10)
    lab = L.Labeler(client)
    edge, s1650, raw1000, last = (lab(SimpleNamespace(name=n)) for n in ("edge", "s1650", "raw1000", "last"))
    assert (edge["y"], edge["S"], edge["sensitivity"]) == (1, 500, {"S_ge_1650": False, "raw_ge_1000": False})
    assert (s1650["S"], s1650["sensitivity"]["S_ge_1650"]) == (1650, True)
    assert (raw1000["y"], raw1000["S"], raw1000["raw"], raw1000["sensitivity"]["raw_ge_1000"]) == (0, 0, 1000, True)
    assert (last["S"], last["raw"], last["versions_in_horizon"]) == (57, 60 + 7, 2)  # its publish day is a spike day


def test_horizon_downloads_of_a_version_the_crate_record_does_not_list_stop_the_label(tmp_path):
    reg, client, _ = setup(tmp_path)
    tiny(reg)

    def deleted_version(url, headers):
        status, body = reg(url, headers)
        if url.endswith("/crates/tiny/downloads"):
            data = json.loads(body)
            data["version_downloads"].append({"version": 999999, "date": "2026-10-05", "downloads": 3})
            body = json.dumps(data).encode()
        return status, body

    client.transport = deleted_version
    with pytest.raises(L.LabelError, match="999999"):  # never a silent undercount
        L.Labeler(client)(SimpleNamespace(name="tiny"))


def test_the_api_window_and_the_archive_timetable():
    assert L.api_from("2026-12-16T12:00:00Z") == dt.date(2026, 9, 18)
    assert L.api_from("2026-12-16T23:55:00Z") == dt.date(2026, 9, 19)  # near midnight the server may be a day on
    assert L.archive_due(dt.date(2026, 8, 15)) == dt.datetime(2026, 11, 14, 23, 45, tzinfo=dt.timezone.utc)
    assert L.organic({1: {dt.date(2026, 10, 4): 5}}, {1: dt.date(2026, 10, 2)}, dt.date(2026, 10, 1)) == \
        {"S": 0, "raw": 5, "top3_S": 0}
