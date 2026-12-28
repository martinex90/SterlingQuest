# Catch-up's Lvl column shows the quest's own level in the game's difficulty colour, like the quest log: red, orange,
# yellow, green, grey. The game's GetQuestDifficultyColor when there is one, else the same steps with its grey range.
# A quest that scales with you shows the level it needs, plain.
import sim
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
ACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true }, told = { Questie = true, TomTom = true } }'
P = sim.Player("Kaelith Emberfall", [], [6], level=38, account=ACC, questie=True, tomtom=True)
L, S = P.L, P.S
def do(code): return L.eval("function(S) " + code + " end")(S)
# you're level 38; grey is more than 8 levels under you
do('''
local Q = QUESTIE_Q
local function add(id, name, need, level) Q[id] = { name = name, zoneOrSort = 500, requiredLevel = need, questLevel = level, startedBy = { { 10 } }, finishedBy = { { 10 } } } end
add(70, "Red Peril", 36, 43)
add(71, "Orange Trouble", 36, 41)
add(72, "Even Match", 34, 36)
add(73, "Green Errand", 28, 33)
add(74, "Grey Chore", 20, 25)
add(75, "Scaling Task", 20, -1)
add(76, "Far Ahead", 41, 46)
UnitQuestTrivialLevelRange = function() return 8 end
GetQuestDifficultyColor = nil
S.ReadCompleted = function() return { [6] = true } end
SterlingQuestDB.partners = { { name = "Brannoc Ashvale", on = true, k1 = "aa", k2 = "bb", class = "HUNTER" } }
local done = {}
for id = 70, 76 do done[id] = true end
S.snaps["Brannoc Ashvale"] = { log = {}, completed = done, rank = {}, seq = 3, at = time() - 100, level = 39, source = "live", name = "Brannoc Ashvale" }
S.UI_Toggle(true); S.UI_Tab("catchup"); local p = S.UI_Page("catchup"); p.zone = 500
''')

# The Lvl column's text for each quest on the tab: { qid = text }, from the top and the bottom of the list
def lvls():
    out = {}
    for offset in (0, 999):
        rows = do('''local p = S.UI_Page("catchup"); p.offset = %d; S.UI_Update()
local out = {}; for _, r in ipairs(p.planRows) do if r:IsShown() and r.it and not r.chainRow then out[r.it.qid] = r.lvl:GetText() or "" end end return out''' % offset)
        out.update({int(k): str(v) for k, v in rows.items()})
    return out

v = lvls()
check("5 levels above you: red", v.get(70) == "|cffff1a1a43|r", v.get(70))
check("3 above: orange", v.get(71) == "|cffff804041|r", v.get(71))
check("2 under: yellow", v.get(72) == "|cffffd10036|r", v.get(72))
check("5 under: green", v.get(73) == "|cff40bf4033|r", v.get(73))
check("more than 8 under: grey", v.get(74) == "|cff80808025|r", v.get(74))
check("a quest that scales with you: the level it needs, plain", v.get(75) == "20", v.get(75))
check("level too high: the quest's own level (46), not the 41 it needs", v.get(76) == "|cffff1a1a46|r", v.get(76))

do('S.ColorBlind = function() return true end')
v = lvls()
check("colour-blind: level too high keeps its '!'", v.get(76) == "|cffff1a1a46!|r", v.get(76))
do('S.ColorBlind = function() return false end')

# the game's own colours win when the client has them
do('GetQuestDifficultyColor = function(level) return { r = 0, g = 0, b = 1 } end; S.snaps["Brannoc Ashvale"].seq = 4')
v = lvls()
check("GetQuestDifficultyColor is used when the client has it", v.get(73) == "|cff0000ff33|r", v.get(73))
do('GetQuestDifficultyColor = function() error("not now") end; S.snaps["Brannoc Ashvale"].seq = 5')
v = lvls()
check("...and if it errors, the same steps as the game", v.get(73) == "|cff40bf4033|r", v.get(73))

# ---------- the zone list: the levels of the quests there after the zone's name, coloured by the one nearest your level
do('''
local Q = QUESTIE_Q
local function add(id, zone, level) Q[id] = { name = "Q" .. id, zoneOrSort = zone, requiredLevel = 10, questLevel = level, startedBy = { { 10 } }, finishedBy = { { 10 } } } end
add(80, 700, 25); add(81, 800, 43); add(82, 800, 50); add(83, 900, -1); add(84, 910, 20); add(85, 910, 33); add(86, 920, 10); add(87, 920, 60)
local names = { [500] = "Westfall", [700] = "Elwynn Forest", [800] = "Winterspring", [900] = "Odd Place", [910] = "The Deadmines (dungeon)", [920] = "Stormwind City" }
S.CatchupZoneName = function(area) return names[area] or ("Zone " .. area) end
local done = S.snaps["Brannoc Ashvale"].completed
for id = 80, 87 do done[id] = true end
S.snaps["Brannoc Ashvale"].seq = 6
''')
def names(what="text"):
    rows = do('''local p, out = S.UI_Page("catchup"), {}
for off = 0, 6 do p.zoneOffset = off; S.UI_Update(); for _, r in ipairs(p.zoneRows) do if r:IsShown() then out[tostring(r.key)] = r.%s:GetText() end end end return out''' % what)
    return {str(k): str(v) for k, v in rows.items()}
z = names()
check("lowest to highest, yellow when a quest there fits you", z.get("500") == "Westfall (|cffffd10025-46|r)", z.get("500"))
check("one level: just that one; grey when it's all grey", z.get("700") == "Elwynn Forest (|cff80808025|r)", z.get("700"))
check("all above you: red", z.get("800") == "Winterspring (|cffff1a1a43-50|r)", z.get("800"))
check("only quests that scale with you: no levels", z.get("900") == "Odd Place", z.get("900"))
check("a dungeon: inside the same parentheses, green for the 33", z.get("910") == "The Deadmines (dungeon, |cff40bf4020-33|r)", z.get("910"))
check("far apart with nothing near you: the nearest one's colour, not yellow", z.get("920") == "Stormwind City (|cffff1a1a10-60|r)", z.get("920"))
check("All zones has none", z.get("all") == "All zones", z.get("all"))
do('MYLEVEL = 45')
z = names()
check("a few levels later the colours follow", z.get("800") == "Winterspring (|cffffd10043-50|r)" and z.get("910") == "The Deadmines (dungeon, |cff80808020-33|r)", (z.get("800"), z.get("910")))
do('MYLEVEL = 38; SterlingQuestDB.opts.catchupHideGrey = true')
check("hidden low-level quests don't count", names().get("500") == "Westfall (|cffffd10033-46|r)", names().get("500"))
do('SterlingQuestDB.opts.catchupHideGrey = nil; S.UI_Page("catchup").search:SetText("westfall")')
check("the search still goes by the name", set(names()) == {"500"}, names())
do('S.UI_Page("catchup").search:SetText("")')
check("the count next to it", names("n").get("920") == "2 to catch up", names("n").get("920"))
do('local old = S.CatchupZoneName; S.CatchupZoneName = function(area) return area == 920 and ("Very Long Name "):rep(4) .. "(dungeon)" or old(area) end; S.snaps["Brannoc Ashvale"].seq = 7')
check("a name too long for that: only the number", names("n").get("920") == "2" and names("n").get("500") == "7 to catch up", (names("n").get("920"), names("n").get("500")))
check("no errors", P.errors() == 0, P.errors())
print("ALL OK" if ok else "SOME FAILED")
