-- Missile-defence test map (modern-factions/missile-defense.yaml, switched on and locked for this map).
-- Every player starts with the same kit, whatever their faction, so the shield can be tried in the first minute:
--   at home        an Interceptor Battery and a Patriot Battery, with power;
--   at the fords   a tank squad with a Mobile Air Shield and a Typhon Launcher beside it;
--   behind them    three rocket launchers (Fajr), two ballistic launchers and a coastal missile battery.
-- Order the launchers onto the enemy squad and watch what gets through: one launcher is stopped, three at once are not.
local Toward = function(home, share)
	local cx, cy = 64, 0
	return home.X + math.floor((cx - home.X) * share), home.Y + math.floor((cy - home.Y) * share)
end

local Place = function(player, actorType, x, y)
	local ok, err = pcall(function()
		Actor.Create(actorType, true, { Owner = player, Location = CPos.New(x, y) })
	end)
	if not ok then
		print("missile-shield-test: could not place " .. actorType .. ": " .. tostring(err))
	end
end

WorldLoaded = function()
	local players = Player.GetPlayers(function(p) return p.InternalName:sub(1, 5) == "Multi" end)
	for _, p in ipairs(players) do
		local home = p.HomeLocation
		Place(p, "gapowr", home.X + 4, home.Y)
		Place(p, "gapowr", home.X + 4, home.Y + 4)
		Place(p, "r2ilbattery", home.X + 4, home.Y - 4)
		Place(p, "r2sapatriot", home.X - 4, home.Y - 4)

		-- The shielded squad: 80% of the way to the map centre.
		local sx, sy = Toward(home, 0.8)
		for i = 1, 4 do
			Place(p, "mtnk", sx - 3 + i, sy)
		end
		Place(p, "r2ilshield", sx - 1, sy + (home.Y > 0 and 2 or -2))
		Place(p, "r2ustyphon", sx + 1, sy + (home.Y > 0 and 2 or -2))

		-- The launchers: further back, out of the enemy shield's reach but a short drive from firing range.
		local lx, ly = Toward(home, 0.6)
		for i = 1, 3 do
			Place(p, "r2fajr", lx - 4 + 2 * i, ly)
		end
		Place(p, "r2ymlr", lx - 2, ly + (home.Y > 0 and 2 or -2))
		Place(p, "r2ymlr", lx + 2, ly + (home.Y > 0 and 2 or -2))
		Place(p, "r2ycoastal", lx, ly + (home.Y > 0 and 4 or -4))

		if p.IsLocalPlayer then
			Camera.Position = Map.CenterOfCell(CPos.New(lx, ly))
		end
	end
end
