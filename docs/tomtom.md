# Phase 2B · Check current traffic on Freemium

**The dashboard works offline without a key.** A key is needed only for the optional TomTom segment sampler. No hosted service, paid subscription or GitHub secret is required.

## Set up the free plan

1. Sign in or register at [MyTomTom](https://my.tomtom.com/). Complete the account verification if prompted.
2. Check the **Account** card or the user menu under **Plan**. Continue only if it says **Freemium**. Do not enter card details, buy a package, upgrade, or enable automatic top-ups. If this account shows a paid plan, stop here.
3. Open [API & SDK Keys](https://my.tomtom.com/keys). A personal Freemium account includes a project and **My first API key**. Check the key’s assigned products include Traffic API for TomTom Maps. A separate dedicated key with only Traffic API enabled is preferable when available. Use the key’s three-dot menu to edit products if needed.
4. Check **Analytics → API Usage & Performance → Free monthly API Usage**. Confirm remaining quota for Traffic Flow API Segment Data. The [price schedule](https://docs.tomtom.com/pricing) listed 20,000 calls per month for this endpoint on 1 January 2027. Other products have different limits.
5. Copy the key by clicking it. Never paste it into chat, a screenshot, source code, a URL, a commit or a command. If exposed, rotate it using the key menu.

[TomTom setup](https://docs.tomtom.com/platform/documentation/my-tomtom/how-to-get-a-tomtom-api-key) · [Plan rules](https://docs.tomtom.com/platform/documentation/my-tomtom/plans-balance-and-top-ups) · [Key management](https://docs.tomtom.com/platform/documentation/my-tomtom/api-key-management) · [Endpoint](https://docs.tomtom.com/traffic-api/documentation/tomtom-maps/v1/traffic-flow/flow-segment-data)

## First request on Windows

Use **Code → Download ZIP** on [GitHub](https://github.com/Harshit-0018/KashiFlow), extract it and open PowerShell in the folder containing README.md and src. Alternatively, update a clean clone with `git pull --ff-only`. Use Python 3.10 or newer. No package installation is needed for sampling.

```powershell
py -3 --version
py -3 -m src.live --usage
py -3 -m src.live --freemium --sites gir
```

At the hidden prompt, paste the key once and press Enter. Nothing appears as you type. The program also accepts an existing TOMTOM_API_KEY environment variable. Remove any old variable first with `Remove-Item Env:TOMTOM_API_KEY -ErrorAction SilentlyContinue` if you want a fresh prompt. On macOS or Linux replace `py -3` with `python3`.

A successful response displays the nearest segment’s current and free-flow speeds in km/h, confidence, closure flag, approximate offset and receipt time. Verify one request in Analytics. A missing segment can indicate insufficient coverage. A nearby result can still be on the wrong street or carriageway. Do not infer a queue or an open road from a failed request.

## Run a short paired session

Wait at least five minutes after the first request. Recheck the account and remaining quota. From the same directory run the following command.

```powershell
py -3 -m src.live --freemium --sites gir god --rounds 4
```

This checks Girjaghar and Godowlia four times each over roughly 15 minutes. There are at most eight calls. The script waits five minutes after each round, so response latency adds a little time. Ctrl+C stops the process. No background job is installed. Valid road codes are gir, god, mai and son.

**Spending controls.** The Freemium plan blocks further requests when the allowance runs out. The local flag only confirms you checked the plan. It cannot read billing status. KashiFlow limits a session to two distinct sites and 37 rounds. It reserves each attempt before the request, rejects repeated checks at the same site inside five minutes, allows at most 480 attempts in a rolling day and 12,000 in 31 days, and stops on the first error without retry. These local counters cover this checkout only. They cannot see other apps, clones or machines. Keep the local database intact. The provider’s account plan is the spending safeguard.

**Data handling.** By default the private SQLite log stores only attempt time, site and status. Displayed speeds are transient. Disabling screen recording and avoiding output redirection keeps these values off disk. The key is never persisted by the sampler. The program has no default permission to build a TomTom archive for training. Only with express retention rights for the project, the optional `--retention-authorized` switch stores readings in a separate private table. Follow the applicable agreement for permitted uses and deletion. The public atlas never reads this table.

**Quality checks.** Missing geometry, offsets over 100 m, closures, confidence below 0.70 and missing usable free-flow speed are flagged. These are project screening rules. The segment geometry may be shifted for display. Even a nearby segment requires verification. Compare readings to independent five-minute field observations using the [field log](../FieldLog.html). Do not convert them into queue labels.

## Review coverage

```powershell
py -3 -m src.live --usage
py -3 -m src.quality
```

The second command writes `private/export/coverage.json`. It separates instrument readings and field observations, counts gaps within each observed daily span and counts overlapping open slots between the two sites. Overlap means at least one known open report at each site from the same source type. Inspect direction and marker versions before using a pair. Gaps between two sessions on a single day count toward the span. A confirmed onset requires a clear reading followed by two consecutive queued readings with the same marker. This avoids counting two positive prediction windows as two incidents.

For 401 check the key. For 403 check the product assigned to the key. For 404 verify segment coverage. For 429 stop and inspect usage without upgrading. Never share a key when reporting a problem.
