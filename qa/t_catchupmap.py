# Show on map: the Catch-up list as numbered pins in Sterling's map window, with the numbers its rows have. Pick-up spots,
# hand-in spots for quests in your log, faded when it can't be done yet. It follows the list, a hovered row lights up its pin,
# and the Path tab's Map button does the same for the catch-up path you're on, with a line from step to step.
import sim, re
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
def clean(t): return re.sub(r"\|c\w{8}|\|r", "", str(t))
ACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true }, told = { Questie = true, TomTom = true } }'
P = sim.Player("Kaelith Emberfall", [(305, "In My Log")], [6], level=38, account=ACC, questie=True, tomtom=True)
L, S = P.L, P.S
def do(code): return L.eval("function(S) " + code + " end")(S)
do('''
local Q, N = QUESTIE_Q, QUESTIE_N
for id in pairs(Q) do Q[id] = nil end
N[20] = { name = "Near Tal", spawns = { [500] = { { 10, 10 } } } }
N[21] = { name = "Next to Tal", spawns = { [500] = { { 10.5, 10.5 } } } }
N[22] = { name = "Across the Map", spawns = { [500] = { { 80, 70 } } } }
local function quest(id, name, giver, ender, level, extra) Q[id] = { name = name, zoneOrSort = 500, requiredLevel = level, questLevel = level, startedBy = giver, finishedBy = { { ender } } }; for k, v in pairs(extra or {}) do Q[id][k] = v end end
quest(301, "Ready One", { { 20 } }, 22, 30)
quest(302, "Ready Two", { { 21 } }, 22, 31)
quest(303, "Ready Elsewhere", { { 12 } }, 22, 32)
quest(304, "From an Item", { nil, nil, { 5001 } }, 22, 33)
quest(305, "In My Log", { { 20 } }, 22, 34)
quest(306, "Too High", { { 22 } }, 20, 55)
Q[310] = { name = "Other Zone", zoneOrSort = 600, requiredLevel = 30, questLevel = 34, startedBy = { { 12 } }, finishedBy = { { 12 } } }
quest(307, "Wizards Only", { { 20 } }, 22, 30, { requiredClasses = 128 })
C_Map.GetMapArtLayers = function() return { { layerWidth = 1002, layerHeight = 668, tileWidth = 256, tileHeight = 256 } } end
C_Map.GetMapArtLayerTextures = function() local t = {}; for i = 1, 12 do t[i] = 1000 + i end return t end
WP = nil
TomTom.AddWaypoint = function(self, map, x, y, opts) WP = { map = map, x = x, y = y, title = opts and opts.title }; return {} end
SterlingQuestDB.partners = { { name = "Brannoc Ashvale", on = true, k1 = "aa", k2 = "bb", class = "HUNTER" } }
S.snaps["Brannoc Ashvale"] = { log = {}, completed = { [301] = true, [302] = true, [303] = true, [304] = true, [305] = true, [306] = true, [307] = true, [310] = true }, rank = {}, seq = 3, at = time() - 100, level = 60, source = "live", name = "Brannoc Ashvale" }
''')
do('S.UI_Toggle(true); S.UI_Tab("catchup"); local p = S.UI_Page("catchup"); p.zone = 500; S.UI_Update()')

# The Catch-up rows by quest: number and group colour text
def rows():
    r = do('''local out = {}; for _, r in ipairs(S.UI_Page("catchup").planRows) do if r:IsShown() and r.it and not r.chainRow then out[r.it.qid] = r.text:GetText() end end return out''')
    return {int(k): int(re.search(r"(\d+)\.", clean(v)).group(1)) for k, v in r.items()}

# The shown pins: text, faded, lit, and the quests on them
def pins():
    r = do('''local out = {}
local function walk(f) for _, c in ipairs(f._children) do if c._shown then if rawget(c, "list") and rawget(c, "num") then
    local q = {}; for _, e in ipairs(c.list) do q[#q + 1] = e.q end
    out[#out + 1] = { text = c.num:GetText(), alpha = c:GetAlpha(), lit = c.glow:IsShown(), quests = q, pin = c } end; walk(c) end end end
if SterlingQuestMapViewer and SterlingQuestMapViewer:IsShown() then walk(SterlingQuestMapViewer) end
return out''')
    return [{"text": str(p["text"]), "faded": float(p["alpha"]) < .9, "lit": bool(p["lit"]), "quests": sorted(int(q) for q in p["quests"].values()), "pin": p["pin"]} for p in r.values()]
def pin(qid): return next((p for p in pins() if qid in p["quests"]), None)
def showing(): return do('return SterlingQuestMapViewer ~= nil and SterlingQuestMapViewer:IsShown()')
def click_map(): do('local b = S.UI_Page("catchup").map; b._scripts.OnClick(b, "LeftButton")'); sim.pump(1)
def side():
    r = do('''local out = {}
local function walk(f) for _, c in ipairs(f._children) do if c._shown then if rawget(c, "row") and rawget(c, "badge") then out[#out + 1] = { n = c.badge:GetText(), kind = c.kind:GetText(), label = c.label:GetText(), sub = c.sub:GetText() } end; walk(c) end end end
walk(SterlingQuestMapViewer); return out''')
    return [{k: clean(v) for k, v in x.items()} for x in r.values()]

