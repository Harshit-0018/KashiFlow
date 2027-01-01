# Running the collection pipeline

Use Python 3.10 or later from the project root. All commands below except the archive rebuild use the Python standard library. The source register explains what each dataset measures.

## 1 · Load the verified historical summaries

```sh
python3 -m src.collect init
python3 -m src.collect status
python3 -m src.collect export
```

The default database is `private/kashi.sqlite`. Change it by placing `--db private/other.sqlite` before the command. Init replaces just the three historical tables in one transaction. It leaves observations, weather, events and map snapshots intact. Expect 3,362 city hour rows, 144 site hour rows and 140 survey categories. Query the `hourly_profile` view or read `private/export/hourly_profile.csv`.

## 2 · Refresh public context

```sh
python3 -m src.collect osm
python3 -m src.collect weather
```

These are bounded, one-shot network calls. Run OSM when the study area or map changes and weather at most once per interval during a field session. Neither runs in the background. OSM queries highway ways in (25.299, 83.001, 25.322, 83.016) and parking objects in (25.285, 82.978, 25.335, 83.022), ordered south, west, north, east. Use the latest snapshot only. Highways include steps and pedestrian facilities.

Weather rows use the returned grid point and model time. For prospective analysis require both model time and receipt time at or before the decision, and reject stale values. Avoid joining this year’s weather to 2019 traffic.

Failures return a nonzero exit status. A failed feed rolls back its writes and records a failed run. An identical snapshot does not add rows. First receipt wins for a model interval. The pipeline never fills missing feeds with simulated traffic.

## 3 · Record queue observations

Open [FieldLog.html](../FieldLog.html) locally in a browser. Agree on the inbound direction, vehicle class, viewpoint and queue landmark using the [pilot protocol](plan.md). Give each direction and landmark version stable IDs. Collect on five-minute IST boundaries. Use unknown when the view is blocked. Review entries before import, export after every session and save the CSV in the ignored private folder.

```sh
python3 -m src.collect observations private/observations.csv
python3 -m src.collect export
```

The form keeps its log locally where browser storage is available. Reimporting the same observations is safe. An ID collision with changed values aborts that import. Keep an original copy and use a separate database when reviewing corrections. Approved aggregates can use [the same schema](../data/observations.csv) with source_kind set to approved_aggregate. Never merge synthetic data into the field database.

Read `private/export/labelled.csv` after each import. The export recomputes from all imported sessions so the final three windows can resolve when follow-up arrives. A 1 means two consecutive positive readings in the next three five-minute slots. A 0 means a complete open window without that pattern. Unknown and ineligible are distinct. Do not treat future labels as current predictors.

## 4 · Import verified context

Copy [the event template](../data/context.csv) to `private/context.csv`. Use site IDs god, gir, mai, son, ben or das. Set a unique event_id and a short event_kind such as parking_queue. All times use ISO 8601 with +05:30 and whole seconds. Use verified or unverified and an auditable source_ref. Keep separate event IDs for separate notices.

```sh
python3 -m src.collect events private/context.csv
python3 -m src.collect active 2027-01-01T18:00:00+05:30
```

The example cutoff intentionally returns no events imported later. Active filters by observed start, exclusive expiry, verification, first-known time and local receipt time. Record scheduled events separately from actual activation. Offline batch imports can supply outcomes, but they cannot claim a live alert was possible before the file was received.

## 5 · Optional traffic preview

`python3 -m src.collect preview gir` requests one TomTom nearest segment only if TOMTOM_API_KEY is present in the environment. Use only with authorised free quota. It prints the result without inserting it in SQLite. It does not log credentials, retry a charged endpoint or run automatically. The test suite uses a fixture for this provider. Coverage at the four proposed markers remains unverified.

## Reproduce public data extracts

The checked-in summaries work offline. Rebuilding from the publications is optional. Use Poppler’s pdftotext for the two PDF tables and an isolated Python environment with pandas 2.2.3 and requests 2.x for Zenodo. Reserve about 2 GB of local storage and allow about 400 MB of network transfer for the archive members.

```sh
python3 -m src.surveys
python3 -m src.archive
```

The survey job downloads the two reports and verifies the table shapes. Poppler can warn about unrelated PDF syntax in the city plan. Check `private/reports/surveys.csv` against [the published extract](../reference/surveys.csv). The archive job requests only the required ZIP ranges from the pinned Zenodo record, resumes completed chunks, checks member names and CRC32, then reads Stata in batches. Outputs are in `private/archive/`. Compare city_hour.csv, site_hour.csv and archive.json to the reference directory before replacing anything. Keep queries.csv.gz and the downloaded files private.

```sh
python3 -m src.profile
python3 build.py
python3 -m unittest discover -s tests -v
node --test tests/scenario.test.js
```

The first command renders the historical chart. The second rebuilds the HTML using Pandoc. The tests work offline. Do not share private database or log files.
