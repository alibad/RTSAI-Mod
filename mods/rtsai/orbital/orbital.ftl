## The orbital layer prototype (mods/rtsai/orbital/rules.yaml)
checkbox-orbital-layer =
    .label = Orbital layer (prototype)
    .description = Adds the Orbital Uplink: satellite passes, GPS jamming, anti-satellite strikes that leave debris for everyone, and a shared escalation meter that ends the match for all sides at the top

actor-orbuplink-name = Orbital Uplink
actor-orbuplink-description = Ground station for your satellites. Gives satellite passes, GPS jamming, an anti-satellite strike, a glide strike and the hotline.
    Every orbital act moves the shared escalation meter. If it reaches the top, everyone loses.
actor-orbsat-name = Reconnaissance satellite

orbital-pass-name = Satellite pass
orbital-pass-description = A reconnaissance satellite crosses the map in the direction you choose and reveals a wide strip below it.
    The enemy sees when your next pass is due. Stops while debris closes the sky.
    Escalation +2
orbital-jam-name = GPS jamming
orbital-jam-description = Enemy units in the area lose 30% range and fire three times less accurately for 20 seconds.
    Escalation +6
orbital-asat-name = ASAT strike
orbital-asat-description = Destroys the enemy's satellites: every enemy orbital power starts charging again from empty.
    The debris closes the sky for every side, yours too, for about a minute.
    Escalation +30
orbital-glide-name = Glide strike
orbital-glide-description = A conventional hypersonic strike with a short warning. Only available at ALERT or above, and not while the sky is closed.
    Escalation +25
orbital-hotline-name = Hotline
orbital-hotline-description = Costs $1500. Calls the other side and talks the crisis down.
    Escalation -30

actor-orbpad-name = Orbital Launch Pad
actor-orbpad-description =
    Capture with an engineer. Holds interceptors that can stop an enemy glide strike,
    and launches a second satellite pass. Offline while the sky is closed.
orbital-padpass-name = Launch pad pass
orbital-padpass-description = A satellite launched from the captured pad crosses the map and reveals a strip below it.
