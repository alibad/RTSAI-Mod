--[[
   Copyright (c) The OpenRA Developers and Contributors
   This file is part of OpenRA, which is free software. It is made
   available to you under the terms of the GNU General Public License
   as published by the Free Software Foundation, either version 3 of
   the License, or (at your option) any later version. For more
   information, see COPYING.
]]

-- Lifeline Road: Orion Group closes a relief road. Nobody fires on a civilian: a convoy stops while Orion is near it
-- and drives on once the road is clear. What can be lost is time, and the coast command's own buildings.

ReliefPath = { PortGate.Location, ShoreRoad.Location, FordRoad.Location, HillRoad.Location,
	PassRoad.Location, GateRoad.Location, AidPoint.Location }
EvacuationPath = { GateRoad.Location, PassRoad.Location, HillRoad.Location, FordRoad.Location,
	ShoreRoad.Location, PortGate.Location, PortEntry.Location }

DifficultySettings =
{
	easy = { RequiredTrucks = 1, GroupSize = 3, AllowedExposed = 2, ReliefTime = 18 * 60, EvacuationTime = 33 * 60 },
	normal = { RequiredTrucks = 2, GroupSize = 5, AllowedExposed = 1, ReliefTime = 12 * 60, EvacuationTime = 22 * 60 },
	hard = { RequiredTrucks = 2, GroupSize = 7, AllowedExposed = 0, ReliefTime = 576, EvacuationTime = 1056 }
}

HoldDistance = WDist.FromCells(6)
SweepRadius = WDist.FromCells(9)
SweepTime = 120
FirstRaid = 270
RaidInterval = 180

Finished = false
Convoy = nil

PlayRadio = function(message, speaker, file)
	if file then
		Media.PlaySound(file)
	end

	Media.DisplayMessage(UserInterface.GetFluentMessage(message), UserInterface.GetFluentMessage(speaker))
end

SendGroup = function(entry, target, hunt)
	local types = { "e1", "3tnk", "e1", "e3", "e1", "e3", "3tnk" }
	for i = 1, Settings.GroupSize do
		local unit = Actor.Create(types[i], true,
			{ Owner = Orion, Location = entry.Location + CVec.New(i % 3, math.floor(i / 3)) })
		unit.AttackMove(target.Location, 2)
		if hunt then
			Trigger.OnIdle(unit, unit.Hunt)
		end
	end
end

SendRaid = function()
	if Finished then
		return
	end

	SendGroup(WestEntry, CoastRadar, true)
	Trigger.AfterDelay(DateTime.Seconds(RaidInterval), SendRaid)
end

RoadBlocked = function(truck)
	return #Map.ActorsInCircle(truck.CenterPosition, HoldDistance, function(actor)
		return actor.Owner == Orion and not actor.IsDead and actor.HasProperty("Health") and actor.Type ~= "camera"
	end) > 0
end

StartConvoy = function(entry, offset, path, stage)
	Convoy = { Trucks = { }, Path = path, Stage = stage, Delivered = 0, Held = false }
	for i = 0, 2 do
		local truck = Actor.Create("truk", true, { Owner = Civilians, Location = entry.Location + offset * i })
		Convoy.Trucks[i + 1] = { Actor = truck, Step = 1 }
	end
end

