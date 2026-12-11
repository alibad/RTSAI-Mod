-- Orbital test map: every player starts with an Orbital Uplink (and a power plant) at home, and a tank squad
-- and an engineer already out at the fords, next to a neutral launch pad. The squads stand close enough that jamming
-- and strikes can be tried in the first minute.
WorldLoaded = function()
	-- A neutral launch pad in the middle, for either side's engineer to take.
	Actor.Create("orbpad", true, { Owner = Player.GetPlayer("Neutral"), Location = CPos.New(66, -6) })

	local players = Player.GetPlayers(function(p) return p.InternalName:sub(1, 5) == "Multi" end)
	for _, p in ipairs(players) do
		local home = p.HomeLocation
		Actor.Create("orbuplink", true, { Owner = p, Location = home + CVec.New(4, -4) })
		Actor.Create("gapowr", true, { Owner = p, Location = home + CVec.New(4, 0) })

		-- The squad: 70% of the way from home to the map centre, so the two squads stand a few cells apart.
		local cx, cy = 64, 0
		local sx = home.X + math.floor((cx - home.X) * 0.7)
		local sy = home.Y + math.floor((cy - home.Y) * 0.7)
		for i = 1, 5 do
			Actor.Create("mtnk", true, { Owner = p, Location = CPos.New(sx - 2 + i, sy) })
		end
		Actor.Create("engineer", true, { Owner = p, Location = CPos.New(sx, sy + 1) })

		if p.IsLocalPlayer then
			Camera.Position = Map.CenterOfCell(CPos.New(sx, sy))
		end
	end
end
