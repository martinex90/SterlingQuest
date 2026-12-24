# Catch-up's hover names the zone and town; a click opens the quest details window: info, then the pick-up and hand-in,
# each with a small map (a quarter of the zone around the pin, wheel to zoom, drag to move, click for Sterling's full map,
# from a made-up session that's never kept). The place line sets the arrow. Path steps open it too.
import sim, re
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
def clean(t): return re.sub(r"\|c\w{8}|\|r", "", str(t))
ACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true }, told = { Questie = true, TomTom = true } }'
P = sim.Player("Kaelith Emberfall", [], [6], level=38, account=ACC, questie=True, tomtom=True)
L, S = P.L, P.S
def do(code): return L.eval("function(S) " + code + " end")(S)
do('''
local Q, N = QUESTIE_Q, QUESTIE_N
N[10].spawns[500][2] = { 42, 64 }
N[13] = { name = "Wandering Wil", spawns = { [500] = { { 30, 30 } } }, waypoints = { [500] = { { { 30, 30 }, { 35, 32 }, { 40, 30 } } } } }
Q[90] = { name = "Long Road", zoneOrSort = 500, requiredLevel = 30, questLevel = 34, startedBy = { { 10 } }, finishedBy = { { 12 } } }
Q[91] = { name = "Fish Tale", zoneOrSort = 500, requiredLevel = 30, questLevel = 34, startedBy = { { 11 } }, finishedBy = { { 11 } } }
Q[92] = { name = "Torn Note", zoneOrSort = 500, requiredLevel = 30, questLevel = 34, startedBy = { nil, nil, { 5001 } }, finishedBy = { { 13 } } }
local DB = QuestieLoader:ImportModule("QuestieDB")
DB.QueryItemSingle = function(id, k) if id == 5001 and k == "name" then return "Torn Note" end end
C_Map.GetMapInfoAtPosition = function(map, x, y) if map == 1500 and x < .5 then return { mapID = 1501, name = "Westwind Camp" } end return { mapID = map, name = "Zone" } end
C_Map.GetMapArtLayers = function() return { { layerWidth = 1002, layerHeight = 668, tileWidth = 256, tileHeight = 256 } } end
C_Map.GetMapArtLayerTextures = function() local t = {}; for i = 1, 12 do t[i] = 1000 + i end return t end
WP = nil
TomTom.AddWaypoint = function(self, map, x, y, opts) WP = { map = map, x = x, y = y, title = opts and opts.title }; return {} end
S.ReadCompleted = function() return { [6] = true } end
SterlingQuestDB.partners = { { name = "Brannoc Ashvale", on = true, k1 = "aa", k2 = "bb", class = "HUNTER" } }
S.snaps["Brannoc Ashvale"] = { log = {}, completed = { [90] = true, [91] = true, [92] = true }, rank = {}, seq = 3, at = time() - 100, level = 39, source = "live", name = "Brannoc Ashvale" }
S.UI_Toggle(true); S.UI_Tab("catchup"); local p = S.UI_Page("catchup"); p.zone = 500; S.UI_Update()
''')

# Hovers the Catch-up row for a quest; returns the tooltip's lines
def hover(qid):
    return [clean(t) for t in do('''local p = S.UI_Page("catchup")
for _, r in ipairs(p.planRows) do if r:IsShown() and r.it and r.it.qid == %d and not r.chainRow then r._scripts.OnEnter(r); return GameTooltip._lines or {} end end
return {}''' % qid).values()]

# The details window's text: name, info, and each shown block's place line
def shown_details():
    res = do('''local d = SterlingQuestDetails
if not (d and d:IsShown()) then return nil end
local out = { name = d.name:GetText(), info = d.info:GetText(), blocks = {} }
for i, b in ipairs(d.blocks) do if b:IsShown() then out.blocks[#out.blocks + 1] = { text = b.text:GetText(), map = b.map:IsShown(), pins = #b.map.st.pinList, paths = #b.map.st.paths } end end
return out''')
    if res is None: return None
    return {"name": str(res["name"]), "info": clean(res["info"]), "blocks": [{"text": clean(b.text), "map": bool(b.map), "pins": int(b.pins), "paths": int(b.paths)} for b in res["blocks"].values()]}

# --- hover
lines = hover(90)
check("hover: starts at the NPC, zone, town and coordinates", any(l.startswith("Starts at  Warden Tal, Riverglades, Westwind Camp (4") for l in lines), lines)
check("hover: ends at, in another zone", any(l == "Ends at  Far Guy, Riverpaw Hollow (10, 10)" for l in lines), lines)
check("hover: no 'click for details' line", not any("details" in l.lower() for l in lines), lines)
lines = hover(92)
check("hover: a quest an item starts says so", any(l == "Starts from an item  Torn Note" for l in lines), lines)

