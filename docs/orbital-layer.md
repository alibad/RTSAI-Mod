# The orbital layer

An optional rule set, off by default: the lobby checkbox **Orbital layer** (`orbital`). Space is support, not a second
army. Rules: `mods/rtsai/orbital/`; code: `OpenRA.Mods.RTSAI/Traits/Orbital/`; art: RTSAI-Art
`tools/forge/forge_orbital.py`. Try it on the map "Orbital Test: Twin Fords".

## How it plays

| Piece | What it does |
|---|---|
| **Orbital Uplink** ($1200, 75 power, after a war factory) | Satellite pass, GPS jamming, ASAT strike, glide strike, hotline |
| **Orbital Launch Pad** (neutral, take it with an engineer) | Two interceptors, each 75% to stop a glide strike on its owner; with an uplink, a second satellite pass |
| **Escalation**, shared by everyone | Pass +3, jamming +8, glide +25, ASAT +30, faction superweapons 10 to 40, hotline ($1500) -30. ALERT (40) unlocks the glide strike. 100 ends the match and everyone loses |
| **Debris**, shared by everyone | An ASAT strike leaves 55. At 40 or more no satellite passes, glide strikes or interceptors, for anyone |

- **Pads need no map work.** `SpawnOrbitalPads` puts one on ground every player can reach, as evenly far from all of
  them as the map allows (two pads from four players up). A map that has its own pad keeps it.
- **Pads are taken, not shelled.** Units do not fire on a pad unless ordered to.
- **The meter falls faster with more players** (one point per 8 seconds in a duel, per 4 with four players), so it means
  the same in a big match.

## The AI players

They build an uplink after their opening, send their first engineer to a pad, and once they own an uplink train more to
take it back (`OrbitalPadBotModule`). They use passes, jamming and the glide strike, never the ASAT strike or the
hotline. At CRISIS (60) they stop every orbital act, and nothing an AI player does can lift the meter above 90
(`BotCeiling`): only a human can end a match in a mutual loss.

## Balance pass (23 December 2026)

China, Turkey and the USA, normal AI, Twin Fords and Harbor Line, 30-minute cap; 12 matches a round, about 130 in all.
Before and after each change:

| Round | Matches | Median length | First to take the pad won | Hit the 30-minute cap |
|---|---|---|---|---|
| **Layer off** | 24 | 15.1 min | | 5 |
| Pad as first built | 23 | 8.7 min | 18 of 20 | 3 |
| The pad's own satellite pass needs an uplink; AI players do not shell pads | 24 | 9.0 min | 19 of 22 | 2 |
| AI players retrain engineers only once they own an uplink | 24 | 9.6 min | 13 of 19 | 5 |
| The pad sees only itself | 12 | over 30 min | 3 of 5 | 7 |
| **Final: jamming cut back** | 24 | 15.0 min | 7 of 16 | 8 |

- **The pad's view decided matches.** AI squads only attack what their side can see, so a lookout in the middle let its
  owner strike first. Matches were over in minutes.
- **Jamming then stalled them.** It mostly shields the defender. It went from 20 seconds every 45 (30% less range, a
  third of the accuracy) to 15 seconds every 75 (20% less range, half the accuracy).
- **Escalation matters in long wars.** The highest was 78 in the final 24 matches; no match ended in a mutual loss.

    python3 tools/balance-harness.py run --standalone --campaign orbital --suite on --bot-log --output <scratch>/on
    python3 tools/balance-harness.py run --standalone --campaign orbital --suite off --bot-log --output <scratch>/off
