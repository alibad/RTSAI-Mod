--[[
Missile-defence measurements, installed into a disposable copy of the blank map by tools/missile-defense.py.

Each trial puts a huge-health target for player DefB, one to three launchers for player AtkA just inside their
range with a spotter that shows them the target, and (unless it is the undefended baseline) one defender two
cells behind the target. A trial may name its own target instead: the stand-in that carries active protection
itself. Defenders hold fire, so only interception and jamming are measured, never a defender shooting a launcher. The launchers are ordered onto the target and the trial records how much damage arrived
in a fixed window. Twelve trials run at once, far enough apart that no defender reaches a neighbour's rockets;
then the field is cleared for the next twelve.

Output in lua.log: "PD|<id>|<damage>|<launchers alive>|<defender alive>" per trial, then "PD|done".
]]

local Trials = { __TRIALS__ }
local Window = __WINDOW__
local Us = { 20, 48, 76, 104 }
local Vs = { 30, 72, 114 }

DEBUG = __DEBUG__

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
		print("PDERR|create|" .. actorType .. "|" .. tostring(actor))
		return nil
	end
	return actor
end

local RunRound

local function Finish()
	print("PD|done")
	local local_player = Player.GetPlayer("Multi0")
	local objective = local_player.AddPrimaryObjective("Measurements finished")
	local_player.MarkFailedObjective(objective)
end

RunRound = function(first)
	if Trials[first] == nil then
		Finish()
		return
	end

	local live = { }
	local spawned = { }
	for slot = 0, 11 do
		local trial = Trials[first + slot]
		if trial ~= nil then
			local u, v = Us[slot % 4 + 1], Vs[math.floor(slot / 4) + 1]
			local target = Create(B, trial.target, u, v, Angle.East)
			if target ~= nil and target.HasProperty("Stance") then
				target.Stance = "HoldFire"
			end
			-- Launchers out-range their own sight: a spotter shows them the target, as a scout would.
			local spotter = Create(A, "camera", u + 1, v + 3, Angle.East)
			if spotter ~= nil then
				spawned[#spawned + 1] = spotter
			end
			local defender = nil
			if trial.defender ~= "" then
				defender = Create(B, trial.defender, u - 2, v, Angle.East)
				if defender ~= nil and defender.HasProperty("Stance") then
					defender.Stance = "HoldFire"
				end
			end
			-- Pure +u is a diagonal in cells: du map columns are du * 1.414 cells.
			local du = math.max(3, math.floor(trial.dist / 1.4142 + 0.5))
			local launchers = { }
			for i = 0, trial.count - 1 do
				local launcher = Create(A, trial.attacker, u + du, v + 4 * i - 2 * (trial.count - 1), Angle.West)
				if launcher ~= nil then
					if launcher.HasProperty("Stance") then
						launcher.Stance = "HoldFire"
					end
					launchers[#launchers + 1] = launcher
					spawned[#spawned + 1] = launcher
				end
			end
			if target ~= nil then
				spawned[#spawned + 1] = target
			end
			if defender ~= nil then
				spawned[#spawned + 1] = defender
			end
			live[#live + 1] = { trial = trial, target = target, defender = defender, launchers = launchers }
		end
	end

	-- A site finishes its build-up before it can fire or intercept: give every trial the same two seconds.
	Trigger.AfterDelay(50, function()
		for _, t in ipairs(live) do
			for _, launcher in ipairs(t.launchers) do
				if not launcher.IsDead and t.target ~= nil and launcher.HasProperty("Attack") then
					launcher.Attack(t.target, false, true)
				end
				if DEBUG and t.target ~= nil then
					print("PDDBG|" .. t.trial.id .. "|attack=" .. tostring(launcher.HasProperty("Attack")) .. "|at=" .. tostring(launcher.Location)
						.. "|target=" .. tostring(t.target.Location) .. "|hp=" .. tostring(t.target.Health) .. "/" .. tostring(t.target.MaxHealth)
						.. "|owner=" .. launcher.Owner.InternalName .. ">" .. t.target.Owner.InternalName)
				end
			end
		end
	end)

	Trigger.AfterDelay(50 + Window, function()
		for _, t in ipairs(live) do
			local damage = -1
			if t.target ~= nil and not t.target.IsDead then
				damage = t.target.MaxHealth - t.target.Health
			end
			local alive = 0
			for _, launcher in ipairs(t.launchers) do
				if not launcher.IsDead then
					alive = alive + 1
				end
			end
			local defended = (t.defender ~= nil and not t.defender.IsDead) and 1 or 0
			print(table.concat({ "PD", t.trial.id, tostring(damage), tostring(alive), tostring(defended) }, "|"))
		end
		for _, actor in ipairs(spawned) do
			if not actor.IsDead and actor.IsInWorld then
				actor.Destroy()
			end
		end
		-- Rockets still in the air land on nothing; wait for them before the next twelve.
		Trigger.AfterDelay(125, function() RunRound(first + 12) end)
	end)
end

WorldLoaded = function()
	A = Player.GetPlayer("AtkA")
	B = Player.GetPlayer("DefB")
	-- Sites pause without power: both sides get plenty, far from every trial.
	for i = 0, 7 do
		Create(A, "gapowr", 6 + 3 * i, 142, Angle.East)
		Create(B, "gapowr", 100 + 3 * i, 142, Angle.East)
	end
	Trigger.AfterDelay(25, function() RunRound(1) end)
end