# --- click a row: the details window
do('local p = S.UI_Page("catchup"); for _, r in ipairs(p.planRows) do if r:IsShown() and r.it and r.it.qid == 90 and not r.chainRow then r._scripts.OnClick(r, "LeftButton") end end')
d = shown_details()
check("click a row: the details window opens", d is not None and d["name"] == "Long Road", d)
check("details: levels in the info", d and "Quest 90" in d["info"] and "level 34" in d["info"] and "needs 30" in d["info"], d and d["info"])
check("details: your partner's progress", d and (do('return S.PartnerLabel("Brannoc Ashvale")') + ": turned in") in d["info"], d and d["info"])
check("details: pick up with its place", d and len(d["blocks"]) == 2 and d["blocks"][0]["text"].startswith("Pick up: Warden Tal, Riverglades, Westwind Camp (4"), d)
check("details: hand in in another zone", d and d["blocks"][1]["text"] == "Hand in: Far Guy, Riverpaw Hollow (10, 10)", d)
check("details: a map for each, a pin for every spawn", d and d["blocks"][0]["map"] and d["blocks"][1]["map"] and d["blocks"][0]["pins"] == 2 and d["blocks"][1]["pins"] == 1, d)
check("details: beside the main window, not on it", do('local a, b = SterlingQuestDetails, SterlingQuestFrame; return a:GetLeft() >= b:GetRight() or a:GetRight() <= b:GetLeft()'))

# the small map: a quarter of the zone around the pin, kept inside the zone
m = do('''local m = SterlingQuestDetails.blocks[1].map; local st = m.st
local vw = m.view:GetWidth(); local W = m.canvas:GetWidth()
return { vw = vw, W = W, ox = st.ox, zoom = st.zoom, ok = st.ox <= 0 and st.ox >= vw - W }''')
check("small map: zoomed to a quarter of the zone (twice the view's width)", abs(float(m["W"]) - 2 * float(m["vw"])) < 1.5 and m["zoom"] == 2, dict(m.items()))
check("small map: the zone always covers the view", bool(m["ok"]), dict(m.items()))
do('local m = SterlingQuestDetails.blocks[1].map; m.view._scripts.OnMouseWheel(m.view, 1)')
check("small map: the wheel zooms in", do('return SterlingQuestDetails.blocks[1].map.st.zoom') > 2)

# drag moves it; a drag is not a click
do('''IsMouseButtonDown = function() return true end
GetCursorPosition = function() return 100, 100 end
local m = SterlingQuestDetails.blocks[1].map; OX0 = m.st.ox
m.view._scripts.OnMouseDown(m.view, "LeftButton")
GetCursorPosition = function() return 80, 110 end
m.view._scripts.OnUpdate(m.view, .02)
m.view._scripts.OnMouseUp(m.view, "LeftButton")
IsMouseButtonDown = function() return false end''')
check("small map: dragging moves it", do('return SterlingQuestDetails.blocks[1].map.st.ox ~= OX0 and SterlingQuestDetails.blocks[1].map.st.dragged'))
check("small map: a drag doesn't open the full map", not do('return SterlingQuestMapViewer ~= nil and SterlingQuestMapViewer:IsShown()'))

# a plain click: Sterling's full map, from a made-up session
do('''GetCursorPosition = function() return 100, 100 end
local m = SterlingQuestDetails.blocks[1].map
m.view._scripts.OnMouseDown(m.view, "LeftButton"); m.view._scripts.OnMouseUp(m.view, "LeftButton")''')
sim.pump(1)
check("small map: a click opens Sterling's full map", do('return SterlingQuestMapViewer ~= nil and SterlingQuestMapViewer:IsShown()'))
check("full map: titled with the quest", do('return SterlingQuestMapViewer.title:GetText()') == "Long Road", do('return SterlingQuestMapViewer.title:GetText()'))
check("full map: the made-up session isn't saved", do('for _, s in ipairs(SterlingQuestDB.sessions or {}) do if s.places or s.name == "Long Road" then return false end end return true'))

