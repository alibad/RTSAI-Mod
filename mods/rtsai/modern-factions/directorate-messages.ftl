## Obsidian Directorate (fictional): the faction, its signature actors and its powers (directorate*.yaml).
ra2-modern-directorate-name = Obsidian Directorate
ra2-modern-directorate-description =
    Obsidian Directorate: Nothing You See Is Yours
    Directorate family. A stateless sensor broker that fights the
    picture, not the army: phantom tanks, black-glass jammers, stolen
    sight, and the Retouch, a false strike that blinds radar.
    Black budget: units cost 20% less; tapped enemies take 25% more damage.
    Signature: The Retouch

directorate-r2dirphantom-name = Phantom Tank
directorate-r2dirphantom-description = A hollow decoy. Enemies see a Battle Tank at full health; its gun barely scratches. Draws fire, fills their radar and hides the real column. Fragile, leaves no wreck and does not count towards defeat.

directorate-r2dirjammer-name = Glass Jammer
directorate-r2dirjammer-description = Jams and taps enemy units within six cells: less range, wider spread, and they take 25% more damage. May deflect guided missiles. Hidden while it stands still; moving, firing or damage reveals it. Weak gun; detectors and armor counter it.

directorate-r2diroperative-name = Glass Operative
directorate-r2diroperative-description = Concealed while still. Its suppressed rifle taps whatever it hits: for 20 seconds the target shows you everything it sees and takes 25% more damage. Weak against armor; detectors and dogs find it.

directorate-r2dirmast-name = Sensor Mast
directorate-r2dirmast-description = Powered black-glass mast: eleven-cell sight, seven-cell cloak detection, every enemy unit within nine cells shows you what it sees and takes 25% more damage, and those within six are jammed. Unarmed.

directorate-r2dirghost-name = Retouch Phantom

## The Directorate's strategic powers (directorate-roster.yaml, r2dirhouse)
directorate-r2dirhouse-name = Picture House
directorate-r2dirhouse-description = Strategic powers: the Retouch and Sensor Tap.
    The Retouch paints a false strike that blinds radar and jams units.
    Charges in 5 minutes; everyone sees the timer.
directorate-retouch-name = The Retouch
directorate-retouch-description =
    Five phantom jets cross the target. The enemy gets
    every warning of a real strike, but no bombs fall:
    enemy radar within nine cells goes dark for 30
    seconds and enemy units within six are jammed for 20.
directorate-tap-name = Sensor Tap
directorate-tap-description =
    Every enemy unit in the area shows you
    what it sees and takes 25% more damage
    for 45 seconds.
notification-r2dirhouse-retouch-ready = The Retouch is ready.
notification-r2dirhouse-retouch-launched = Retouch in progress.
notification-r2dirhouse-retouch-incoming = Warning: enemy strike package inbound.
notification-r2dirhouse-detected = Warning: the enemy has built a Picture House.
notification-r2dirhouse-tap-ready = Sensor Tap ready.