-- The whole convoy waits when Orion is near any of its trucks.
UpdateConvoy = function()
	if not Convoy or Finished then
		return
	end

	local convoy = Convoy
	local blocked = Utils.Any(convoy.Trucks, function(truck) return RoadBlocked(truck.Actor) end)
	if blocked ~= convoy.Held then
		convoy.Held = blocked
		PlayRadio(blocked and "radio-road-blocked" or "radio-road-clear", "port-control")
	end

	local driving = { }
	Utils.Do(convoy.Trucks, function(truck)
		if blocked then
			if not truck.Actor.IsIdle then
				truck.Actor.Stop()
			end

			driving[#driving + 1] = truck
			return
		end

		local last = truck.Step == #convoy.Path
		local offset = truck.Actor.Location - convoy.Path[truck.Step]
		if math.max(math.abs(offset.X), math.abs(offset.Y)) <= 2 then
			if last then
				convoy.Delivered = convoy.Delivered + 1
				truck.Actor.Destroy()
				return
			end

			truck.Step = truck.Step + 1
			truck.Actor.Stop()
		end

		if truck.Actor.IsIdle then
			truck.Actor.Move(convoy.Path[truck.Step], 1)
		end

		driving[#driving + 1] = truck
	end)
	convoy.Trucks = driving

	if convoy.Delivered >= Settings.RequiredTrucks and not convoy.Complete then
		convoy.Complete = true
		if convoy.Stage == "relief" then
			ReliefDelivered()
		else
			EvacuationHome()
		end
	end
end

ReliefDelivered = function()
	Tidebreakers.MarkCompletedObjective(DeliverReliefObjective)

	-- With the supplies in, Orion closes the road again, in two places, for the way home.
	SendGroup(NorthEntry, PassRoad)
	SendGroup(EastEntry, FordRoad)
	Trigger.AfterDelay(DateTime.Seconds(45), function()
		if Finished then
			return
		end

		Utils.Do(Convoy.Trucks, function(truck) truck.Actor.Destroy() end)
		StartConvoy(AidPoint, CVec.New(1, -1), EvacuationPath, "evacuation")
		PlayRadio("radio-hodeidah-evac-ar", "coast-command", "redsea-hodeidah-evac-ar.wav")
	end)
end

EvacuationHome = function()
	Finished = true
	UserInterface.SetMissionText("")
	PlayRadio("radio-hodeidah-secure-ar", "coast-command", "redsea-hodeidah-secure-ar.wav")
	Tidebreakers.MarkCompletedObjective(ProtectObjective)
	Tidebreakers.MarkCompletedObjective(EvacuationObjective)
end

Lose = function(objective, message)
	if Finished then
		return
	end

	Finished = true
	UserInterface.SetMissionText("")
	PlayRadio(message, "coast-command")
	Tidebreakers.MarkFailedObjective(objective)
end

EvaluateSweep = function()
	if Finished then
		return
	end

	SweepCentre.RevokeCondition(SweepRing)
	local exposed = Map.ActorsInCircle(SweepCentre.CenterPosition, SweepRadius, function(actor)
		return actor.Owner == Tidebreakers and not actor.IsDead and actor.HasProperty("Move")
			and actor.HasProperty("AttackMove") and actor.Type ~= "harv"
	end)

	if #exposed <= Settings.AllowedExposed then
		Tidebreakers.MarkCompletedObjective(DisperseObjective)
		return
	end

	Tidebreakers.MarkFailedObjective(DisperseObjective)
	PlayRadio("radio-hodeidah-strike-en", "surveillance-net", "redsea-hodeidah-strike-en.wav")
	Trigger.AfterDelay(DateTime.Seconds(10), function()
		if not Finished then
			SendGroup(WestEntry, CoastRadar, true)
		end
	end)
end

UpdateMissionText = function()
	if Finished then
		return
	end

	local evacuation = Tidebreakers.IsObjectiveCompleted(DeliverReliefObjective)
	local left = (evacuation and Settings.EvacuationTime or Settings.ReliefTime) - math.floor(DateTime.GameTime / DateTime.Seconds(1))
	if left <= 0 then
		Lose(evacuation and EvacuationObjective or DeliverReliefObjective, "radio-too-late")
		return
	end

	local waiting = evacuation and Convoy.Stage == "relief"
	local text = (evacuation and "mission-text-evac" or "mission-text-relief") .. (Convoy and Convoy.Held and not waiting and "-blocked" or "")
	UserInterface.SetMissionText(UserInterface.GetFluentMessage(text,
	{
		["delivered"] = Convoy and not waiting and Convoy.Delivered or 0,
		["required"] = Settings.RequiredTrucks,
		["time"] = string.format("%d:%02d", math.floor(left / 60), left % 60)
	}), Tidebreakers.Color)
end

WorldLoaded = function()
	Tidebreakers = Player.GetPlayer("Tidebreakers")
	Orion = Player.GetPlayer("Orion Group")
	Civilians = Player.GetPlayer("Civilians")
	Settings = DifficultySettings[Map.LobbyOptionOrDefault("difficulty", "normal")]

	InitObjectives(Tidebreakers)
	ProtectObjective = AddPrimaryObjective(Tidebreakers, "protect-coast-command")
	DeliverReliefObjective = AddPrimaryObjective(Tidebreakers, "deliver-relief-supplies")
	EvacuationObjective = AddPrimaryObjective(Tidebreakers, "bring-evacuation-home")
	DisperseObjective = AddSecondaryObjective(Tidebreakers, "disperse-mobile-forces")

	Utils.Do({ CoastalClinic, FisheriesDepot, AidDepot }, function(actor) actor.GrantCondition("sheltered") end)
	SweepRing = SweepCentre.GrantCondition("sweep")

	-- The coordination desk's picture: the three roadblocks.
	Utils.Do({ FordGun, PassGun, GateGun }, function(gun)
		Actor.Create("camera", true, { Owner = Tidebreakers, Location = gun.Location })
	end)

	Trigger.OnAnyKilled({ TideConyard, CoastRadar, PortControl }, function()
		Lose(ProtectObjective, "radio-coast-command-lost")
	end)

	Trigger.AfterDelay(DateTime.Seconds(8), function()
		StartConvoy(PortEntry, CVec.New(1, 0), ReliefPath, "relief")
		PlayRadio("radio-hodeidah-relief-en", "port-control", "redsea-hodeidah-relief-en.wav")
	end)
	Trigger.AfterDelay(DateTime.Seconds(SweepTime - 15), function()
		PlayRadio("radio-hodeidah-sweep-ar", "surveillance-net", "redsea-hodeidah-sweep-ar.wav")
	end)
	Trigger.AfterDelay(DateTime.Seconds(SweepTime), EvaluateSweep)
	Trigger.AfterDelay(DateTime.Seconds(FirstRaid), SendRaid)

	Camera.Position = PortCamera.CenterPosition
	PlayRadio("radio-hodeidah-opening-ar", "coast-command", "redsea-hodeidah-opening-ar.wav")
end

Tick = function()
	if DateTime.GameTime % 10 == 0 then
		UpdateConvoy()
	end

	if DateTime.GameTime % DateTime.Seconds(1) == 0 then
		UpdateMissionText()
	end
end