# the full map shows places, not a recording: marks, no clock times, no playback, and a pin click sets the arrow
m = do('''local w = SterlingQuestMapViewer; local out = { pins = {}, tips = {}, texts = {} }
local function walk(f)
    for _, r in ipairs(f._children) do if r._kind == "FontString" and r._shown and r:GetText() then out.texts[#out.texts + 1] = r:GetText() end end
    for _, c in ipairs(f._children) do
        if c:IsShown() then
            if rawget(c, "list") and rawget(c, "num") then
                out.pins[#out.pins + 1] = c.num:GetText(); c._scripts.OnEnter(c)
                for _, l in ipairs(GameTooltip._lines or {}) do out.tips[#out.tips + 1] = l end
                PIN = c
            end
            walk(c)
        end
    end
end
walk(w)
out.follow, out.world = w.follow:IsShown(), w.world:IsShown()
return out''')
pins, tips, texts = [str(x) for x in m["pins"].values()], [clean(x) for x in m["tips"].values()], [clean(x) for x in m["texts"].values()]
check("full map: a ! on each place it starts", pins == ["!", "!"], pins)
check("full map: the pin names the NPC, spot and what to do", any(t.startswith("Warden Tal (4") for t in tips) and any(t.startswith("Long Road") and t.endswith("pick up") for t in tips), tips)
check("full map: nothing about playback or having done it", not any("playback" in t or "Picked up" in t for t in tips), tips)
check("full map: the side panel lists both places, without clock times", "PICK UP" in texts and "TURN IN" in texts and not any(re.search(r"\d:\d\d", t) for t in texts), texts)
check("full map: no playback buttons", not m["follow"] and m["world"])
do('WP = nil; PIN._scripts.OnMouseUp(PIN, "LeftButton")')
check("full map: a click on a pin sets the arrow", do('return WP ~= nil and WP.map') == 1500)
do('OPENED = nil; OpenWorldMap = function(id) OPENED = id end; SterlingQuestMapViewer.world._scripts.OnClick(SterlingQuestMapViewer.world)')
check("full map: World map opens the game's map on that zone", do('return OPENED') == 1500)
do('S.MapSetSession(nil)'); sim.pump(1)
check("full map: starting or stopping a path leaves it alone", do('return SterlingQuestMapViewer.title:GetText()') == "Long Road")
do('SterlingQuestMapViewer:Hide(); S.ViewerToggle()')
check("full map: gone once closed (nothing to reopen)", not do('return SterlingQuestMapViewer:IsShown()'))

# the place line sets the arrow
do('SterlingQuestDetails.blocks[1].head._scripts.OnClick(SterlingQuestDetails.blocks[1].head)')
wp = do('return WP')
check("place line: sets the TomTom arrow there", wp is not None and wp["map"] == 1500 and abs(float(wp["x"]) - .405) < .001, wp and dict(wp.items()))

# same NPC: one map; started by an item: no map; a wanderer: its path
do('S.UI_QuestDetails(91)')
d = shown_details()
check("same NPC: one block, 'Pick up and hand in'", d and len(d["blocks"]) == 1 and d["blocks"][0]["text"].startswith("Pick up and hand in: Old Marn the Fisher"), d)
do('S.UI_QuestDetails(92)')
d = shown_details()
check("item start: says so, no map", d and d["blocks"][0]["text"] == "Pick up: starts from an item: Torn Note" and not d["blocks"][0]["map"], d)
check("wanderer: its path on the hand-in map", d and d["blocks"][1]["map"] and d["blocks"][1]["paths"] == 1, d)
check("wanderer: the path is drawn", do('local n = 0; for _, l in ipairs(SterlingQuestDetails.blocks[2].map.st.lines) do if l:IsShown() then n = n + 1 end end return n') == 2)
do('S.UI_QuestDetails(92)')
check("the same quest again closes it", shown_details() is None)

# the Path tab: shift-click a step, or click the card's quest name
do('S.CatchupStart("Brannoc Ashvale", 500, true); S.UI_Tab("path"); S.UI_Update()')
qid = do('''IsShiftKeyDown = function() return true end
local p = S.UI_Page("path")
for _, r in ipairs(p.rows) do if r:IsShown() and r.step and r.step.qid then r._scripts.OnMouseUp(r, "LeftButton"); IsShiftKeyDown = function() return false end; return r.step.qid end end
IsShiftKeyDown = function() return false end''')
check("Path: shift-click a step opens its details", qid is not None and do('return SterlingQuestDetails:IsShown() and SterlingQuestDetails.qid') == qid, qid)
do('SterlingQuestDetails:Hide()')
cur = do('local step = S.steps[S.CurrentIndex()]; local c = S.UI_Page("path").card; c.qBtn._scripts.OnClick(c.qBtn); return step and step.qid')
check("Path: the card's quest name opens its details", cur is not None and do('return SterlingQuestDetails:IsShown() and SterlingQuestDetails.qid') == cur, cur)
check("no errors", P.errors() == 0, P.errors())
print("ALL OK" if ok else "SOME FAILED")
