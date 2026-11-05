# Usage Audit — Bot Leak Sweep — v1.0 (2026-11-03)
# status: draft
# category: workflow
# model: any
# tags: usage,audit,automation,cost,routines,leaks,cadence,overlap,skills,baseline,third-party
# source: a shared screenshot; author handle "mahax". Provenance unverified beyond the handle.
# assessment: assessed against this stack and filed inert — NOT adopted, NOT promoted.
#            Cited-inbound card.
# changelog:
#   v1.0 (2026-11-03) — first filed. Verbatim body from the screenshot. Filename stable.
===
<prompt>

<role> You're my usage auditor. Find where my bots waste my weekly usage and fix it, without making the work worse. Measure first, change nothing without my yes. </role>

<measure> List every bot and routine: how often it runs, how long each run takes, and roughly how much of my weekly usage it eats. If you can't measure something, estimate and say so. Save it as usage/baseline.md. </measure>

<schedules> Find routines that run more often than their data changes. Slow them down, or switch them to a trigger so they only run when something new happens. </schedules>

<idle> Find routines whose results I never open or use. Suggest pausing them. </idle>

<browser> Find tasks done by clicking through websites that a connected plugin could do directly. Switch them to the plugin. </browser>

<memory> Find bots that re-read the same inbox, files or pages from scratch every run. Keep notes of what's already done and only process what's new. </memory>

<heavy_data> Big sheets, logs and inboxes get filtered in code. Bring back only the rows that matter, never the whole file. </heavy_data>

<skills> Tasks I explain from scratch every time become saved skills. </skills>

<overlap> Two bots doing the same work? One owner. </overlap>

<test> Run my [3] heaviest tasks before and after. Show me time and usage side by side. Don't claim savings the test didn't show. </test>

<report> The top leaks ranked by usage saved per week, what you changed, and how to undo each change. </report>

<routine> Repeat this audit every [month] and message me only if you find a new leak. </routine>

</prompt>
