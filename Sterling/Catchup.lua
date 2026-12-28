-- Sterling Quest Sync: catch-up plans and quest sharing hints, built on Questie's database.
--   partner = a name, or several with a + between them (S.CatchupJoin): every quest at least one of them did
--   S.CatchupZones(partner)        zones where they finished (or hold) quests you haven't done
--   S.CatchupPlan(partner, zone)   those quests grouped: ready / in your log / locked behind a quest / level / not for you
--   S.CatchupStart(partner, zone)  turns the plan into a Path (pick-ups, then turn-ins)
--   S.CatchupNext()                where to go once that path is finished
--   S.ALL_ZONES as the zone        one path through every zone, worked out over a few frames
--   S.ShareCandidates(partner)     what they could share with you, and you with them, when grouped
local ADDON, S = ...
local msg = S.msg

---------------------------------------------------------------------------
-- Questie access (everything through pcall; Questie may be missing or not ready yet)
---------------------------------------------------------------------------
local function mod(name)
    if type(QuestieLoader) ~= "table" or not QuestieLoader.ImportModule then return nil end

    local ok, m = pcall(QuestieLoader.ImportModule, QuestieLoader, name)

    if ok and type(m) == "table" then return m end
end

local function qdb() local db = mod("QuestieDB"); if db and db.QueryQuestSingle then return db end end
function S.HasQuestie() return qdb() ~= nil end

-- One field of a quest from Questie's database (nil when Questie isn't there)
local function Q(qid, key)
    local db = qdb(); if not db then return nil end
    local ok, v = pcall(db.QueryQuestSingle, qid, key)

    if ok then return v end
end

-- One field of an NPC from Questie's database
local function NPC(id, key)
    local db = qdb(); if not (db and db.QueryNPCSingle) then return nil end
    local ok, v = pcall(db.QueryNPCSingle, id, key); if ok then return v end
end

-- One field of a world object from Questie's database
local function OBJ(id, key)
    local db = qdb(); if not (db and db.QueryObjectSingle) then return nil end
    local ok, v = pcall(db.QueryObjectSingle, id, key); if ok then return v end
end

-- Test mode: Questie's own checks read your real character, so judge by the made-up done list instead
local function testMissing(qid)
    local pre = Q(qid, "preQuestSingle"); local grp = Q(qid, "preQuestGroup")

    if type(pre) == "table" and #pre > 0 then
        local any = false

        for _, preQid in ipairs(pre) do if S.IsFlaggedDone(preQid) then any = true end end

        if not any then return pre[1] end
    end

    if type(grp) == "table" then for _, preQid in ipairs(grp) do if preQid > 0 and not S.IsFlaggedDone(preQid) then return preQid end end end
end