n = rows()
check("setup: the list has all seven quests", sorted(n) == [301, 302, 303, 304, 305, 306, 307], n)
click_map()
check("Show on map opens Sterling's map window", showing())
check("titled with the partner and zone", "Riverglades" in str(do('return SterlingQuestMapViewer.title:GetText()')), do('return SterlingQuestMapViewer.title:GetText()'))
p = pin(301)
check("quests given next to each other share a pin, with both numbers", p and p["text"] == "%d,%d" % (n[301], n[302]) and p["quests"] == [301, 302], pins())
check("ready quests aren't faded", p and not p["faded"], p)
p = pin(306)
check("a quest above your level is faded", p and p["faded"], p)
p = pin(305)
check("a quest in your log is pinned where you hand it in", p and p["quests"] == [305, 306], pins())
check("a quest you can't take has no pin", pin(307) is None)
s = side()
check("the side panel lists the rest with their numbers", sorted(int(x["n"]) for x in s) == sorted(v for k, v in n.items() if k != 307), s)
check("the side panel: a quest an item starts says so", any(x["label"] == "From an Item" and x["sub"].startswith("starts from an item") for x in s), s)
check("the side panel: why a quest is faded", any(x["label"] == "Too High" and "needs lvl 55" in x["sub"] for x in s), s)
check("a quest given in another zone isn't on this map, but in the side panel", pin(303) is None and any(x["label"] == "Ready Elsewhere" for x in s), s)

check("the side panel: hand in for a quest in your log", any(x["label"] == "In My Log" and x["kind"] == "TURN IN" for x in s), s)

# a click in the side panel goes to that quest's zone
def side_click(name): do('''local function walk(f) for _, c in ipairs(f._children) do if c._shown then if rawget(c, "row") and rawget(c, "badge") and c.label:GetText() == "%s" then c._scripts.OnClick(c, "LeftButton"); return true end; if walk(c) then return true end end end end walk(SterlingQuestMapViewer)''' % name); sim.pump(1)
side_click("Ready Elsewhere")
check("a click in the side panel goes to its zone", pin(303) is not None and pin(301) is None, pins())
side_click("Ready One")
check("and back", pin(301) is not None, pins())

# hover a row: its pin lights up
do('for _, r in ipairs(S.UI_Page("catchup").planRows) do if r:IsShown() and r.it and r.it.qid == 301 then r._scripts.OnEnter(r); ROW = r end end')
check("hovering a row lights up its pin only", [q["quests"] for q in pins() if q["lit"]] == [[301, 302]], pins())
do('ROW._scripts.OnLeave(ROW)')
check("and it goes out again", not any(q["lit"] for q in pins()))

# zooming in splits shared pins
do('local v; for _, c in ipairs(SterlingQuestMapViewer._children) do if c._scripts and c._scripts.OnMouseWheel and c._scripts.OnMouseDown then v = c end end; VIEW = v; for i = 1, 9 do v._scripts.OnMouseWheel(v, 1) end')
sim.pump(1)
check("zooming in splits a shared pin", len(pin(301)["quests"]) == 1 and len(pin(302)["quests"]) == 1, pins())

# keeps up with the list, zoom and all
z = do('return SterlingQuestMapViewer.sub:GetText()')
do('S.ReadCompleted = function() return { [6] = true, [301] = true } end; S.completed = { [6] = true, [301] = true }; if S.Refresh then S.Refresh() end; S.UI_Update()'); sim.pump(1)
n2 = rows()
check("a quest you finish leaves the map and the numbers follow the list", 301 not in n2 and pin(301) is None and pin(302) and pin(302)["text"] == str(n2[302]), (n2, pins()))
check("the zoom stays", "zoom" in str(do('return SterlingQuestMapViewer.sub:GetText()')), do('return SterlingQuestMapViewer.sub:GetText()'))
check("nothing is saved as a session", do('return #SterlingQuestDB.sessions') == 0)
do('local p = S.UI_Page("catchup"); p.zone = 600; p.manual = true; S.UI_Update()'); sim.pump(1)
check("picking another zone in the list moves the map there", pin(310) is not None and "Riverpaw" in str(do('return SterlingQuestMapViewer.title:GetText()')), (pins(), do('return SterlingQuestMapViewer.title:GetText()')))
do('SterlingQuestFrame:Hide()'); do('S.UI_Update()')
check("the map stays when you close the main window", showing())
do('S.UI_Toggle(true); S.UI_Update()')
click_map()
check("the button closes it again", not showing())
do('local p = S.UI_Page("catchup"); p.zone = 500; p.manual = true; S.UI_Update()')

# in a fight: it still opens with its pins
do('OLD_COMBAT = S.InCombat; S.InCombat = function() return true end'); click_map()
check("opens with its pins in a fight too", showing() and len(pins()) > 0, pins())
do('S.InCombat = OLD_COMBAT; SterlingQuestMapViewer:Hide()')

# the Path tab's Map button, on a catch-up path
do('S.CatchupStart("Brannoc Ashvale", 500, true); S.UI_Tab("path"); S.UI_Update(); local b = S.UI_Page("path").b3; b._scripts.OnClick(b, "LeftButton")'); sim.pump(1)
check("Path: Map shows the catch-up path", showing() and str(do('return SterlingQuestMapViewer.title:GetText()')).startswith("Catching up to"), do('return SterlingQuestMapViewer and SterlingQuestMapViewer.title:GetText()'))
steps = do('local out = {}; for i, s in ipairs(S.steps) do out[i] = s.kind .. ":" .. (s.qid or 0) end return out')
steps = [str(x) for x in steps.values()]
nums = sorted({int(x["n"]) for x in side()})
check("Path: numbered like the steps", nums == list(range(1, len(steps) + 1)), (nums, steps))
check("Path: a line from step to step", do('local n = 0; local function walk(f) for _, c in ipairs(f._children) do if c._shown then if c._kind == "Line" then n = n + 1 end; walk(c) end end end walk(SterlingQuestMapViewer); return n') > 0)
do('S.StopFollowing(); S.UI_Update()'); sim.pump(1)
check("Path: the map closes when you stop the path", not showing())
check("no errors", P.errors() == 0, P.errors())
print("ALL OK" if ok else "SOME FAILED")
