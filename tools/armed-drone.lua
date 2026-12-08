--[[
Armed-drone measurements, installed into a disposable copy of the blank map by tools/armed-drone.py.

Each case gets its own airfield for player AtkA, a huge-health target for player DefB a fixed distance away with a
spotter beside it, and one aircraft that is ordered onto the target, and ordered again whenever it sits idle with
ammunition (as a player would send it back out after it has rearmed). Every second the script records the damage so
far and the aircraft's ammunition, so the report can read off when it fired, when it ran dry, how long the trip home
took and how much arrived per minute.

Output in lua.log: "AD|<case>|<tick>|<damage>|<ammo, -1 when it has no magazine>|<alive>" per second, then "AD|done".
]]

local Cases = { __CASES__ }
local Window = __WINDOW__
local Distance = __DISTANCE__
local Vs = { 26, 60, 94, 128 }

local A, B

-- Positions are map (u, v) coordinates (MPos); Cell converts them to the isometric CPos.
local function Cell(u, v)
	local y = math.floor(v / 2) - u
	return CPos.New(v - y, y)
end

local function Create(player, actorType, u, v, facing)
	local ok, actor = pcall(function()
		return Actor.Create(actorType, true, { Owner = player, Location = Cell(u, v), Facing = facing })
	end)
	if not ok then
		print("ADERR|create|" .. actorType .. "|" .. tostring(actor))
		return nil
	end
	return actor
end

local function Ammo(unit, pool)
	if unit == nil or unit.IsDead or not unit.HasProperty("AmmoCount") then
		return -1
	end
	local ok, count = pcall(function() return unit.AmmoCount(pool) end)
	if ok then
		return count
	end
	return -1
end

WorldLoaded = function()
	A = Player.GetPlayer("AtkA")
	B = Player.GetPlayer("DefB")
	local live = { }
	-- Pure +u is a diagonal in cells: du map columns are du * 1.414 cells.
	local du = math.floor(Distance / 1.4142 + 0.5)
	for index, case in ipairs(Cases) do
		local v = Vs[index]
		Create(A, "gaairc", 14, v, Angle.East)
		local target = Create(B, "pdtarget", 20 + du, v, Angle.East)
		Create(A, "camera", 21 + du, v + 3, Angle.East)
		local unit = Create(A, case.actor, 19, v + 4, Angle.East)
		live[#live + 1] = { case = case, target = target, unit = unit }
	end

	Trigger.AfterDelay(50, function()
		for _, t in ipairs(live) do
			if t.unit ~= nil and t.target ~= nil then
				t.unit.Attack(t.target, true, true)
			end
		end
	end)

	local function Sample(tick)
		for _, t in ipairs(live) do
			local damage = -1
			if t.target ~= nil and not t.target.IsDead then
				damage = t.target.MaxHealth - t.target.Health
			end
			local alive = (t.unit ~= nil and not t.unit.IsDead) and 1 or 0
			if alive == 1 and t.target ~= nil and t.unit.IsIdle and Ammo(t.unit, t.case.pool) ~= 0 then
				t.unit.Attack(t.target, true, true)
			end
			print(table.concat({ "AD", t.case.id, tostring(tick), tostring(damage), tostring(Ammo(t.unit, t.case.pool)), tostring(alive) }, "|"))
		end
		if tick >= Window then
			print("AD|done")
			local local_player = Player.GetPlayer("Multi0")
			local objective = local_player.AddPrimaryObjective("Measurements finished")
			local_player.MarkFailedObjective(objective)
			return
		end
		Trigger.AfterDelay(25, function() Sample(tick + 25) end)
	end
	Trigger.AfterDelay(50, function() Sample(0) end)
end
