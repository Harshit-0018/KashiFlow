# Phase 2 · Varanasi traffic source register

**Review date · 1 January 2027** · Independent research project

The most useful free source found for time-varying road conditions is an academic archive of historical routing queries. The best source for the target itself is a set of repeated observations at surveyed markers. I could not verify a public, keyless feed with current five-minute queue measurements for Girjaghar and Godowlia.

## Sources used

| Source | Evidence and access | Pipeline treatment |
|---|---|---|
| [Akbar, Couture, Duranton and Storeygard · raw research files](https://doi.org/10.5281/zenodo.10499064) and [replication files](https://doi.org/10.5281/zenodo.10480842) | Open archive, CC BY 4.0. Historical Google Maps trip queries from the [published study](https://doi.org/10.1257/aer.20181662). | Downloaded the relevant data, verified ZIP members and built city and pilot-area summaries. Never interpreted as measured journeys or vehicle counts. |
| [Varanasi City Development Plan, table 34](https://rcueslucknow.org/jnnurm/Varanasi/PART%201%20Final%20Report.pdf#page=91) | Traffic Police Department, Varanasi, 2002. Ten vehicle categories at 13 intersections. | Extracted 130 counts with published totals and quality flags. Counting interval unspecified in the table. |
| [JICA Varanasi Convention Centre survey, table 6.3.4](https://openjicareport.jica.go.jp/pdf/1000031820_02.pdf#page=40) | 2017 report. Both directions from 07:00 to 19:00 at VMC Road and Sigra Crossing. | Extracted 10 counts. The first category mixes pedestrians and several modes. Keep separate from vehicle-only totals. |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) via [Overpass](https://wiki.openstreetmap.org/wiki/Overpass_API) | Keyless public geographic data, © OpenStreetMap contributors, ODbL. | SQLite stores mapped highways, including pedestrian ways, and parking geometry. The verified run found 595 highway ways and 4 parking objects in different bounding boxes. Parking completeness is unknown. |
| [Open-Meteo](https://open-meteo.com/en/docs) · [terms](https://open-meteo.com/en/terms) | Keyless noncommercial use, attribution under CC BY 4.0. | Tested modelled temperature and precipitation for the grid cell returned near Godowlia. Store the actual cell, timestamp and interval. This is weather context. |
| [Field log](../FieldLog.html) | Project-owned observations or approved aggregate imports. | Primary queue ground truth. CSV to private SQLite with five-minute boundaries and a 15-minute target. Zero field sessions at publication. |

## Sources checked for additional coverage

| Candidate | What it can add | Constraint or next action |
|---|---|---|
| [Kashi Geo-Hub](https://kashi.gov.in/project-details/kashi-geo-hub) and [ArcGIS catalogue](https://kashigeohub-vscl.hub.arcgis.com/search) | Municipal geography, civic infrastructure | No verified open queue series. The older Hub v3 dataset endpoint returned HTTP 410 during review. |
| [India Urban Data Exchange](https://docs.iudx.org.in/docs/consumer/consumer_data_discovery/) and [Varanasi project presentation](https://www.cdot.in/cdotweb/assets/docs/events/iot22/Varanasi_smart_city-Dr_D_Vasudevan.pdf) | City resources and discovery metadata | Check current resource IDs, tokens and consent. The presentation identifies restricted vehicle-position resources. No private traces collected. |
| [Smart Cities open data](https://smartcities.data.gov.in/) and [OGD India](https://data.gov.in/resource/million-plus-city-wise-number-accidents-classified-according-type-impacting) | City statistics and annual crash tables | Annual crashes cannot label five-minute queues. Check city and period coverage for any later safety study. |
| [Varanasi Smart City](https://varanasismartcity.gov.in/about/smart-parking) and [Kashi parking service](https://darshan.kashi.gov.in/explore-service/parking-lots-managed-by-vscl) | Parking locations and facilities | No verified open history of occupancy or entry queues. Capacity alone cannot tell us when parking filled. |
| [Varanasi Police](https://varanasi.nic.in/police/) and the city command centre | Best potential sources for aggregate queue, closure, turning and occupancy intervals | Request anonymised data with redistribution terms. No access or partnership assumed. |
| [Sustainable Cities Challenge handbook](https://sustainablecitieschallenge.org/sites/default/files/2024-08/Varanasi%20-%20Entrant%20Handbook%20%282%29.pdf#page=11) and [city pilots](https://toyotamobilityfoundation.org/news/pressrelease01292026) | Precinct boundaries and pedestrian flow context | The handbook describes access by request. The existence of sensors does not establish open API access. |
| [Sawan report](https://www.amarujala.com/amp/uttar-pradesh/varanasi/the-route-to-vishwanath-temple-and-dashashwamedh-ghat-is-for-pedestrians-only-varanasi-news-c-20-vns1021-1485796-2026-07-30) and [New Year restrictions](https://timesofindia.indiatimes.com/city/varanasi/three-phase-traffic-plan-enforced-in-kashi-for-new-year-celebrations/articleshow/137208554.cms) | Dated access changes, plans and exceptions | Enter verified events manually. Never infer activation of a conditional plan or an observed queue from an article. |
| [TomTom coverage](https://docs.tomtom.com/traffic-api/documentation/tomtom-maps/v1/product-information/market-coverage), [segment endpoint](https://docs.tomtom.com/traffic-api/documentation/tomtom-maps/v1/traffic-flow/flow-segment-data), [pricing](https://docs.tomtom.com/pricing) | India listed. Segment data includes estimated speed, free-flow speed, closure status and confidence. | Price page listed 20,000 free segment requests monthly at review. Account terms and limits may vary. Optional bounded [sampling sessions](tomtom.md). No key used during development. Verify segment matching and data rights before storage, redistribution or training. |
| [Mappls traffic](https://about.mappls.com/traffic/) and [Waze partners](https://support.google.com/waze/partners/answer/10618035?hl=en) | Potential traffic and incident signals | Product or partner access required. No unrestricted Varanasi archive verified. |
| [TomTom Traffic Index](https://www.tomtom.com/traffic-index/country/india/) and [city data download](https://www.tomtom.com/downloads/traffic-index/) | City comparisons if available | No verified Varanasi junction-level time series. A city average cannot substitute for a specific approach. |

Also searched academic repositories, GitHub and Kaggle. Generic synthetic files, datasets without city provenance, policy-text corpora and traffic-map screenshots were excluded. This register records sources located during the review. Coverage may change.

## How to read the historical sample

The replication file `main/working_cities_India.dta` identifies Varanasi, Uttar Pradesh as **21433**. Across 2,735,442 Indian route definitions, the 19,074 Varanasi IDs had no cross-city ID collisions. The extractor joins the two India files in `GM_trips.zip` on trip ID and uses the research archive’s date and query clock with the Asia/Kolkata city tag.

- 150,917 matched rows before filtering. Keep mode 0, rank 1, valid clock fields, positive distance and travel times. Deduplicate trip ID plus date and query second.
- 137,592 usable estimates across 19,028 distinct route IDs on 143 dates, from 13 June to 5 November 2019. Some hours and dates are missing. A missing hour is never a zero.
- 12,763 estimates have an origin or destination within approximately 500 m of at least one anchor. Per-site sets overlap. Endpoint proximity cannot establish which roads a route traversed.
- [City-hour file](../reference/city_hour.csv) stores a row per observed date and hour. [Site-hour file](../reference/site_hour.csv) pools dates separately by site and hour. [Extraction summary](../reference/archive.json) records the union count.
- Compute speed as 3.6 × total metres / total traffic seconds. Compute extra time as 100 × (total traffic seconds / total no-traffic seconds − 1). The latter can be negative when the reported estimate beats the reference. It is a ratio of sums. Different hours contain different route mixes, with no weighting by real traffic volume.
- The maximum hourly excess in this sample was **33.43% in the 18:00 hour** across 6,413 queries. Treat 17:00–20:00 as a sampling hypothesis. Collect comparison periods earlier in the day and on ordinary days.
- In the [volume surveys](../reference/surveys.csv), published totals repeat across category rows. Never sum the repeated totals. Rathyatra, Maidagin, Andhra Pul and Englishiya fail the category sum check. Preserve the source and exclude those totals from quantitative comparisons until reconciled.

**Attribution.** KashiFlow filtered, joined and aggregated the datasets by Prottoy A. Akbar, Victor Couture, Gilles Duranton and Adam Storeygard, *Mobility and Congestion in Urban India* (2023), Zenodo records 10499064 and 10480842, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Other sources retain their own terms. Only derived historical summaries and factual table measurements are included. No raw third-party archives, private observations, API keys or street imagery are committed.