-- Can you pick this quest up now? (Questie's own check; test mode judges by prerequisites only)
local function doable(qid)
    if S.testMode then return testMissing(qid) == nil end

    local db = qdb(); if not (db and db.IsDoable) then return nil end
    local ok, v = pcall(db.IsDoable, qid); if ok then return v and true or false end
end

-- Questie's brief reason a quest isn't available to you ("Unavailable: Profession missing"), and its state.
-- Questie 12.21 (the Forever build) takes (questId, returnText, returnBrief, withRequirements), older ones (questId, debugPrint, returnText,
-- returnBrief): true, true, true gets the brief text from both. With returnText false, 12.21 gives "".
local function whyNot(qid)
    if S.testMode then return testMissing(qid) and "Unavailable: Incomplete pre-quest" or "Available" end

    local db = qdb(); if not (db and db.IsDoableVerbose) then return nil end
    local ok, text, _, state = pcall(db.IsDoableVerbose, qid, true, true, true)

    if ok then return text, state end
end

-- The world map (uiMapID) for one of Questie's zone ids
local function uiMapFor(areaId)
    local zone = mod("ZoneDB")

    if not (zone and zone.GetUiMapIdByAreaId and areaId) then return nil end

    -- 0 = an area Questie keeps off the map, like Deeprun Tram
    local ok, v = pcall(zone.GetUiMapIdByAreaId, zone, areaId); if ok and v ~= 0 then return v end
end

-- The zone a sub-area belongs to, so caves and towns group with their zone
local function parentZone(areaId)
    local zone = mod("ZoneDB")

    if not (zone and zone.GetParentZoneId and areaId) then return areaId end

    local ok, v = pcall(zone.GetParentZoneId, zone, areaId); if ok and v then return v end

    return areaId
end

-- A map's name from the game, if it has one
local function mapName(uiMap)
    if uiMap and C_Map and C_Map.GetMapInfo then local ok, info = pcall(C_Map.GetMapInfo, uiMap); if ok and info and info.name then return info.name end end

    return nil
end

-- A name for an area with no world map of its own (dungeons, class or event quest groups):
-- Questie's zone names first (it also says which are dungeons), then the game's area table,
-- then Questie's quest categories (negative ids, like Hunter or Seasonal).
local function areaName(areaId)
    local l = mod("l10n")

    if l and type(l.zoneLookup) == "table" then
        for cont, list in pairs(l.zoneLookup) do
            local n = type(list) == "table" and list[areaId]

            if type(n) == "string" and n ~= "" then return n .. (cont == 9 and " (dungeon)" or "") end
        end
    end

    if C_Map and C_Map.GetAreaInfo and areaId and areaId > 0 then
        local ok, n = pcall(C_Map.GetAreaInfo, areaId); if ok and type(n) == "string" and n ~= "" then return n end
    end

    if l and type(l.questCategoryLookup) == "table" then
        local n = l.questCategoryLookup[areaId]; if type(n) == "string" and n ~= "" then return n .. " quests" end
    end

    return nil
end

S.CatchupAreaName = areaName

-- What the zone list calls an area
function S.CatchupZoneName(areaId) return mapName(uiMapFor(areaId)) or areaName(areaId) or ("Zone " .. areaId) end

local function name(qid) return S.QuestName(qid) end

-- The entrance of a dungeon, as { map =, x =, y =, dungeon = its area id }; nil when the area isn't one. Questie puts what's
-- inside a dungeon at -1, -1.
local function entrance(area)
    local zone = mod("ZoneDB")

    if not (area and zone and zone.GetDungeonLocation) then return nil end

    area = parentZone(area)

    local ok, doors = pcall(zone.GetDungeonLocation, zone, area)
    local door = ok and type(doors) == "table" and doors[1]
    local map = type(door) == "table" and door[2] and door[3] and uiMapFor(door[1])

    return map and { map = map, x = door[2], y = door[3], dungeon = area } or nil
end

-- The entrance of the dungeon a list of spawns is in, for spawns without a spot on a world map. The lowest area id when
-- there are more.
local function inDungeon(spawns)
    local best

    for area, list in pairs(spawns) do
        local door = type(area) == "number" and type(list) == "table" and #list > 0 and entrance(area)

        if door and (not best or door.dungeon < best.dungeon) then best = door end
    end

    return best
end

-- Where an NPC ("npc") or object ("object") is: its name, its first spawn (areaId, x, y, map), every spawn in that zone,
-- and for an NPC that walks about, Questie's paths there. nil when Questie doesn't know it.
local function place(kind, id)
    local fetch = kind == "npc" and NPC or OBJ
    local nm = fetch(id, "name")

    if not nm then return nil end

    local loc = { kind = kind, id = id, name = nm, spawns = {}, paths = {} }
    local spawns = fetch(id, "spawns")

    if type(spawns) == "table" then
        for a, list in pairs(spawns) do
            if type(list) == "table" and list[1] and list[1][1] and list[1][1] > 0 then loc.area, loc.x, loc.y = a, list[1][1], list[1][2]; break end
        end
    end

    loc.map = uiMapFor(loc.area)

    local door = not loc.map and type(spawns) == "table" and inDungeon(spawns)

    -- in a dungeon: its entrance
    if door then loc.area, loc.x, loc.y, loc.map, loc.dungeon = door.dungeon, door.x, door.y, door.map, door.dungeon; loc.spawns = { { x = door.x, y = door.y } } return loc end
    if not loc.area then return loc end

    for _, point in ipairs(spawns[loc.area]) do if point[1] and point[1] > 0 then loc.spawns[#loc.spawns + 1] = { x = point[1], y = point[2] } end end

    local ways = kind == "npc" and NPC(id, "waypoints")
    local list = type(ways) == "table" and ways[loc.area]

    for _, path in ipairs(type(list) == "table" and list or {}) do
        local points = {}

        for _, point in ipairs(type(path) == "table" and path or {}) do
            if type(point) == "table" and point[1] and point[1] > 0 then points[#points + 1] = { x = point[1], y = point[2] } end
        end

        if #points > 1 then loc.paths[#loc.paths + 1] = points end
    end

    return loc
end

-- Where a quest starts / ends: the NPC, else the object (see place)
local function spot(by)
    if type(by) ~= "table" then return nil end

    local npcs, objs = by[1], by[2]
    local npcId = type(npcs) == "table" and npcs[1]
    local objId = type(objs) == "table" and objs[1]

    return (npcId and place("npc", npcId)) or (objId and place("object", objId)) or nil
end

-- An item's name: Questie's, else the game's, else nil
local function itemName(id)
    local db = qdb()

    if db and db.QueryItemSingle then
        local ok, nm = pcall(db.QueryItemSingle, id, "name")

        if ok and type(nm) == "string" and nm ~= "" then return nm end
    end

    if C_Item and C_Item.GetItemNameByID then
        local ok, nm = pcall(C_Item.GetItemNameByID, id)

        if ok and type(nm) == "string" and nm ~= "" then return nm end
    end
end

function S.PrereqSpot(qid) return spot(Q(qid, "startedBy")) end
function S.QuestieNPC(id, key) return NPC(id, key) end

-- Where a quest starts and ends: { pickup = place, turnin = place }. A quest an item starts has pickup = { kind = "item", name = }.
function S.QuestLocations(qid)
    local by = Q(qid, "startedBy")
    local out = { pickup = spot(by), turnin = spot(Q(qid, "finishedBy")) }
    local items = type(by) == "table" and by[3]

    if not out.pickup and type(items) == "table" and items[1] then out.pickup = { kind = "item", id = items[1], name = itemName(items[1]) or "an item" } end

    return out
end

-- A quest's levels and chain for the details window: { level = needed, qlevel = its own, before = "A or B" (earlier quests you
-- still need: any one of preQuestSingle, all of preQuestGroup), after = the next quest's name }
function S.QuestFacts(qid)
    local facts = { level = Q(qid, "requiredLevel") or 0, qlevel = Q(qid, "questLevel") or 0 }
    local pre, grp = Q(qid, "preQuestSingle"), Q(qid, "preQuestGroup")
    local names, doneOne = {}, false

    for _, preQid in ipairs(type(pre) == "table" and pre or {}) do
        if preQid > 0 then if S.IsFlaggedDone(preQid) then doneOne = true else names[#names + 1] = name(preQid) end end
    end

    if #names > 0 and not doneOne then facts.before = table.concat(names, " or ") end

    names = {}

    for _, preQid in ipairs(type(grp) == "table" and grp or {}) do if preQid > 0 and not S.IsFlaggedDone(preQid) then names[#names + 1] = name(preQid) end end

    if #names > 0 then facts.before = (facts.before and (facts.before .. ", ") or "") .. table.concat(names, ", ") end

    local nextId = Q(qid, "nextQuestInChain")

    if type(nextId) == "number" and nextId > 0 then facts.after = name(nextId) end

    return facts
end

-- A place as text: "Warden Tal, Riverglades, Westwind Camp (40, 60)". The town or cave comes from the game, where it has a
-- map of its own at that spot.
function S.SpotText(sp)
    if not sp then return nil end

    local parts = { sp.name }
    local zone = (sp.map and mapName(sp.map)) or (sp.area and areaName(sp.area))

    if sp.dungeon then return ("%s, %s, entrance in %s (%.0f, %.0f)"):format(sp.name, S.CatchupZoneName(sp.dungeon), zone or "another zone", sp.x, sp.y) end
    if zone then parts[#parts + 1] = zone end
    if sp.map and sp.x and C_Map and C_Map.GetMapInfoAtPosition then
        local ok, info = pcall(C_Map.GetMapInfoAtPosition, sp.map, sp.x / 100, sp.y / 100)
        local sub = ok and type(info) == "table" and info.mapID ~= sp.map and info.name

        if type(sub) == "string" and sub ~= "" and sub ~= zone then parts[#parts + 1] = sub end
    end

    return table.concat(parts, ", ") .. (sp.x and (" (%.0f, %.0f)"):format(sp.x, sp.y) or "")
end

-- Zone key for a quest: the parent area id from zoneOrSort, else the quest giver's zone. nil = unknown.
local function zoneOf(qid)
    local zone = Q(qid, "zoneOrSort")

    if type(zone) == "number" and zone > 0 then return parentZone(zone) end

    local s = spot(Q(qid, "startedBy"))

    if s and s.area then return parentZone(s.area) end

    return nil
end

-- The name of the zone a quest is listed under, or nil
local function zoneName(qid)
    local area = zoneOf(qid)

    return area and (mapName(uiMapFor(area)) or areaName(area)) or nil
end

-- Test mode only: real Horde-or-shared quest ids from Questie, by zone. all = every quest in that zone,
-- otherwise up to `few` per zone, levels `maxLvl` and under. Returns { [areaId] = { qid, ... } }.
function S.TestQuestPicks(zones, few, maxLvl)
    local out = {}

    if not S.HasQuestie() then return out end

    local want = {}

    for area, all in pairs(zones) do want[area] = all; out[area] = {} end

    -- Is a quest open to Horde races? Questie stores races as bit flags
    local function horde(r)   -- Orc 2, Undead 16, Tauren 32, Troll 128
        if not r or r == 0 then return true end

        for _, b in ipairs({ 2, 16, 32, 128 }) do if math.floor(r / b) % 2 == 1 then return true end end

        return false
    end

    for qid = 1, 12000 do
        local zone = Q(qid, "zoneOrSort")

        if type(zone) == "number" and zone > 0 then
            local area = parentZone(zone)
            local all = want[area]

            if all ~= nil and (all or #out[area] < few) then
                local lvl = Q(qid, "requiredLevel") or 0

                if horde(Q(qid, "requiredRaces")) and (all or lvl <= maxLvl) then out[area][#out[area] + 1] = qid end
            end
        end
    end

    return out
end

---------------------------------------------------------------------------
-- Catch-up: quests a partner has done (or holds) that you haven't
---------------------------------------------------------------------------
local cache = {}

-- Several partners at once go by one name, "Ann+Bea", wherever a partner's name goes: no character has a + in its name.
-- Their quests put together, by that name: { stamp =, snap = }
local together = {}

-- The partners behind a name whose quests are here, in alphabetical order
function S.CatchupMembers(who)
    local out = {}

    for one in (who or ""):gmatch("[^+]+") do if S.snaps[one] then out[#out + 1] = one end end

    return out
end

-- The name for these partners together, or nil for nobody
function S.CatchupJoin(names)
    table.sort(names)

    return #names > 0 and table.concat(names, "+") or nil
end

-- Is this more than one partner?
local function several(who) return who ~= nil and who:find("+", 1, true) ~= nil and #S.CatchupMembers(who) > 1 end

-- What to call them: a partner's name, or "3 partners"
function S.CatchupLabel(who)
    local members = S.CatchupMembers(who)

    return #members > 1 and #members .. " partners" or S.PartnerLabel(members[1] or who)
end

-- A partner's quests. For several: every quest at least one of them has done or holds.
local function snapOf(who)
    local members = S.CatchupMembers(who)

    if #members < 2 then return S.snaps[members[1]] end

    local stamp = {}

    for i, one in ipairs(members) do stamp[i] = one .. ":" .. tostring(S.snaps[one]) .. ":" .. (S.snaps[one].seq or 0) end

    stamp = table.concat(stamp, "+")

    local known = together[who]

    if known and known.stamp == stamp then return known.snap end

    local snap = { completed = {}, log = {}, seq = stamp }

    for _, one in ipairs(members) do
        for qid in pairs(S.snaps[one].completed or {}) do snap.completed[qid] = true end
        for qid, quest in pairs(S.snaps[one].log or {}) do snap.log[qid] = snap.log[qid] or quest end
    end

    together[who] = { stamp = stamp, snap = snap }

    return snap
end

-- Which of these partners did a quest: { { name =, how = "done" or "log" }, ... }
function S.CatchupDoers(who, qid)
    local out = {}

    for _, one in ipairs(S.CatchupMembers(who)) do
        local snap = S.snaps[one]
        local how = (snap.completed and snap.completed[qid] and "done") or (snap.log and snap.log[qid] and "log") or nil

        if how then out[#out + 1] = { name = one, how = how } end
    end

    return out
end

-- The name of each of these partners in a letter: { [name] = "B" }. Two when they start with the same one: "Be", "Br".
function S.CatchupInitials(who)
    local out, same = {}, {}

    for _, one in ipairs(S.CatchupMembers(who)) do
        local letters = {}

        for letter in S.PartnerLabel(one):gsub("[%s%p]", ""):gmatch("[%z\1-\127\194-\244][\128-\191]*") do letters[#letters + 1] = letter end

        letters[1] = (letters[1] or "?"):upper(); letters.name = one
        same[letters[1]] = same[letters[1]] or {}

        table.insert(same[letters[1]], letters)
    end

    for first, list in pairs(same) do
        local longest = 0

        for i, letters in ipairs(list) do longest = math.max(longest, #letters); out[letters.name] = #list > 1 and first .. i or first end

        -- the first letter further on that tells them all apart
        for k = 2, #list > 1 and longest or 0 do
            local taken, count = {}, 0

            for _, letters in ipairs(list) do local letter = letters[k] or ""; if not taken[letter] then taken[letter] = true; count = count + 1 end end

            if count == #list then
                for _, letters in ipairs(list) do out[letters.name] = first .. (letters[k] or "") end

                break
            end
        end
    end

    return out
end

-- Chooses who to catch up to on the Catch-up tab, and keeps it for the next time you log in
function S.CatchupPick(who) S.catchupWho = who; SterlingQuestDB.catchupWho = who end

-- Forgets the lists of groups of partners that aren't looked at or followed any more: there are many ways to tick them
local function forgetGroups(but)
    local followed = SterlingQuestDB.catchup and SterlingQuestDB.catchup.who

    for _, known in ipairs({ cache, together }) do
        for who in pairs(known) do if who:find("+", 1, true) and who ~= but and who ~= followed then known[who] = nil end end
    end
end

-- A cheap fingerprint of your finished quests and your log, so the zone list is only rebuilt when they change. Handing a
-- quest in moves it from one to the other, so they're counted apart.
local function myStamp()
    local done, doneIds, held, heldIds, ready = 0, 0, 0, 0, 0

    for qid in pairs(S.completed or {}) do done, doneIds = done + 1, doneIds + qid end
    for qid, entry in pairs(S.log or {}) do held, heldIds, ready = held + 1, heldIds + qid, ready + (entry.complete and qid or 0) end

    return table.concat({ done, doneIds, held, heldIds, ready }, "/")
end

-- Asks one of the game's functions for a grey range: a number of levels, or nil
local function askRange(fn, unit)
    if type(fn) ~= "function" then return nil end

    local ok, range = pcall(fn, unit)

    if ok and type(range) == "number" and range > 0 then return range end
end

-- How many levels under you a quest can be before the game shows it grey, or nil when the client doesn't say.
-- WoW Forever has it as C_QuestLog.GetTrivialRange, other clients under one of the other names.
local function greyRange()
    return askRange(C_QuestLog and C_QuestLog.GetTrivialRange) or askRange(UnitQuestTrivialLevelRange, "player") or askRange(GetQuestGreenRange, "player")
end

-- Is this quest grey for you? No when Questie doesn't know its level (or it scales with yours).
local function isGrey(qid, myLevel, range)
    local level = Q(qid, "questLevel")

    return type(level) == "number" and level > 0 and myLevel - level > range
end

-- The levels of these quests: the lowest, the highest and the one nearest yours. nil when Questie knows none (or they all scale).
local function levelSpan(quests, myLevel)
    local low, high, near

    for _, qid in ipairs(quests) do
        local level = Q(qid, "questLevel")

        if type(level) == "number" and level > 0 then
            low, high = math.min(low or level, level), math.max(high or level, level)

            local off, best = math.abs(level - myLevel), near and math.abs(near - myLevel)

            if not best or off < best or (off == best and level < near) then near = level end
        end
    end

    return low and { low = low, high = high, near = near } or nil
end

-- A quest level in the game's difficulty colour, as "|cffrrggbb": red, orange, yellow, green or grey, like the quest log.
-- The game's GetQuestDifficultyColor when it has one, else the same steps with its grey range. nil for no level (scales).
function S.QuestLevelColor(level)
    if type(level) ~= "number" or level <= 0 then return nil end

    local color

    if type(GetQuestDifficultyColor) == "function" then
        local ok, c = pcall(GetQuestDifficultyColor, level)

        if ok and type(c) == "table" and type(c.r) == "number" then color = c end
    end

    if not color then
        local diff, range = level - (UnitLevel("player") or 0), greyRange()

        if diff >= 5 then color = { r = 1, g = .1, b = .1 }
        elseif diff >= 3 then color = { r = 1, g = .5, b = .25 }
        elseif diff >= -2 then color = { r = 1, g = .82, b = 0 }
        elseif not range or -diff <= range then color = { r = .25, g = .75, b = .25 }
        else color = { r = .5, g = .5, b = .5 } end
    end

    return ("|cff%02x%02x%02x"):format(math.floor(color.r * 255 + .5), math.floor(color.g * 255 + .5), math.floor(color.b * 255 + .5))
end

-- Marks the listed quests this one needs first, all the way up its chain. Every quest of preQuestGroup is needed;
-- any one of preQuestSingle will do, so none of those once you've done one.
local function markNeeded(qid, listed, needed, depth)
    if depth > 30 then return end

    local grp, pre = Q(qid, "preQuestGroup"), Q(qid, "preQuestSingle")
    local wants = {}

    if type(grp) == "table" then for _, preQid in ipairs(grp) do wants[#wants + 1] = preQid end end
    if type(pre) == "table" then
        local doneOne = false

        for _, preQid in ipairs(pre) do if preQid > 0 and S.IsFlaggedDone(preQid) then doneOne = true end end

        if not doneOne then for _, preQid in ipairs(pre) do wants[#wants + 1] = preQid end end
    end

    for _, preQid in ipairs(wants) do
        if preQid > 0 and listed[preQid] and not needed[preQid] then
            needed[preQid] = true

            markNeeded(preQid, listed, needed, depth + 1)
        end
    end
end

-- Zones: { { key=areaId, name=, map=uiMapId, quests={qid,...}, count= }, ... } sorted by name
function S.CatchupZones(partner)
    local snap = snapOf(partner)

    if not snap then return {} end
    if not S.HasQuestie() then return nil end

    S.Refresh()

    local hideGrey, hideUnavailable = S.Opt("catchupHideGrey", false), S.Opt("catchupHideUnavailable", false)
    local options = tostring(S.Opt("catchupLog", false)) .. ":" .. tostring(hideGrey) .. ":" .. tostring(hideUnavailable)
    local myLevel = UnitLevel("player") or 0
    local stamp = (snap.seq or 0) .. ":" .. myStamp() .. ":" .. myLevel .. ":" .. options
    local c = cache[partner]

    if c and c.stamp == stamp then return c.zones end

    local byZone = {}
    local range = hideGrey and greyRange()
    local reach = {}
    local listed, grey, needed = {}, {}, {}

    -- Lists one of the partner's quests, unless you've done it already or Options leave it out. Never one in your log.
    local function consider(qid)
        if S.IsFlaggedDone(qid) then return end
        if hideUnavailable and S.CatchupUnavailable(qid, reach, myLevel) then return end

        listed[qid] = true

        if range and not S.log[qid] and isGrey(qid, myLevel, range) then grey[qid] = true end
    end

    for qid in pairs(snap.completed or {}) do consider(qid) end

    -- quests they only picked up (not turned in) stay out unless you ask for them in Options
    if S.Opt("catchupLog", false) then
        for qid in pairs(snap.log or {}) do if not (snap.completed and snap.completed[qid]) then consider(qid) end end
    end

    -- a grey quest stays when a listed quest that isn't grey needs it first: the start of a long chain shows where to begin
    if next(grey) then for qid in pairs(listed) do if not grey[qid] then markNeeded(qid, listed, needed, 0) end end end

    for qid in pairs(listed) do
        local zone = (needed[qid] or not grey[qid]) and zoneOf(qid)

        if zone then
            byZone[zone] = byZone[zone] or {}
            byZone[zone][#byZone[zone] + 1] = qid
        end
    end

    local zones = {}

    for area, list in pairs(byZone) do
        local map = uiMapFor(area)

        table.sort(list)

        zones[#zones + 1] = { key = area, map = map, name = S.CatchupZoneName(area), quests = list, count = #list, levels = levelSpan(list, myLevel) }
    end

    table.sort(zones, function(a, b) return a.name < b.name end)

    forgetGroups(partner)

    cache[partner] = { stamp = stamp, zones = zones, plans = {} }

    return zones
end

-- The zone in this list you're standing in, if any. The game often reports a smaller map than the
-- zone's own (a city, a cave, a floor), so walk up the parent maps, then fall back to the zone name.
function S.CatchupHere(zones)
    if not zones then return nil end

    local byMap, byName = {}, {}

    for _, zone in ipairs(zones) do
        if zone.map then byMap[zone.map] = byMap[zone.map] or zone end

        byName[(zone.name:gsub(" %(dungeon%)$", "")):lower()] = zone
    end

    local m = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")

    for _ = 1, 6 do
        if not m or m == 0 then break end
        if byMap[m] then return byMap[m] end

        local ok, info = pcall(C_Map.GetMapInfo, m)

        if not (ok and info) then break end
        if info.name and byName[info.name:lower()] then return byName[info.name:lower()] end
        if info.mapType and info.mapType <= 2 then break end   -- continent or wider: stop climbing

        m = info.parentMapID
    end

    for _, fn in ipairs({ GetRealZoneText, GetZoneText }) do
        local n = fn and fn()

        if n and n ~= "" and byName[n:lower()] then return byName[n:lower()] end
    end

    return nil
end

---------------------------------------------------------------------------
-- Long work in slices: a path through every zone reads a thousand quests, so it's spread over frames (runJob below)
---------------------------------------------------------------------------
-- The zone key of the path through every zone
S.ALL_ZONES = "all"

-- Milliseconds of work in one frame: while you wait for a path, and while you're playing on
local SLICE, QUIET_SLICE = 8, 3
local clock = debugprofilestop or function() return GetTime() * 1000 end
local sliceEnd

-- Waits for the next frame once this frame's slice is used up. Only pauses a job; does nothing for anyone else.
local function breathe()
    if sliceEnd and clock() > sliceEnd then coroutine.yield() end
end

-- The plan for one zone. Returns { groups = { {key, title, items={...}} }, total=, theirs=, mine= }
-- item: { qid, name, state, why, after (quest name), level, giver (spot), turnin (spot), inLog }
local STATE_ORDER = { ready = 1, inlog = 2, locked = 3, level = 4, other = 5 }

-- Questie's brief reasons ("Unavailable: Exclusive quest completed") in plain words
local PLAIN = { ["exclusive quest completed"] = "another quest replaced it", ["exclusive quest in quest log"] = "you took a different quest instead",
    ["class requirement"] = "wrong class", ["race requirement"] = "wrong race", ["profession missing"] = "needs a profession", ["profession skill"] = "needs more profession skill",
    ["profession rank"] = "needs a higher profession rank", ["event inactive"] = "holiday quest, not active now", ["automatically blacklisted"] = "Questie hides this one",
    ["disabling quest is active"] = "blocked by a quest in your log", ["disabling quest already turned in"] = "blocked by a quest you finished", ["incomplete pre-quest"] = "needs an earlier quest",
    ["incomplete pre-quest group"] = "needs earlier quests", ["reputation requirement"] = "needs reputation" }
-- Questie's "Unavailable: reason" text without the prefix, for showing in the list
function S.PlainReason(text)
    if type(text) ~= "string" or text == "" then return "not available to you" end

    local r = text:gsub("^[^:]*:%s*", "")

    return PLAIN[r:lower()] or r
end

-- Questie's reasons that an earlier quest clears; any other reason it names stays after that quest is done
local PREREQ_REASONS = { ["incomplete pre-quest"] = true, ["incomplete pre-quest group"] = true }

-- Class ids by the game's class token. Questie's requiredClasses has bit 2^(id - 1) set for each class allowed.
local CLASS_IDS = { WARRIOR = 1, PALADIN = 2, HUNTER = 3, ROGUE = 4, PRIEST = 5, DEATHKNIGHT = 6, SHAMAN = 7, MAGE = 8, WARLOCK = 9, MONK = 10, DRUID = 11,
    DEMONHUNTER = 12, EVOKER = 13 }

-- Can a character of this class (a token like "DRUID") take the quest? Yes when the quest has no class limit or the class is unknown.
local function classOK(qid, classToken)
    local flags = Q(qid, "requiredClasses")
    local id = classToken and CLASS_IDS[classToken]

    if type(flags) ~= "number" or flags <= 0 or not id then return true end

    return math.floor(flags / 2 ^ (id - 1)) % 2 == 1
end

-- Can your race take the quest? Asks Questie, which knows WoW Forever's own races; yes when it can't tell.
local function raceOK(qid)
    local flags = Q(qid, "requiredRaces")

    if type(flags) ~= "number" or flags <= 0 then return true end

    local player = mod("QuestiePlayer")

    if not (player and player.HasRequiredRace) then return true end

    local ok, v = pcall(player.HasRequiredRace, flags)

    return not ok or v ~= false
end

-- Class names by token, and tokens by class id, for naming who a quest is for
local CLASS_NAMES =
{
    WARRIOR = "Warrior", PALADIN = "Paladin", HUNTER = "Hunter", ROGUE = "Rogue", PRIEST = "Priest", DEATHKNIGHT = "Death Knight", SHAMAN = "Shaman",
    MAGE = "Mage", WARLOCK = "Warlock", MONK = "Monk", DRUID = "Druid", DEMONHUNTER = "Demon Hunter", EVOKER = "Evoker"
}

local CLASS_BY_ID = {}

for token, id in pairs(CLASS_IDS) do CLASS_BY_ID[id] = token end

-- Race names by Questie's race bit (2^PlayableRaceBit, from QuestieDB.raceKeys), WoW Forever's Skyborne included
local RACE_BITS =
{
    { 1, "Human" }, { 2, "Orc" }, { 4, "Dwarf" }, { 8, "Night Elf" }, { 16, "Undead" }, { 32, "Tauren" }, { 64, "Gnome" }, { 128, "Troll" }, { 256, "Goblin" },
    { 512, "Blood Elf" }, { 1024, "Draenei" }, { 2097152, "Worgen" }, { 8388608, "Pandaren" }, { 16777216, "Pandaren" }, { 33554432, "Pandaren" },
    { 4294967296, "High Order Skyborne" }, { 8589934592, "Windshaper Skyborne" }
}

-- "Warrior only", "Hunter or Druid only", "Paladin, Priest or Mage only"; nil for no names or more than three
local function onlyText(names)
    if #names == 0 or #names > 3 then return nil end
    if #names == 1 then return names[1] .. " only" end

    return table.concat(names, ", ", 1, #names - 1) .. " or " .. names[#names] .. " only"
end

-- Who a quest is for by class, as "Warrior only", or nil when it has no class limit
local function classText(qid)
    local flags = Q(qid, "requiredClasses")

    if type(flags) ~= "number" or flags <= 0 then return nil end

    local names = {}

    for id, token in ipairs(CLASS_BY_ID) do if math.floor(flags / 2 ^ (id - 1)) % 2 == 1 then names[#names + 1] = CLASS_NAMES[token] end end

    return onlyText(names)
end

-- Who a quest is for by race, as "Alliance only" or "Night Elf only", or nil when it has no race limit (or too many to name).
-- Plain arithmetic, so the Skyborne bits past 32 work too.
local function raceText(qid)
    local flags = Q(qid, "requiredRaces")

    if type(flags) ~= "number" or flags <= 0 then return nil end

    local db = qdb(); local keys = db and db.raceKeys

    if type(keys) == "table" and flags == keys.ALL_ALLIANCE then return "Alliance only" end
    if type(keys) == "table" and flags == keys.ALL_HORDE then return "Horde only" end

    local names, seen = {}, {}

    for _, race in ipairs(RACE_BITS) do
        if math.floor(flags / race[1]) % 2 == 1 and not seen[race[2]] then seen[race[2]] = true; names[#names + 1] = race[2] end
    end

    return onlyText(names)
end

-- The profession a quest needs, from Questie: "Blacksmithing only", or with needSkill "needs Blacksmithing 150". nil when Questie can't name it.
local function professionText(qid, needSkill)
    local skill = Q(qid, "requiredSkill")
    local professions = mod("QuestieProfessions")

    if type(skill) ~= "table" or not (professions and professions.GetProfessionName) then return nil end

    local ok, profName = pcall(professions.GetProfessionName, professions, skill[1])

    if not ok or type(profName) ~= "string" or profName == "" then return nil end
    if needSkill then return "needs " .. profName .. ((type(skill[2]) == "number" and skill[2] > 0) and (" " .. skill[2]) or "") end

    return profName .. " only"
end

-- Questie's reason without the "Unavailable:" prefix, in lower case, for looking up
local function briefReason(text)
    if type(text) ~= "string" then return nil end

    local r = text:gsub("^[^:]*:%s*", "")

    return r:lower()
end

-- Questie's brief reason, named more closely where the quest's data says more ("Warrior only", "Blacksmithing only"), or nil
local function namedReason(qid, brief)
    if brief == "class requirement" then return classText(qid) end
    if brief == "race requirement" then return raceText(qid) end
    if brief == "profession missing" then return professionText(qid, false) end
    if brief == "profession skill" then return professionText(qid, true) end
end

-- Why you can never take this quest, whatever you do first (wrong class or race, a profession, another quest
-- replaced it), or nil. A missing earlier quest counts when that one is out of reach too, so a class chain
-- stays out even where only its first quest carries the class. memo keeps answers for one plan.
local function outOfReach(qid, depth, memo)
    if S.testMode or depth > 4 then return nil end
    if memo[qid] ~= nil then return memo[qid] or nil end

    memo[qid] = false

    local why

    if not classOK(qid, select(2, UnitClass("player"))) then why = classText(qid) or "wrong class"
    elseif not raceOK(qid) then why = raceText(qid) or "wrong race"
    elseif not S.IsFlaggedDone(qid) and not S.log[qid] and doable(qid) == false then
        local text = whyNot(qid)
        local brief = briefReason(text)

        if brief and PLAIN[brief] and not PREREQ_REASONS[brief] then why = namedReason(qid, brief) or S.PlainReason(text)
        else
            -- every quest in the group is needed, so one out of reach is enough
            local grp = Q(qid, "preQuestGroup")

            if type(grp) == "table" then
                for _, preQid in ipairs(grp) do if not why and preQid > 0 and not S.IsFlaggedDone(preQid) then why = outOfReach(preQid, depth + 1, memo) end end
            end

            -- any one of the single prerequisites will do, so all of them must be out of reach
            local pre = Q(qid, "preQuestSingle")

            if not why and type(pre) == "table" and #pre > 0 then
                local first, all = nil, true

                for _, preQid in ipairs(pre) do
                    local preWhy = preQid > 0 and not S.IsFlaggedDone(preQid) and outOfReach(preQid, depth + 1, memo)

                    if preWhy then first = first or preWhy else all = false end
                end

                if all then why = first end
            end
        end
    end

    memo[qid] = why or false

    return why
end

-- The first earlier quest this one needs that you haven't done, or nil
local function firstMissing(qid)
    local pre = Q(qid, "preQuestSingle"); local grp = Q(qid, "preQuestGroup")

    for _, set in ipairs({ type(pre) == "table" and pre or {}, type(grp) == "table" and grp or {} }) do
        for _, preQid in ipairs(set) do if preQid > 0 and not S.IsFlaggedDone(preQid) then return preQid end end
    end
end

-- Would Catch-up list this quest under "Not available to you"? The same steps S.CatchupPlan takes: not in your log, and
-- either out of reach, or not above your level, not doable and not waiting on an earlier quest. Pass the same memo for many quests.
function S.CatchupUnavailable(qid, memo, myLevel)
    if S.log[qid] then return false end
    if outOfReach(qid, 0, memo or {}) then return true end
    if (Q(qid, "requiredLevel") or 0) > (myLevel or UnitLevel("player") or 0) then return false end

    return not doable(qid) and firstMissing(qid) == nil
end

-- The catch-up plan for one zone: the partner's quests you haven't done, sorted into groups
-- light = without the counts of finished quests, which only the zone's own page shows
function S.CatchupPlan(partner, zoneKey, light)
    local zones = S.CatchupZones(partner)

    if not zones then return nil end
    if zoneKey == S.ALL_ZONES then return S.CatchupOverview(partner) end

    local c = cache[partner]
    local known = c and c.plans[zoneKey]

    if known and (light or known.theirs) then return known end

    local zone

    for _, z in ipairs(zones) do if z.key == zoneKey then zone = z end end

    if not zone then return nil end

    local snap = snapOf(partner)
    local myLevel = UnitLevel("player") or 0
    local zoneKeyName = zone.name
    local items = {}
    local reach = {}

    for _, qid in ipairs(zone.quests) do
        if light then breathe() end

        local item = { qid = qid, name = name(qid), level = Q(qid, "requiredLevel") or 0, qlevel = Q(qid, "questLevel") or 0 }

        item.giver = spot(Q(qid, "startedBy")); item.turnin = spot(Q(qid, "finishedBy"))
        item.theirs = snap.completed[qid] and "done" or (snap.log[qid] and "log") or nil

        -- a quest you can never take says so even when it's above your level
        local never = not S.log[qid] and outOfReach(qid, 0, reach)

        if S.log[qid] then item.state = "inlog"; item.why = S.log[qid].complete and "ready to turn in" or "in your log"
        elseif never then item.state = "other"; item.why = never
        elseif item.level > myLevel then item.state = "level"; item.why = "needs lvl " .. item.level
        else
            local ok = doable(qid)

            if ok then item.state = "ready"
            else
                local text, st = whyNot(qid)
                local missing = firstMissing(qid)

                if missing then
                    item.state = "locked"; item.after = name(missing); item.afterId = missing

                    item.afterZone = zoneName(missing)
                    item.afterInLog = S.log[missing] ~= nil
                    item.why = "Prerequisite: " .. item.after .. (item.afterInLog and " (in your log)" or (item.afterZone and item.afterZone ~= zoneKeyName and (" (" .. item.afterZone .. ")") or ""))
                else item.state = "other"; item.why = S.PlainReason(text) end
            end
        end

        items[#items + 1] = item
    end

    table.sort(items, function(a, b)
        if STATE_ORDER[a.state] ~= STATE_ORDER[b.state] then return STATE_ORDER[a.state] < STATE_ORDER[b.state] end
        if a.level ~= b.level then return a.level < b.level end
        if a.qlevel ~= b.qlevel then return a.qlevel < b.qlevel end

        return a.name < b.name
    end)

    -- locked quests: after their prerequisite when it is in the same list
    local pos = {}

    for i, item in ipairs(items) do pos[item.qid] = i end

    local ordered, placed = {}, {}

    -- Puts a quest after the quest it follows, so chains read in order
    local function place(item, depth)
        if placed[item.qid] or depth > 8 then return end
        if item.afterId and pos[item.afterId] then place(items[pos[item.afterId]], depth + 1) end

        placed[item.qid] = true; ordered[#ordered + 1] = item
    end

    for _, item in ipairs(items) do place(item, 0) end

    -- chains: a locked quest whose prerequisite is in this list hangs off that quest instead of
    -- taking its own row; the prerequisite gets it.chain = { next, next, ... } in order
    local byId = {}

    for _, item in ipairs(ordered) do byId[item.qid] = item end
    for _, item in ipairs(ordered) do
        if item.state == "locked" and item.afterId and byId[item.afterId] then
            -- walk up to the first quest that stands on its own
            local root, hops = byId[item.afterId], 0

            while root.state == "locked" and root.afterId and byId[root.afterId] and hops < 8 do root = byId[root.afterId]; hops = hops + 1 end

            if root ~= item then root.chain = root.chain or {}; root.chain[#root.chain + 1] = item; item.inChain = true end
        end
    end

    local groups = {}
    local titles = { ready = "Ready now", inlog = "In your log", locked = "Needs another quest first", level = "Level too high", other = "Not available to you" }

    for _, key in ipairs({ "ready", "inlog", "locked", "level", "other" }) do
        local g = { key = key, title = titles[key], items = {} }

        for _, item in ipairs(ordered) do if item.state == key and not item.inChain then g.items[#g.items + 1] = item end end

        if #g.items > 0 then groups[#groups + 1] = g end
    end

    local plan = { zone = zone, groups = groups, ordered = ordered, total = #items }

    if not light then
        plan.theirs, plan.mine = 0, 0

        for qid in pairs(snap.completed or {}) do if zoneOf(qid) == zoneKey then plan.theirs = plan.theirs + 1 end end
        for qid in pairs(S.completed or {}) do if zoneOf(qid) == zoneKey then plan.mine = plan.mine + 1 end end
    end

    if c then c.plans[zoneKey] = plan end

    return plan
end

-- Where to do a quest's objectives: the middle of the spawns of its first mob, object or item source,
-- in this zone when there are spawns here. nil = Questie doesn't know (the step still shows, no arrow).
local function centroid(spawns, wantMap)
    if type(spawns) ~= "table" then return nil end

    local best

    for area, list in pairs(spawns) do
        if type(list) == "table" and type(list[1]) == "table" and (list[1][1] or 0) > 0 then
            local map = uiMapFor(area)

            if not best or (map == wantMap and best.map ~= wantMap) then best = { area = area, list = list, map = map } end
        end
    end

    if not (best and best.map) then return inDungeon(spawns) end

    local sx, sy, n = 0, 0, 0

    for i, pt in ipairs(best.list) do
        if i > 40 then break end
        if type(pt) == "table" and pt[1] and pt[1] > 0 then sx, sy, n = sx + pt[1], sy + pt[2], n + 1 end
    end

    if n == 0 then return nil end

    return { map = best.map, x = sx / n, y = sy / n }
end

-- Questie's own normalised objective list for a quest (monsters, objects, items, kill credit, explore
-- events), plus the raw fields it builds from. Missing pieces just come back empty.
local function objectiveData(qid)
    local db = qdb()

    if db and db.GetQuest then
        local ok, q = pcall(db.GetQuest, qid)

        if ok and type(q) == "table" then
            local list = {}

            for _, o in ipairs(type(q.ObjectiveData) == "table" and q.ObjectiveData or {}) do if type(o) == "table" then list[#list + 1] = o end end

            if type(q.SpecialObjectives) == "table" then for _, o in pairs(q.SpecialObjectives) do if type(o) == "table" then list[#list + 1] = o end end end
            if #list > 0 then return list end
        end
    end

    -- older Questie: read the raw fields
    local list = {}
    local o = Q(qid, "objectives")

    if type(o) == "table" then
        for _, c in ipairs(type(o[1]) == "table" and o[1] or {}) do list[#list + 1] = { Type = "monster", Id = c[1], Text = c[2] } end
        for _, c in ipairs(type(o[2]) == "table" and o[2] or {}) do list[#list + 1] = { Type = "object", Id = c[1], Text = c[2] } end
        for _, c in ipairs(type(o[3]) == "table" and o[3] or {}) do list[#list + 1] = { Type = "item", Id = c[1], Text = c[2] } end
        for _, c in ipairs(type(o[5]) == "table" and o[5] or {}) do list[#list + 1] = { Type = "killcredit", IdList = c[1], Text = c[3] } end

        if type(o[6]) == "table" and next(o[6]) then list[#list + 1] = { Type = "spell" } end
        if type(o[4]) == "table" and o[4][1] then list[#list + 1] = { Type = "reputation" } end
    end

    local te = Q(qid, "triggerEnd")

    if type(te) == "table" then list[#list + 1] = { Type = "event", Text = te[1], Coordinates = te[2] } end

    local src = Q(qid, "requiredSourceItems")

    if type(src) == "table" then for _, id in ipairs(src) do list[#list + 1] = { Type = "item", Id = id } end end

    return list
end

-- Something to do between pick-up and turn-in? Questie's data first; for quests it has no objectives
-- for (common in Forever's own zones), a quest handed in to the same NPC that gave it almost always has.
local function hasObjectives(qid, item)
    if #objectiveData(qid) > 0 then return true end
    if item and item.giver and item.turnin and item.giver.name == item.turnin.name then return true end

    return false
end

-- Where an item drops: the spawns of the mobs and objects that carry it
local function itemSpawns(id)
    local db = qdb()

    if not (db and db.QueryItemSingle) then return {} end

    local out = {}
    local ok, drops = pcall(db.QueryItemSingle, id, "npcDrops")

    if ok and type(drops) == "table" then for i = 1, math.min(3, #drops) do out[#out + 1] = NPC(drops[i], "spawns") end end

    local ok2, odrops = pcall(db.QueryItemSingle, id, "objectDrops")

    if ok2 and type(odrops) == "table" then for i = 1, math.min(3, #odrops) do out[#out + 1] = OBJ(odrops[i], "spawns") end end

    return out
end

-- Where to do it, and what the first objective says.
local function objSpot(qid, wantMap)
    local text, inside

    for _, o in ipairs(objectiveData(qid)) do
        text = text or o.Text

        local cands = {}

        if o.Type == "monster" and o.Id then cands[1] = NPC(o.Id, "spawns")
        elseif o.Type == "object" and o.Id then cands[1] = OBJ(o.Id, "spawns")
        elseif o.Type == "item" and o.Id then cands = itemSpawns(o.Id)
        elseif o.Type == "killcredit" and type(o.IdList) == "table" then for i = 1, math.min(3, #o.IdList) do cands[#cands + 1] = NPC(o.IdList[i], "spawns") end
        elseif o.Type == "event" then cands[1] = o.Coordinates end
        for _, candidate in ipairs(cands) do
            local c = centroid(candidate, wantMap)

            if c then c.text = o.Text or text end
            if c and not c.dungeon then return c end

            inside = inside or c
        end
    end

    -- only in a dungeon, or Questie doesn't know where and it's a dungeon's quest
    inside = inside or entrance(zoneOf(qid))

    if inside then inside.text = inside.text or text; return inside end

    return text and { text = text } or nil
end

-- Catch-up order: "theirs" (the order your partner finished them, 6.20+ partners) or "route" (shortest walk).
-- Several partners at once: always the shortest, they didn't do them in one order.
function S.CatchupOrder(who) return several(who) and "route" or S.Opt("catchupOrder", "route") end

-- Has this quest been replaced by one you've done? Questie then counts it as done for the quests that need it.
local function replacedByDone(qid)
    local others = Q(qid, "exclusiveTo")

    if type(others) == "table" then for _, other in ipairs(others) do if S.IsFlaggedDone(other) then return true end end end

    return false
end

-- The earlier quests a locked quest still waits for: `any` = one of these will do, `all` = every one of these is needed
-- (Questie's rules: preQuestSingle and preQuestGroup). nil for the ones you have.
local function waitsFor(qid)
    local pre, grp = Q(qid, "preQuestSingle"), Q(qid, "preQuestGroup")
    local any, all

    if type(pre) == "table" and #pre > 0 then
        any = {}

        for _, preQid in ipairs(pre) do
            if S.IsFlaggedDone(preQid) then any = nil; break end

            any[#any + 1] = preQid
        end
    end

    if type(grp) == "table" then
        for _, entry in ipairs(grp) do
            local preQid = math.abs(entry)

            if not S.IsFlaggedDone(preQid) and not (entry > 0 and replacedByDone(preQid)) then all = all or {}; all[#all + 1] = preQid end
        end
    end

    return any, all
end

-- A quest in your log that isn't in this zone's list (another zone's, or one your partner skipped) but is handed in on this
-- map with nothing left to do elsewhere: the plan's item for it, else nil. In a path through every zone any map will do.
local function logItem(qid, wantMap, anywhere)
    local entry = S.log[qid]
    local turnin = entry and (wantMap or anywhere) and spot(Q(qid, "finishedBy"))

    if not turnin or not turnin.map or (turnin.map ~= wantMap and not anywhere) then return nil end

    local item = { qid = qid, name = name(qid), state = "inlog", giver = spot(Q(qid, "startedBy")), turnin = turnin }

    if anywhere then item.level, item.qlevel = Q(qid, "requiredLevel") or 0, Q(qid, "questLevel") or 0; return item end
    if entry.complete or not hasObjectives(qid, item) then return item end

    local objective = objSpot(qid, wantMap)

    if objective and objective.map and objective.map ~= wantMap then return nil end

    return item
end

-- The quests a path hands in, as { [qid] = the ones it needs handed in first }, and the plan items for quests that only come
-- from your log. Starts with what's open now and adds what that opens up, until nothing more does.
local function openedUp(plan, wantMap)
    local needs, held, tried, waiting = {}, {}, {}, {}

    for _, item in ipairs(plan.ordered) do
        if item.state == "ready" or item.state == "inlog" then needs[item.qid] = {}
        elseif item.state == "locked" then
            local any, all = waitsFor(item.qid)

            -- waiting on neither: something else than a quest keeps it closed
            if any or all then waiting[#waiting + 1] = { qid = item.qid, any = any, all = all } end
        end
    end

    -- Does the path hand this quest in, as far as we know now?
    local function handsIn(qid)
        if not needs[qid] and not tried[qid] then
            tried[qid] = true

            local item = logItem(qid, wantMap, plan.maps ~= nil)

            if item then held[#held + 1] = item; needs[qid] = {} end
        end

        return needs[qid] ~= nil
    end

    -- What has to be handed in before this one opens, or nil when the path doesn't get there
    local function opens(w)
        local first = {}

        for _, preQid in ipairs(w.any or {}) do if #first == 0 and handsIn(preQid) then first[1] = preQid end end

        if w.any and #first == 0 then return nil end

        for _, preQid in ipairs(w.all or {}) do
            if not handsIn(preQid) then return nil end

            first[#first + 1] = preQid
        end

        return first
    end

    local more = true

    while more do
        more = false

        for _, w in ipairs(waiting) do
            breathe()

            if not needs[w.qid] then
                needs[w.qid] = opens(w)
                more = more or needs[w.qid] ~= nil
            end
        end
    end

    return needs, held
end

-- Has this quest something to do, and where: hasObjectives and objSpot, remembered for the paths through every zone, which ask
-- for the same thousand quests again at each new zone
local objectives = {}

local function objectiveOf(qid, item, wantMap, remember)
    if not remember then return hasObjectives(qid, item), objSpot(qid, wantMap) end

    local known = objectives[qid] or { has = hasObjectives(qid, item), spot = objSpot(qid, wantMap) }

    -- nothing found isn't remembered: Questie may still be loading
    if known.has then objectives[qid] = known end

    return known.has, known.spot
end

-- Turn the plan into stops: pick up, do (when it has objectives), turn in. A locked quest is only in when the path hands in
-- what it needs first (q.needs); the locked ones that stay out are the third result. plan.maps (a plan of every zone) says
-- which map each quest's zone has.
local function buildStops(plan, wantMap)
    local stops, byQ, left = {}, {}, {}
    local needs, held = openedUp(plan, wantMap)

    -- Adds a quest's stops
    local function add(item)
        local q = { it = item, needs = needs[item.qid] }
        local inLog = S.log[item.qid]
        local has, where = objectiveOf(item.qid, item, plan.maps and plan.maps[item.qid] or wantMap, plan.maps ~= nil)

        if not inLog then q.pick = { kind = "pickup", it = item, sp = item.giver, q = q } end
        if has and not (inLog and inLog.complete) then q.doit = { kind = "do", it = item, sp = where, q = q } end

        q.turn = { kind = "turnin", it = item, sp = item.turnin, q = q }
        byQ[item.qid] = q
        stops[#stops + 1] = q
    end

    for _, item in ipairs(plan.ordered) do
        breathe()

        if needs[item.qid] then add(item)
        elseif item.state == "locked" then left[#left + 1] = item end
    end

    for _, item in ipairs(held) do add(item) end

    return stops, byQ, left
end

-- Turns one planned stop (pick up, do, turn in) into a Path step
local function emitOne(leg, s)
    local item = s.it
    local step = { kind = s.kind, qid = item.qid, quest = item.name, npc = s.sp and s.sp.name or nil }

    if s.sp and s.sp.map and s.sp.x then step.map, step.x, step.y = s.sp.map, s.sp.x, s.sp.y end
    if s.sp and s.sp.dungeon then step.place = S.CatchupZoneName(s.sp.dungeon) end
    if s.kind == "deliver" then
        step.npc = (s.sp and s.sp.name or "?") .. " >> " .. (s.after and s.after.name or "?")

        if s.after and s.after.map and s.after.x then step.tmap, step.tx, step.ty = s.after.map, s.after.x, s.after.y end
    elseif s.kind == "do" then step.npc = s.sp and s.sp.text or nil
    end

    leg.steps[#leg.steps + 1] = step
end

-- Stops in order -> path steps. A pick-up followed straight away by that quest's turn-in (nothing to do
-- in between, like a delivery) becomes one PICK TURN step that walks you from giver to turn-in NPC.
local function emitAll(leg, seq)
    local i = 1

    while i <= #seq do
        local s, nx = seq[i], seq[i + 1]

        if s.kind == "pickup" and nx and nx.kind == "turnin" and nx.q == s.q and s.sp and nx.sp then
            emitOne(leg, { kind = "deliver", it = s.it, sp = s.sp, after = nx.sp }); i = i + 2
        else
            emitOne(leg, s); i = i + 1
        end
    end
end

-- Rough distance between two points, with other maps counted as far away
local function dist(a, b)
    if not (a and b and a.map and b.map and a.x and b.x) then return 500 end
    if a.map ~= b.map then return 1000 end

    local dx, dy = a.x - b.x, a.y - b.y

    return math.sqrt(dx * dx + dy * dy)
end

-- Shortest walk: always the nearest stop you're allowed to do next (pick up before doing before turning in,
-- and a locked quest only after the quests it needs are turned in).
local function routeOrder(leg, stops, byQ, here)
    local list, done = {}, {}

    for _, stop in ipairs(stops) do for _, k in ipairs({ "pick", "doit", "turn" }) do if stop[k] then list[#list + 1] = stop[k] end end end

    local seq = {}

    -- Can this stop be done yet? Turn-ins wait for the quest's objectives, follow-ups for their prerequisite
    local function ready(s)
        local q = s.q

        if s.kind == "pickup" then
            for _, preQid in ipairs(q.needs) do if not done[byQ[preQid].turn] then return false end end

            return true
        end

        if s.kind == "do" then return not q.pick or done[q.pick] end
        if s.kind == "turnin" then return (not q.pick or done[q.pick]) and (not q.doit or done[q.doit]) end

        return true
    end

    local cur = here
    local order = { pickup = 1, ["do"] = 2, turnin = 3 }

    while true do
        local best, bd

        for _, s in ipairs(list) do
            if not done[s] and ready(s) then
                local d = dist(cur, s.sp)

                if not best or d < bd - 0.01 or (math.abs(d - bd) <= 0.01 and order[s.kind] < order[best.kind]) then best, bd = s, d end
            end
        end

        if not best then break end

        done[best] = true; seq[#seq + 1] = best

        if best.sp and best.sp.x then cur = best.sp end
    end

    emitAll(leg, seq)
end

-- Their order: quests in the order your partner finished them. Pick-ups from the same quest giver are
-- grabbed together; a quest that needs another one waits for it. Returns the stops in that order.
local function theirOrder(stops, byQ, rank)
    local seq = {}

    for _, stop in ipairs(stops) do seq[#seq + 1] = stop end

    table.sort(seq, function(a, b)
        local ra, rb = rank[a.it.qid], rank[b.it.qid]

        if ra and rb then return ra < rb end
        if ra or rb then return ra ~= nil end

        return a.it.qid < b.it.qid
    end)

    local emitted, out = {}, {}

    local function put(s) if s and not emitted[s] then emitted[s] = true; out[#out + 1] = s end end

    -- Adds a quest's stops in the partner's order, with any prerequisite first
    local function doQuest(q)
        if emitted[q] then return end

        emitted[q] = true

        for _, preQid in ipairs(q.needs) do doQuest(byQ[preQid]) end

        if q.pick and not emitted[q.pick] then
            put(q.pick)

            -- grab everything else this quest giver has for you while you're there
            for _, o in ipairs(seq) do
                if o.pick and not emitted[o.pick] and o.it.state == "ready" and o.pick.sp and q.pick.sp and o.pick.sp.name == q.pick.sp.name then put(o.pick) end
            end
        end

        put(q.doit); put(q.turn)
    end

    for _, q in ipairs(seq) do doQuest(q); breathe() end

    return out
end

-- Is this quest one you can do now: in your log, or there to pick up?
local function openNow(qid, myLevel)
    return S.log[qid] ~= nil or ((Q(qid, "requiredLevel") or 0) <= myLevel and doable(qid) == true)
end

-- Where to begin for a locked quest: up its chain to the first quest you can do now, the partner's own (theirs) before others.
-- nil when nothing on the way is open.
local function firstOpen(qid, theirs, myLevel, seen)
    local any, all = waitsFor(qid)

    for _, wanted in ipairs({ true, false }) do
        for _, set in ipairs({ any or {}, all or {} }) do
            for _, preQid in ipairs(set) do
                if not seen[preQid] and (theirs[preQid] ~= nil) == wanted then
                    seen[preQid] = true

                    if openNow(preQid, myLevel) then return preQid end

                    local first = firstOpen(preQid, theirs, myLevel, seen)

                    if first then return first end
                end
            end
        end
    end
end

-- The quest most of the left-out quests wait for, as "Name" and ", in Zone" (empty when that's this zone), or nil
local function firstFor(left, partner, hereName)
    local snap = snapOf(partner)
    local theirs = snap and snap.completed or {}
    local myLevel = UnitLevel("player") or 0
    local count = {}
    local best, bestScore

    for _, item in ipairs(left) do
        local first = firstOpen(item.qid, theirs, myLevel, {})

        if first then
            count[first] = (count[first] or 0) + 1

            -- one your partner did comes before one they skipped
            local score = count[first] + (theirs[first] and 1000 or 0)

            if not best or score > bestScore then best, bestScore = first, score end
        end
    end

    if not best then return nil end

    local zone = zoneName(best)

    return name(best), (zone and zone ~= hereName) and (", in " .. zone) or ""
end

-- What comes after a finished catch-up path, for chat and shorter for the Path card: quests that opened up in this zone since,
-- else the quest the rest of it waits for, else the zone with the most to do now. nil = nothing.
local function whatNext(partner, zoneKey, hereName)
    local plan = S.CatchupPlan(partner, zoneKey)
    local myLevel = UnitLevel("player") or 0

    if plan then
        local stops, _, left = buildStops(plan, plan.zone.map)
        local walked, opened = {}, 0

        for _, step in ipairs(S.steps) do if step.qid then walked[step.qid] = true end end
        for _, q in ipairs(stops) do if not walked[q.it.qid] then opened = opened + 1 end end

        if opened > 0 then
            local text = ("%d more quest%s opened up in %s"):format(opened, opened == 1 and "" or "s", hereName)

            return text .. ": press Restart on the Catch-up tab.", text
        end

        local first, where = firstFor(left, partner, hereName)

        if first then return ("More in %s needs %s first%s."):format(hereName, first, where), "Next: " .. first .. where end
    end

    local best, bestNear, bestCount

    for _, zone in ipairs(S.CatchupZones(partner) or {}) do
        local near, count = 0, 0

        for _, qid in ipairs(zone.key ~= zoneKey and zone.quests or {}) do
            if openNow(qid, myLevel) then
                local level = Q(qid, "questLevel") or 0

                count = count + 1

                -- quests far under your level don't make a zone the next one, unless there's nothing else
                if level <= 0 or level > myLevel - 10 then near = near + 1 end
            end
        end

        if count > 0 and (not best or near > bestNear or (near == bestNear and count > bestCount)) then best, bestNear, bestCount = zone, near, count end
    end

    if not best then return nil end

    local todo = ("%s, %d quest%s you can do now"):format(best.name, bestCount, bestCount == 1 and "" or "s")

    return "Next zone: " .. todo .. ".", "Next: " .. todo
end

-- Where to go when the catch-up path is finished: a line for chat and a shorter one for the Path card, or nil. Worked out once,
-- until your quests or your partner's change.
function S.CatchupNext()
    local catchup = SterlingQuestDB.catchup

    if not catchup or not S.HasQuestie() then return nil end

    S.CatchupZones(catchup.who)

    local c = cache[catchup.who]

    if not c then return nil end

    -- a path through every zone has no next zone: only what the quests that stayed out wait for
    if catchup.zone == S.ALL_ZONES then
        local first, where

        if c.all then first, where = firstFor(c.all.left, catchup.who) end
        if not first then return nil end

        return "The rest needs " .. first .. " first" .. where .. ".", "Next: " .. first .. where
    end

    if not c.after then c.after = { whatNext(catchup.who, catchup.zone, catchup.name) } end

    return c.after[1], c.after[2]
end

---------------------------------------------------------------------------
-- All zones: one path through every zone in the list. Stops are walked zone by zone: do everything you can do on one map,
-- then go to the nearest one with something to do. It's worked out in slices (see breathe) and again
-- each time you move on to the next zone, so quests that opened up and levels you gained count.
---------------------------------------------------------------------------

-- Quests this far above your level wait until nothing else is left
local HARD = 5

-- Quests this far under it don't make a zone worth the trip
local EASY = 10

-- A quest this far above the level it needs only has a level on paper: a crafting writ is level 60 and can be done at 10
local ON_PAPER = 25

-- The zones a trip is measured to at most, one a frame
local MEASURED = 8

-- What runs now: { co =, text = for the Path tab, show = is it for the path you're on or asked for?, going = are you on it already?,
-- list = whose list on the Catch-up tab it's for }
local job

-- Travel times from Shortest Path Forever: trips[where from][map] = seconds, or false when it knows no way
local trips = {}

-- The leg you're on in a path through every zone, by number
local legNow

-- Shortest Path Forever's functions for other add-ons, when it's there
local function travel()
    local addon = rawget(_G, "ShortestPathForever")
    local api = type(addon) == "table" and addon.API

    if type(api) == "table" and api.Estimate and api.Navigate and api.CurrentStop and api.Cancel and api.Active then return api end
end

-- Runs one slice of a job, and the next one a frame later
local function work(mine)
    if job ~= mine then return end

    sliceEnd = clock() + (mine.show and not mine.going and SLICE or QUIET_SLICE)

    local ok, err = coroutine.resume(mine.co)

    sliceEnd = nil

    if ok and coroutine.status(mine.co) ~= "dead" then C_Timer.After(0, function() work(mine) end) return end
    if job == mine then job = nil end
    if not ok then S.Safe("the path through every zone", error, err, 0) end

    S.Safe("window", S.UI_Update)
end

-- Starts a job in place of the one running
local function runJob(fn, show, going)
    local mine = { co = coroutine.create(fn), text = "Working out the path", show = show, going = going }

    job = mine

    C_Timer.After(0, function() work(mine) end)
end

-- Calls fn from a job without slicing it: it may run through pcall, which a job can't be paused in
local function whole(fn, ...)
    sliceEnd = nil

    fn(...)
    coroutine.yield()
end

-- What the Path tab says while a path through every zone is being worked out, else nil. Second: is it the rest of the path
-- you're on already?
function S.CatchupBusy()
    if job and job.show then return job.text, job.going end
end

-- A spot on a map as a place in the world: its continent and position in yards
local function worldPos(map, x, y)
    if not (C_Map and C_Map.GetWorldPosFromMapPos and CreateVector2D) then return nil end

    local ok, continent, spot = pcall(C_Map.GetWorldPosFromMapPos, map, CreateVector2D(x / 100, y / 100))

    if not ok or not continent then return nil end

    return continent, spot and spot.x, spot and spot.y
end

-- A stop's spot with its place in the world in yards, so spots in two zones can be compared
local function placeOf(sp)
    if not (sp and sp.map and sp.x) then return nil end

    local continent, wx, wy = worldPos(sp.map, sp.x, sp.y)

    return { map = sp.map, x = sp.x, y = sp.y, continent = continent, wx = wx, wy = wy }
end

-- Where you are, as placeOf gives it
local function placeNow()
    local map, x, y = S.PlayerPos()

    return map and placeOf({ map = map, x = x, y = y }) or nil
end

-- How far apart two places are: in yards when the game knows both, else dist's rough number
local function apart(a, b)
    if a and b and a.wx and b.wx and a.continent == b.continent then return math.sqrt((a.wx - b.wx) ^ 2 + (a.wy - b.wy) ^ 2) end

    return dist(a, b)
end

-- A key for a place, for remembering the trips from there
local function placeKey(place) return place and ("%d:%.0f:%.0f"):format(place.map, place.x, place.y) or nil end

-- Seconds from one place to another: Shortest Path Forever's when it was asked, else a guess (walking, or flying when it's far)
local function tripTime(from, to)
    local known = from and trips[placeKey(from)]

    if known and known[to.map] then return known[to.map] end
    if not from then return 300 end
    if from.wx and to.wx then
        if from.continent ~= to.continent then return 900 end

        local yards = apart(from, to)

        return math.min(yards / 7, 90 + yards / 20)
    end

    return from.map == to.map and 0 or 300
end

-- A quest's level, or 0 when it says nothing about how hard it is. Second: is it only on paper?
local function levelOf(item)
    local level = item.qlevel or 0
    local onPaper = level - (item.level or level) >= ON_PAPER

    return onPaper and 0 or level, onPaper
end

-- Everything there is to do in every zone, kept until your quests or your partner's change. From a job only.
-- nil when they changed meanwhile, false when there's nothing to read.
local function gatherAll(partner)
    local zones = S.CatchupZones(partner)
    local c = cache[partner]

    if not (zones and c) then return false end
    if c.all then return c.all end

    local all = { ordered = {}, maps = {}, homes = {}, zones = #zones }

    for i, zone in ipairs(zones) do
        if job then job.text = ("Working out the path: zone %d of %d"):format(i, #zones) end

        local plan = S.CatchupPlan(partner, zone.key, true)

        if cache[partner] ~= c then return nil end

        -- a zone without a map (a dungeon) goes by its area id, below zero
        for _, item in ipairs(plan and plan.ordered or {}) do
            all.ordered[#all.ordered + 1] = item
            all.maps[item.qid], all.homes[item.qid] = zone.map, zone.map or -zone.key
            item.zone = zone.name
        end
    end

    all.stops, all.byQ, all.left = buildStops(all)

    for _, q in ipairs(all.stops) do
        breathe()

        -- a stop Questie has no spot for goes with the rest of its quest, else with the quest's zone
        local home = (q.pick and q.pick.sp and q.pick.sp.map) or (q.turn.sp and q.turn.sp.map) or all.homes[q.it.qid] or 0

        for _, stop in ipairs({ q.pick or false, q.doit or false, q.turn }) do
            -- a dungeon is a stop of its own, not part of the zone its entrance is in
            if stop then stop.at = placeOf(stop.sp); stop.home = stop.sp and stop.sp.dungeon and -stop.sp.dungeon or stop.at and stop.at.map or home end
        end
    end

    -- looks at your quests and theirs again: did anything change since the start?
    S.CatchupZones(partner)

    if cache[partner] ~= c then return nil end

    c.all = all

    return all
end

-- What you checked off or jumped over by hand on the path so far: those stops, and the quests that can't open without them
local function skipped(all, going)
    local stops, closed = {}, {}
    local any = false

    for i, step in ipairs(going and S.steps or {}) do
        local q = step.qid and SterlingQuestDB.manual[i] and all.byQ[step.qid]

        if q and not S.StepSatisfied(step) then
            if step.kind == "pickup" and q.pick then stops[q.pick] = true
            elseif step.kind == "do" and q.doit then stops[q.doit] = true
            else closed[q] = true; any = true end
        end
    end

    while any do
        any = false

        for _, q in ipairs(all.stops) do
            if not closed[q] then for _, preQid in ipairs(q.needs) do if closed[all.byQ[preQid]] then closed[q] = true; any = true end end end
        end
    end

    return stops, closed
end

-- How many quests your log can hold
local function logSize()
    local ok, size = pcall(function() return C_QuestLog.GetMaxNumQuestsCanAccept() end)

    if ok and type(size) == "number" and size > 0 then return size end

    return type(MAX_QUESTLOG_QUESTS) == "number" and MAX_QUESTLOG_QUESTS or 20
end

-- Every stop in the order to do them, as visits to a map: { { map =, stops = { ... }, from = place, choice = { { map =, to = } } } }.
-- here = where you start, first = the map to begin on when there's something to do, going = are you on this path already?
local function walkAll(all, here, first, going)
    local done, closed = skipped(all, going)
    local lists, maps, visits = {}, {}, {}
    local myLevel, room, held = UnitLevel("player") or 0, logSize(), 0
    local order = { pickup = 1, ["do"] = 2, turnin = 3 }
    local cur, everything = here, false

    for _ in pairs(S.log) do held = held + 1 end

    for _, q in ipairs(all.stops) do
        for _, stop in ipairs(closed[q] and {} or { q.pick or false, q.doit or false, q.turn }) do
            if stop and not done[stop] then
                if not lists[stop.home] then lists[stop.home] = {}; maps[#maps + 1] = stop.home end

                lists[stop.home][#lists[stop.home] + 1] = stop
            end
        end
    end

    table.sort(maps)

    -- Is this quest too hard for now? Not once all that's left is handing it in
    local function tooHard(q)
        local level = levelOf(q.it)

        return not everything and level >= myLevel + HARD and not (S.log[q.it.qid] and S.log[q.it.qid].complete)
    end

    local open

    -- Is an earlier stop of a quest out of the way, or will it be after the stops on this map?
    local function past(before, on) return not before or done[before] or (on and before.home == on and open(before, on)) end

    -- Can this stop be done now, or (on = a map) once the stops before it on that map are done?
    open = function(stop, on)
        local q = stop.q

        if stop.kind == "pickup" then
            if held >= room then return false end

            for _, preQid in ipairs(q.needs) do if not done[all.byQ[preQid].turn] then return false end end

            return true
        end

        if stop.kind == "do" then return past(q.pick, on) end

        return past(q.pick, on) and past(q.doit, on)
    end

    -- Can this quest be picked up and got ready without going into that dungeon first?
    local function outside(q, dungeon, depth)
        for _, preQid in ipairs(q.needs) do
            local pre = all.byQ[preQid]

            if not done[pre.turn] then
                if depth > 20 or closed[pre] or tooHard(pre) or pre.turn.home == dungeon or (pre.doit and not done[pre.doit] and pre.doit.home == dungeon) then return false end
                if not outside(pre, dungeon, depth + 1) then return false end
            end
        end

        return true
    end

    -- Is there still a quest for this dungeon to pick up elsewhere? Better to go in once, with all of them
    local function waits(dungeon)
        for _, stop in ipairs(lists[dungeon]) do
            breathe()

            local q = stop.q

            if stop.kind == "do" and q.pick and not done[q.pick] and q.pick.home ~= dungeon and not tooHard(q) and outside(q, dungeon, 0) then return true end
        end

        return false
    end

    -- The maps with something to do, best first: the shortest trip, with a small bonus for more steps there (tried on every
    -- Alliance quest: the least travel in all). A map with only easy quests left, or crafting writs, counts for a tenth.
    local function choices()
        local out, later = {}, {}

        for _, map in ipairs(maps) do
            breathe()

            local count, easy, to, toDist = 0, 0, nil, nil

            for _, stop in ipairs(lists[map]) do
                if not tooHard(stop.q) and open(stop, map) then
                    local level, onPaper = levelOf(stop.q.it)

                    if (onPaper or (level > 0 and level <= myLevel - EASY)) and not S.log[stop.q.it.qid] then easy = easy + 1 else count = count + 1 end
                    if open(stop) then
                        local away = apart(cur, stop.at)

                        if not to or away < toDist then to, toDist = stop, away end
                    end
                end
            end

            if to then
                local at = to.at or { map = map }
                local steps = count > 0 and count or easy
                local rate = steps ^ .25 / (tripTime(cur, at) + 1) * (count > 0 and 1 or .1)

                local list = map < 0 and map ~= first and waits(map) and later or out

                list[#list + 1] = { map = map, to = at, rate = map == first and math.huge or rate }
            end
        end

        if #out == 0 then out = later end

        table.sort(out, function(a, b)
            if a.rate ~= b.rate then return a.rate > b.rate end

            return a.map < b.map
        end)

        first = nil

        return out
    end

    -- Does everything that can be done on a map, the nearest stop first
    local function visit(map, stops)
        while true do
            breathe()

            local best, bestDist

            for _, stop in ipairs(lists[map]) do
                if not done[stop] and not tooHard(stop.q) and open(stop) then
                    local away = apart(cur, stop.at)

                    if not best or away < bestDist - .01 or (math.abs(away - bestDist) <= .01 and order[stop.kind] < order[best.kind]) then best, bestDist = stop, away end
                end
            end

            if not best then break end

            done[best] = true; stops[#stops + 1] = best

            if best.kind == "pickup" then held = held + 1 elseif best.kind == "turnin" then held = held - 1 end
            if best.at then cur = best.at end
        end

        local rest = {}

        for _, stop in ipairs(lists[map]) do if not done[stop] then rest[#rest + 1] = stop end end

        lists[map] = rest
    end

    while true do
        local found = choices()

        if found[1] then
            local last = visits[#visits]

            if not last or last.map ~= found[1].map then last = { map = found[1].map, stops = {}, from = cur, choice = found }; visits[#visits + 1] = last end

            visit(last.map, last.stops)
        elseif not everything then everything = true
        elseif held >= room then room = math.huge
        else break end
    end

    return visits
end

-- The same visits, in the order your partner finished the quests
local function followAll(all, rank, going)
    local done, closed = skipped(all, going)
    local stops, visits = {}, {}

    for _, q in ipairs(all.stops) do if not closed[q] then stops[#stops + 1] = q end end

    for _, stop in ipairs(theirOrder(stops, all.byQ, rank)) do
        if not done[stop] then
            local last = visits[#visits]

            if not last or last.map ~= stop.home then last = { map = stop.home, stops = {} }; visits[#visits + 1] = last end

            last.stops[#last.stops + 1] = stop
        end
    end

    return visits
end

-- Asks Shortest Path Forever how long the trips to a visit's best choices take, one a frame. True when it learned something.
local function measure(visit)
    local api, key = travel(), placeKey(visit and visit.from)
    local learned = false

    -- nothing to choose: one zone left, or it starts where you are
    if not (api and key and visit.choice and #visit.choice > 1) or visit.map == visit.from.map then return false end

    trips[key] = trips[key] or {}

    for i = 1, math.min(MEASURED, #visit.choice) do
        local to = visit.choice[i].to

        if to.x and to.map ~= visit.from.map and trips[key][to.map] == nil then
            coroutine.yield()

            local ok, seconds, why = pcall(api.Estimate, visit.from.map, visit.from.x / 100, visit.from.y / 100, to.map, to.x / 100, to.y / 100)

            -- busy, or you're in a fight: leave it at the guess
            if not ok or (not seconds and why ~= "unreachable") then return learned end

            trips[key][to.map] = seconds or false; learned = true
        end
    end

    return learned
end

-- What you do for a quest at a stop, in the list
local WHAT = { pickup = "pick up", ["do"] = "do", turnin = "turn in" }

-- Path legs from visits, starting at the given one. leg.quests = the quests at that stop: { { it =, what = "pick up, do" } }
local function legsFrom(visits, from)
    local legs = {}

    for i = from, #visits do
        local visit = visits[i]
        local leg = { n = i, title = visit.map > 0 and S.MapName(visit.map) or visit.map < 0 and S.CatchupZoneName(-visit.map) or "Elsewhere", sub = "", time = "", steps = {}, map = visit.map }

        local quests = {}

        emitAll(leg, visit.stops)

        leg.quests = {}

        for _, stop in ipairs(visit.stops) do
            local level = levelOf(stop.it)

            local quest = quests[stop.it.qid]

            if not quest then quest = { it = stop.it }; quests[stop.it.qid] = quest; leg.quests[#leg.quests + 1] = quest end

            quest.what = (quest.what and quest.what .. ", " or "") .. WHAT[stop.kind]

            if level > 0 then leg.low, leg.high = math.min(leg.low or level, level), math.max(leg.high or level, level) end
        end

        legs[#legs + 1] = leg
    end

    return legs
end

-- Works out the path over every zone in a job. use(all, legs) gets it; swap(n, legs) gets the legs from the nth one on when a
-- travel time made another zone the better one to go to after the first. going = are you on this path already?
local function planAll(partner, first, going, show, use, swap)
    runJob(function()
        local all, visits

        for _ = 1, 20 do
            all = gatherAll(partner)

            if all ~= nil then break end

            coroutine.yield()
        end

        if not all then whole(use, nil, {}) return end

        local snap = snapOf(partner)
        local rank = S.CatchupOrder(partner) == "theirs" and snap and snap.ordered and snap.rank

        -- Works the order out, with what's known about the trips by now
        local function walk() visits = rank and followAll(all, rank, going) or walkAll(all, placeNow(), first, going) end

        -- Asks for the trips to the nth visit until the best one is a measured one
        local function settle(n)
            local before = visits[n] and visits[n].map

            for _ = 1, 4 do
                if not measure(visits[n]) then break end

                walk()
            end

            return visits[n] and visits[n].map ~= before
        end

        walk()

        if not first then settle(1) end

        local legs = legsFrom(visits, 1)

        -- from here on there's a path to show; what's left is a look at the trip after it
        if job then job.show = nil end

        whole(use, all, legs)

        if swap and settle(2) then whole(swap, 2, legsFrom(visits, 2)) end
    end, show, going)
end

-- The All zones page of the Catch-up tab: { zone =, groups = {}, legs = the zones in path order, total = quests in zones = zones }.
-- legs is nil while it's being worked out. While you're on that path it's what's left of it.
function S.CatchupOverview(partner)
    local zones, c = S.CatchupZones(partner), cache[partner]
    local catchup = SterlingQuestDB.catchup
    local plan = { zone = { key = S.ALL_ZONES, name = "All zones" }, groups = {}, total = 0, zones = #(zones or {}) }

    for _, zone in ipairs(zones or {}) do plan.total = plan.total + zone.count end

    if S.catchupLabel and catchup and catchup.who == partner and catchup.zone == S.ALL_ZONES and #S.legs > 0 then
        plan.legs = {}

        for i = legNow or 1, #S.legs do plan.legs[#plan.legs + 1] = S.legs[i] end
    elseif c then
        local key = S.CatchupOrder(partner)

        -- a list still being worked out for someone else isn't needed any more
        if job and job.list and job.list ~= partner then
            local other = cache[job.list]

            if other then other.tries = (other.tries or 1) - 1 end

            job = nil
        end

        if c.legs and c.legsKey == key then plan.legs = c.legs
        elseif not job and (c.tries or 0) < 5 then
            -- one that failed isn't tried forever
            c.tries = (c.tries or 0) + 1

            planAll(partner, nil, false, false, function(_, legs) if cache[partner] then cache[partner].legs, cache[partner].legsKey = legs, key end end)

            job.list = partner
        end
    end

    return plan
end

-- Starts the path through every zone, or works the rest of it out again with the legs you've done kept (keep = how many)
local function startAll(partner, quiet, keep, first)
    local finished = keep and first == nil

    -- Sets the path, or says there's none
    local function use(all, legs)
        local count = 0

        for _, leg in ipairs(legs) do count = count + #leg.steps end

        if keep then
            if not (S.catchupLabel and legNow == keep + 1) then return end

            -- nothing could be read just now: the path stays as it was
            if not all and not finished then return end
            if count > 0 or not finished then S.SetLegsAfter(keep, legs) end
            if finished and S.Opt("chat", true) then
                local after = S.CatchupNext()

                msg(count > 0 and ("%d more step%s opened up. Next: %s"):format(count, count == 1 and "" or "s", S.StepLabel(S.steps[S.CurrentIndex()]))
                    or "You're caught up. Path complete." .. (after and (" " .. after) or ""))
            end

            return
        end

        if count == 0 then
            local wasOn = SterlingQuestDB.catchup and SterlingQuestDB.catchup.zone == S.ALL_ZONES
            local needs, where

            if all then needs, where = firstFor(all.left, partner) end
            if not quiet then msg("Nothing you can catch up on right now." .. (needs and (" It needs " .. needs .. " first" .. where .. ".") or "")) end
            if wasOn then S.StopFollowing() end

            return
        end

        SterlingQuestDB.catchup = { who = partner, zone = S.ALL_ZONES, name = "all zones" }
        S.catchupLabel = "Catching up to " .. S.CatchupLabel(partner) .. " in all zones"
        legNow = nil

        S.SetLegs(legs)

        if quiet then return end

        local left = #all.left

        msg(("Catch-up path: %d steps, %d stop%s, %s, starting in %s."):format(count, #legs, #legs == 1 and "" or "s", S.CatchupOrder(partner) == "theirs" and "in " .. S.PartnerLabel(partner) .. "'s order" or "shortest route", legs[1].title)
            .. (left == 1 and " 1 quest stays out until you've done the one it needs." or left > 0 and (" %d quests stay out until you've done the ones they need."):format(left) or ""))
    end

    -- A travel time changed where to go after the first zone: swap the rest of the path, unless you've moved on
    local function swap(n, legs) if S.catchupLabel and legNow == (keep or 0) + 1 then S.SetLegsAfter((keep or 0) + n - 1, legs) end end

    planAll(partner, first, keep ~= nil, true, use, swap)
end

-- The path moved to another step (nil = past the last one). On to the next zone of a path through every zone: the rest of it is
-- worked out again from here.
function S.CatchupMoved(step)
    local catchup = SterlingQuestDB.catchup

    if not (S.catchupLabel and catchup and catchup.zone == S.ALL_ZONES) then legNow = nil return end

    local n, before = #S.legs + 1, legNow

    if step then for i, leg in ipairs(S.legs) do if leg == step.leg then n = i end end end

    legNow = n

    if before and n > before then startAll(catchup.who, true, n - 1, step and step.leg.map) end
end

---------------------------------------------------------------------------
-- Trips to another zone on a catch-up path. With Shortest Path Forever it leads the way there (flights, boats, roads) and
-- Sterling's arrow takes over again when you arrive. It's only asked for a route when the next step is on another map: its
-- walking routes can take a while, so Sterling's own arrow stays until the route is ready.
---------------------------------------------------------------------------
local OWNER = "Sterling Quest Sync"

-- The trip: { key =, map =, x =, y =, label =, leading = is Shortest Path Forever on it?, waiting = for the end of a fight }
local trip
local listening

-- Are you on this map, or on a smaller one inside it (a cave, a building)?
local function onMap(map)
    local m = C_Map and C_Map.GetBestMapForUnit and C_Map.GetBestMapForUnit("player")

    for _ = 1, 6 do
        if not m or m == 0 then return false end
        if m == map then return true end

        local ok, info = pcall(C_Map.GetMapInfo, m)

        if not (ok and info) or (info.mapType and info.mapType <= 2) then return false end

        m = info.parentMapID
    end

    return false
end

-- Where a step sends you now: a pick-up-and-turn-in goes to the second NPC once you have the quest
local function stepSpot(step)
    if step.kind == "deliver" and step.tmap and S.log[step.qid] then return step.tmap, step.tx, step.ty end

    return step.map, step.x, step.y
end

-- Is Shortest Path Forever leading you for us?
local function leading(api)
    local ok, stop = pcall(api.CurrentStop, OWNER)

    return ok and stop ~= nil
end

-- Its route is ready: our arrow makes room for it. Its route ended (you arrived, or you cleared it): our arrow is back.
local function tripChanged(changes)
    local api = travel()

    if not (api and trip and trip.leading) then return end
    if leading(api) then
        if type(changes) == "table" and changes.replan then S.ClearWaypoint() end
    else
        trip.leading = false

        if SterlingQuestDB.path then S.SetWaypoint(S.steps[S.CurrentIndex()]) end
    end
end

-- Asks for the route. Not while it's already leading you somewhere else; after the fight, or outside again, when you're in a
-- fight or a dungeon.
local function askRoute()
    local api = travel()

    trip.waiting = nil

    if not api then return end

    local ok, busy = pcall(api.Active)

    if ok and busy and not leading(api) then return end
    if S.InCombat() or (IsInInstance and IsInInstance() == true) then trip.waiting = true return end

    if not listening and api.Subscribe then listening = pcall(api.Subscribe, function(changes) S.Safe("the trip to the next zone", tripChanged, changes) end) end

    local started, yes = pcall(api.Navigate, OWNER, trip.map, trip.x / 100, trip.y / 100, trip.label)

    trip.leading = started and yes == true
end

local fight = CreateFrame("Frame")

-- Asks for the route that had to wait
local function askNow() if trip and trip.waiting and not onMap(trip.map) then S.Safe("the trip to the next zone", askRoute) end end

fight:RegisterEvent("PLAYER_REGEN_ENABLED")
fight:RegisterEvent("PLAYER_ENTERING_WORLD")
fight:SetScript("OnEvent", function(_, event) if event == "PLAYER_REGEN_ENABLED" then askNow() else C_Timer.After(3, askNow) end end)

-- The path is at this step (nil = no path): starts the trip there when it's on another map, and ends one that's over
function S.TripTo(step)
    if S.testMode then return end

    local map, x, y

    if step and S.catchupLabel and SterlingQuestDB.path and S.Opt("catchupTrips", true) then map, x, y = stepSpot(step) end

    local key = map and x and ("%d:%.1f:%.1f"):format(map, x, y) or nil

    if key == (trip and trip.key) then return end

    local was = trip

    trip = key and { key = key, map = map, x = x, y = y, label = S.StepLabel(step) } or nil

    if was and was.leading then
        local api = travel()

        if api then pcall(api.Cancel, OWNER) end
    end

    if trip and not onMap(map) then askRoute() end
end

-- For the chat line of a step on another map: ", in Duskwood, about 4 min away" (the time only with Shortest Path Forever)
function S.TripText(step)
    if not S.catchupLabel then return "" end

    local map, x, y = stepSpot(step)

    if not (map and x) or onMap(map) then return "" end

    local api, here = travel(), placeNow()
    local ok, seconds

    if api and here then ok, seconds = pcall(api.Estimate, here.map, here.x / 100, here.y / 100, map, x / 100, y / 100) end

    return (step.place and ", at " .. step.place or "") .. ", in " .. S.MapName(map) .. ((ok and type(seconds) == "number") and (", about %d min away"):format(math.max(1, math.floor(seconds / 60 + .5))) or "")
end

-- Build a Path from the plan, in the chosen order.
function S.CatchupStart(partner, zoneKey, quiet)
    if zoneKey == S.ALL_ZONES then
        local zones = S.CatchupZones(partner)

        if not zones or #zones == 0 then return false end

        local snap = snapOf(partner)

        if not quiet and S.CatchupOrder(partner) == "theirs" and not (snap and snap.ordered and snap.rank) then
            msg(S.PartnerLabel(partner) .. "'s Sterling doesn't send the order yet (needs 6.20). Using the shortest route instead.")
        end

        trips = {}

        startAll(partner, quiet)

        return true
    end

    if job and job.show then job = nil end

    local plan = S.CatchupPlan(partner, zoneKey)

    if not plan then return false end

    local leg = { n = 1, title = plan.zone.name, sub = "Catching up to " .. S.CatchupLabel(partner), time = "", steps = {} }
    local stops, byQ, left = buildStops(plan, plan.zone.map)
    local snap = snapOf(partner)
    local mode = S.CatchupOrder(partner)

    if mode == "theirs" and not (snap and snap.ordered and snap.rank) then
        mode = "route"

        if not quiet then msg(S.PartnerLabel(partner) .. "'s Sterling doesn't send the order yet (needs 6.20). Using the shortest route instead.") end
    end

    if mode == "theirs" then emitAll(leg, theirOrder(stops, byQ, snap.rank))
    else
        local m, x, y

        if S.PlayerPos then m, x, y = S.PlayerPos() end

        routeOrder(leg, stops, byQ, m and { map = m, x = x, y = y } or nil)
    end

    if #leg.steps == 0 then
        if quiet then return false end

        local first, where = firstFor(left, partner, plan.zone.name)

        if #left == 0 then msg("Nothing to catch up on in " .. plan.zone.name .. ".")
        else msg("Nothing you can do in " .. plan.zone.name .. " yet." .. (first and (" It needs " .. first .. " first" .. where .. ".") or "")) end

        return false
    end

    if cache[partner] then cache[partner].after = nil end

    SterlingQuestDB.catchup = { who = partner, zone = zoneKey, name = plan.zone.name }
    S.catchupLabel = "Catching up to " .. S.CatchupLabel(partner) .. " in " .. plan.zone.name

    S.SetLegs({ leg })

    if not quiet then
        local later = #left == 1 and " 1 quest stays out until you've done the one it needs." or (" %d quests stay out until you've done the ones they need."):format(#left)

        msg(("Catch-up path: %d steps in %s, %s."):format(#leg.steps, plan.zone.name, mode == "theirs" and "in " .. S.PartnerLabel(partner) .. "'s order" or "shortest route") .. (#left > 0 and later or ""))
    end

    return true
end

-- After a /reload, rebuild the catch-up path once Questie is ready. A loading screen (a boat, a portal, a dungeon) comes
-- here too: the path you're on stays, with its check-offs.
function S.CatchupRestore()
    local catchup = SterlingQuestDB.catchup

    if not catchup or S.catchupLabel then return end
    if not S.HasQuestie() then return end
    if not S.CatchupStart(catchup.who, catchup.zone, true) then SterlingQuestDB.catchup = nil; S.catchupLabel = nil end
end

-- Forgets the catch-up that's being followed
function S.CatchupClear()
    if job and job.show then job = nil end

    SterlingQuestDB.catchup = nil; S.catchupLabel = nil
end

-- Open the world map on a zone (Questie draws the pins there).
function S.ShowZoneOnMap(uiMap)
    if not uiMap then return end
    if OpenWorldMap then pcall(OpenWorldMap, uiMap)
    elseif WorldMapFrame then pcall(function() if not WorldMapFrame:IsShown() then ToggleWorldMap() end; WorldMapFrame:SetMapID(uiMap) end) end
end

---------------------------------------------------------------------------
-- Group hints: what a grouped partner could share with you, and you with them
---------------------------------------------------------------------------
-- Does a quest's requirements look met for a partner, going by their snapshot and class?
local function theirDoable(qid, snap, classToken)
    if not classOK(qid, classToken) then return false, classText(qid) or "wrong class" end

    local lvl = Q(qid, "requiredLevel")

    if lvl and snap.level and snap.level > 0 and snap.level < lvl then return false, "needs lvl " .. lvl end

    local pre = Q(qid, "preQuestSingle")

    if type(pre) == "table" and #pre > 0 then
        local any = false

        for _, preQid in ipairs(pre) do if snap.completed[preQid] then any = true end end

        if not any then return false, "after " .. name(pre[1]) end
    end

    local grp = Q(qid, "preQuestGroup")

    if type(grp) == "table" then
        for _, preQid in ipairs(grp) do if preQid > 0 and not snap.completed[preQid] then return false, "after " .. name(preQid) end end
    end

    local ex = Q(qid, "exclusiveTo")

    if type(ex) == "table" then for _, eq in ipairs(ex) do if snap.completed[eq] or snap.log[eq] then return false, "they did " .. name(eq) .. " instead" end end end

    return true
end

-- Quests either of you could share with the other while grouped. Your two hide options for Catch-up count here too:
-- unavailable is anything that can't be taken now, low-level goes by the level of the one who'd take it.
-- out.hidden: how many quests each list lost to them.
function S.ShareCandidates(partner)
    local snap = S.snaps[partner]
    local out = { theirs = {}, mine = {}, hidden = { theirs = 0, mine = 0 } }

    if not snap then return out end

    local hideGrey, hideUnavailable = S.Opt("catchupHideGrey", false), S.Opt("catchupHideUnavailable", false)
    local myLevel, theirLevel = UnitLevel("player") or 0, snap.level or 0
    local myRange = hideGrey and greyRange()
    local theirRange = hideGrey and (askRange(UnitQuestTrivialLevelRange, partner) or myRange)   -- the ranges differ little by level

    -- Adds a quest to a list, unless the options leave it out
    local function add(list, item, level, range)
        if (hideUnavailable and not item.ok) or (range and level > 0 and isGrey(item.qid, level, range)) then out.hidden[list] = out.hidden[list] + 1
        else out[list][#out[list] + 1] = item end
    end

    S.Refresh()

    local questie = S.HasQuestie()
    local entry = S.FindPartner(partner)
    local partnerClass = entry and entry.class
    local reach = {}

    for qid, quest in pairs(snap.log or {}) do
        if not S.log[qid] and not S.IsFlaggedDone(qid) then
            local ok, why = true, nil

            if questie then
                local d = doable(qid)

                if d == false then
                    local text, st = whyNot(qid)

                    ok = false; why = outOfReach(qid, 0, reach) or S.PlainReason(text)

                    local lvl = Q(qid, "requiredLevel"); if lvl and (UnitLevel("player") or 0) < lvl then why = "needs lvl " .. lvl end
                end
            end

            add("theirs", { qid = qid, name = (quest.title and quest.title ~= "" and quest.title) or name(qid), ok = ok, why = why }, myLevel, myRange)
        end
    end

    for qid, quest in pairs(S.log or {}) do
        if not snap.log[qid] and not (snap.completed and snap.completed[qid]) then
            local can = S.CanShare(qid)

            if can ~= false then
                local ok, why = true, nil

                if questie then ok, why = theirDoable(qid, snap, partnerClass) end

                add("mine", { qid = qid, name = quest.title or name(qid), ok = ok, why = why }, theirLevel, theirRange)
            end
        end
    end

    local function srt(a, b) if a.ok ~= b.ok then return a.ok end return a.name < b.name end

    table.sort(out.theirs, srt); table.sort(out.mine, srt)

    return out
end
