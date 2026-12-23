# Hodeidah Lifeline mission source (retired)

Replaced on 23 December 2026 by *Lifeline Road* (`lifeline_road()` in `RTSAI-WebGame/tools/prepare-content.py`), a
fictional coast with Orion Group as the opponent. Here a Saudi AI attacked a clinic and aid convoys. The web and desktop
campaigns now use only this folder's terrain, for *Lifeline Road* and *Lights in the Water*.

This directory contains the authored source for the second Red Sea 2026
vertical-slice mission. It reuses the deterministic 96x96 desert terrain grid
but defines a new playable Yemen base, two-stage convoy flow, surveillance
dispersal mechanic, attack schedule, objectives, localization, and radio.

Build both Red Sea mission packages with:

```powershell
scripts\build-red-sea-mission.py
```

The factual cutoff is 2026-08-11. Force composition, routes, positions, timing,
and outcomes are fictional gameplay abstractions.
