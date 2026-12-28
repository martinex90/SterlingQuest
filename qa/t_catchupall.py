# "All zones" on the Catch-up tab: one path through every zone, worked out in slices over several frames and again at each new
# zone. With Shortest Path Forever (a stand-in here) its travel times pick the next zone and it leads the way there.
import random
import sim
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
ACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true }, told = { Questie = true, TomTom = true } }'
HERE, THERE, FAR = 500, 600, 33
MAPS = { HERE: 1500, THERE: 1600, FAR: 1434 }
BRAN = "Brannoc Ashvale"
# the slowest machine there is: every look at the clock says the slice is used up, so the work stops wherever it may
SLOW = 'local t = 0; debugprofilestop = function() t = t + 9; return t end; local after = C_Timer.After; C_Timer.After = function(d, f) after(math.max(d or 0, .01), f) end'
# Shortest Path Forever's functions for other add-ons: SPF.time[map] = seconds, SPF.log = what was asked
SPF = '''
SPF = { time = {}, log = {}, frames = {}, active = false }
ShortestPathForever = { API = {
    Estimate = function(m, x, y, tm, tx, ty) SPF.log[#SPF.log + 1] = "estimate " .. tm; SPF.frames[NOW] = (SPF.frames[NOW] or 0) + 1; if SPF.why then return nil, SPF.why end return SPF.time[tm] or 500 end,
    Navigate = function(owner, m, x, y, title) if INFIGHT then return false end SPF.log[#SPF.log + 1] = ("go %d %.2f %.2f"):format(m, x, y); SPF.owner = owner; return true end,
    CurrentStop = function(owner) if SPF.owner == owner then return 1 end return nil, "none" end,
    Cancel = function(owner) if SPF.owner ~= owner then return false end SPF.log[#SPF.log + 1] = "cancel"; SPF.owner = nil; return true end,
    Active = function() return SPF.owner ~= nil or SPF.active end,
    Subscribe = function(f) SPF.tell = f; return function() end end } }
'''

class Game:
    # quests = { id: dict(name=, zone=, giver=, ender=, single=, req=, level=, objective=) }; bran = the ids he finished
    def __init__(self, quests, bran, log=(), done=(), order="route", spf=False, sv="", at=HERE):
        self.quests = quests
        sim.reset()
        self.P = sim.Player("Kaelith Emberfall", [(q, quests[q]["name"]) for q in log], [], level=38, account=ACC, questie=True, tomtom=True, pre=SLOW + (SPF if spf else ""))
        self.do('for k in pairs(QUESTIE_Q) do QUESTIE_Q[k] = nil end; DONE = {}; for k in pairs(QDONE or {}) do QDONE[k] = nil end')
        lst = lambda v: "{ " + ", ".join(map(str, v)) + " }" if v else "nil"
        for q, d in quests.items():
            self.do('QUESTIE_Q[%d] = { name = "%s", zoneOrSort = %d, requiredLevel = %d, questLevel = %d, startedBy = { { %d } }, finishedBy = { { %d } }, preQuestSingle = %s, objective = %s, mob = %s }'
                    % (q, d["name"], d.get("zone", HERE), d.get("req", 30), d.get("level", 36), d.get("giver", 10), d.get("ender", d.get("giver", 10)), lst(d.get("single")), d.get("objective") or "nil", d.get("mob") or "nil"))
        self.do('''
QUESTIE_N[13] = { name = "Dock Hand", spawns = { [33] = { { 27, 77 } } } }
QUESTIE_N[14] = { name = "Drowned Mage", spawns = { [700] = { { -1, -1 } } } }
QUESTIE_N[15] = { name = "Wanderer", spawns = { [700] = { { -1, -1 } }, [600] = { { 30, 30 } } } }
ARROWS, REMOVED, INFIGHT = {}, 0, false
TomTom = { AddWaypoint = function(_, m, x, y) ARROWS[#ARROWS + 1] = m; return {} end, RemoveWaypoint = function() REMOVED = REMOVED + 1 end }
InCombatLockdown = function() return INFIGHT end
-- three maps in a row on one continent, 1000 by 1000 yards each: Riverglades, Riverpaw Hollow 2000 yards on, Stranglethorn 6000
local left = { [1500] = 0, [1600] = 2000, [1434] = 6000 }
CreateVector2D = function(x, y) return { x = x, y = y, GetXY = function() return x, y end } end
C_Map.GetWorldPosFromMapPos = function(m, v) if left[m] then return 0, CreateVector2D(left[m] + v.x * 1000, v.y * 1000) end end
PM, PX, PY = %d, 50, 50
C_Map.GetBestMapForUnit = function() return PM end
C_Map.GetPlayerMapPosition = function() return CreateVector2D(PX / 100, PY / 100) end
local DB = QuestieLoader:ImportModule("QuestieDB")
-- 700 is a dungeon without a map; you go in at 80, 20 in Riverpaw Hollow
QuestieLoader:ImportModule("ZoneDB").GetDungeonLocation = function(_, a) return a == 700 and { { 600, 80, 20 } } or nil end
C_Map.GetAreaInfo = function(a) return a == 700 and "The Sunken Halls" or nil end
IsInInstance = function() return INSIDE == true end
local function open(id)
    local q = QUESTIE_Q[id]; if not q or q.requiredLevel > UnitLevel("player") then return false end
    for _, p in ipairs(q.preQuestSingle or {}) do if DONE[p] then return true end end
    return q.preQuestSingle == nil
end
DB.IsDoable = open
DB.IsDoableVerbose = function(id, a) if open(id) then return "Available", true, 0 end return "Unavailable: Incomplete pre-quest", true, 7 end
DB.GetQuest = function(id) local q = QUESTIE_Q[id]; return q and { ObjectiveData = q.mob and { { Type = "monster", Id = q.mob } } or q.objective and { { Type = "event", Text = "Do it", Coordinates = { [q.objective] = { { 50, 50 } } } } } or {} } or nil end
S.ReadCompleted = function() local t = {}; for k in pairs(DONE) do t[k] = true end return t end
SterlingQuestDB.partners = { { name = "%s", on = true, k1 = "aa", k2 = "bb", class = "WARRIOR" } }
SterlingQuestDB.opts.catchupOrder = "%s"
''' % (MAPS[at], BRAN, order))
        for q in done: self.do('DONE[%d] = true' % q)
        rank = ", ".join("[%d] = %d" % (q, i + 1) for i, q in enumerate(bran))
        self.do('S.snaps["%s"] = { log = {}, completed = { %s }, rank = { %s }, ordered = true, rankMax = %d, seq = 3, at = time() - 100, level = 39, source = "live", name = "%s" }; S.Refresh()'
                % (BRAN, ", ".join("[%d] = true" % q for q in bran), rank, len(bran), BRAN))
        self.done = set(done); self.wait(); self.P.chat(); self.P.lua("SPF = rawget(_G, \"SPF\") or {}; SPF.log = {}")

    # one more partner: the quests they finished, and the ones in their log
    def partner(self, name, quests, cls="MAGE", held=()):
        self.do('table.insert(SterlingQuestDB.partners, { name = "%s", on = true, k1 = "aa", k2 = "bb", class = "%s" }); S.snaps["%s"] = { log = { %s }, completed = { %s }, seq = 5, at = time() - 50, level = 39, source = "live", name = "%s" }; S.Refresh()'
                % (name, cls, name, ", ".join('[%d] = { title = "%s" }' % (q, self.quests[q]["name"]) for q in held), ", ".join("[%d] = true" % q for q in quests), name))
    def do(self, code): return self.P.L.eval("function(S) " + code + " end")(self.P.S)
    def wait(self, frames=400): 
        for _ in range(frames): self.P.L.globals().ADVANCE(.02)
    def start(self, zone='"all"', wait=True, who=BRAN):
        r = self.do('return S.CatchupStart("%s", %s)' % (who, zone))
        if wait: self.wait()
        return r
    def steps(self): return [(str(s.kind), int(s.qid)) for s in self.do('return S.steps').values()]
    def left(self): return self.steps()[int(self.do('return S.CurrentIndex()')) - 1:]
    def legs(self): return [str(l.title) for l in self.do('return S.legs').values()]
    def now(self): s = self.do('return S.steps[S.CurrentIndex()]'); return (str(s.kind), int(s.qid)) if s else None
    def at(self, zone, x=50, y=50): self.P.lua("PM, PX, PY = %d, %s, %s" % (MAPS[zone], x, y))
    def spf(self): r = [str(v) for v in self.P.ev("SPF.log").values()]; self.P.lua("SPF.log = {}"); return r
    def events(self, ev="QUEST_LOG_UPDATE", *a): self.P.fire(ev, *a); self.P.fire("QUEST_LOG_UPDATE"); self.wait()
    def take(self, q, complete=False):
        self.P.lua('local at; for i, e in ipairs(QLOG) do if e.id == %d then at = i end end; QLOG[at or #QLOG + 1] = { id = %d, title = "%s", c = %s }' % (q, q, self.quests[q]["name"], "true" if complete else "nil")); self.events("QUEST_ACCEPTED", 1, q)
    def turnin(self, q):
        self.done.add(q)
        self.P.lua('DONE[%d] = true; for i = #QLOG, 1, -1 do if QLOG[i].id == %d then table.remove(QLOG, i) end end; if QDONE then QDONE[%d] = true end' % (q, q, q))
        self.events("QUEST_TURNED_IN", q, 0, 0)
    def chat(self): return self.P.chat()

    # Walks the path on paper. Returns the pick-ups that weren't open by then and the most quests carried at once
    def early(self, carried=0):
        done, bad, most = set(self.done), [], carried
        for kind, q in self.steps():
            if kind in ("pickup", "deliver"):
                if self.quests[q].get("single") and not any(p in done for p in self.quests[q]["single"]): bad.append(q)
                carried += 1; most = max(most, carried)
            if kind in ("turnin", "deliver"): done.add(q); carried -= 1
        return bad, most

Q = {
    51: dict(name="Chain One", giver=11, ender=12),
    52: dict(name="Chain Two", zone=THERE, giver=12, single=[51]),
    53: dict(name="Chain Three", giver=12, ender=10, single=[52]),
    54: dict(name="Loner Here"),
    55: dict(name="Loner Far", zone=FAR, giver=13),
    56: dict(name="Needs What He Skipped", zone=FAR, giver=13, single=[99]),
    99: dict(name="Skipped", zone=FAR, giver=13),
}
bran = [51, 52, 53, 54, 55, 56]

# ---- one path through every zone
g = Game(Q, bran)
g.start(wait=False)
check("the path is worked out over frames, not at once", g.do('return S.CatchupBusy()') is not None and g.steps() == [], g.steps())
g.wait(3); check("the game goes on meanwhile", g.do('return S.CatchupBusy()') is not None)
g.wait()
check("a chain through two zones is one path", [q for k, q in g.steps() if k in ("turnin", "deliver")] == [54, 51, 52, 53, 55], g.steps())
check("zone by zone, the near one before the far one", g.legs() == ["Riverglades", "Riverpaw Hollow", "Riverglades", "Stranglethorn Vale"], g.legs())
check("no pick-up comes too early", g.early()[0] == [], g.steps())
c = " ".join(g.chat())
check("chat says how long and where it starts", "13 steps, 4 stops, shortest route, starting in Riverglades" in c, c)
check("and how many quests stay out", "1 quest stays out" in c, c)
check("it's saved as the path you're on", g.do('return SterlingQuestDB.catchup.zone') == "all" and "in all zones" in g.do('return S.catchupLabel'))
check("no errors", g.P.errors() == 0)

# ---- at each new zone the rest is worked out again
Q2 = dict(Q); Q2[57] = dict(name="Next Level", zone=THERE, giver=12, req=39)
g = Game(Q2, bran + [57]); g.start(); g.chat()
check("a quest above your level isn't in it", 57 not in [q for _, q in g.steps()])
n = len(g.steps())
g.turnin(54); g.take(51)
check("next: hand it in in the next zone", g.now() == ("turnin", 51), g.now())
c = " ".join(g.chat()); check("chat says which zone that is", "in Riverpaw Hollow" in c, c)
g.P.lua("MYLEVEL = 39"); g.at(THERE, 10, 10); g.turnin(51); g.wait()
check("a level gained in between counts from the next zone on", 57 in [q for _, q in g.steps()] or len(g.steps()) == n, g.steps())
g.take(52); g.turnin(52); g.take(53); g.at(HERE)
check("the zone after that has it in the path", 57 in [q for _, q in g.steps()], g.steps())
check("the steps you did are still there", g.steps()[:4] == [("pickup", 51), ("pickup", 54), ("do", 54), ("turnin", 54)], g.steps()[:4])
check("you're on the hand-in here", g.now() == ("turnin", 53), g.now())
i = int(g.do('return S.CurrentIndex()'))
g.do('S.SetLegsAfter(1, { S.legs[2] })'); check("legs after the kept ones are replaced", len(g.legs()) == 2)
check("no errors along the way", g.P.errors() == 0)

g = Game({ 54: Q[54], 55: Q[55], 62: dict(name="Plain", zone=THERE, giver=12) }, [54, 55, 62]); g.start(); before = g.steps()
g.do('HAS = S.HasQuestie; S.HasQuestie = function() return false end'); g.turnin(54); g.do('S.HasQuestie = HAS')
check("Questie not there for a moment: the rest of the path stays", g.steps() == before, g.steps())

# ---- skipped by hand
g = Game({ 60: dict(name="Not This One"), 61: dict(name="Its Follow-up", zone=THERE, giver=12, single=[60]), 62: dict(name="Plain", zone=THERE, giver=12), 63: dict(name="Far One", zone=FAR, giver=13) }, [60, 61, 62, 63])
g.start()
check("the follow-up is in at first", 61 in [q for _, q in g.steps()])
while g.now()[1] == 60: g.do('SterlingQuestDB.manual[S.CurrentIndex()] = true; S.Recalc(false)'); g.wait()
check("a quest you checked off by hand doesn't come back in the next zone", 60 not in [q for _, q in g.left()], g.left())
check("nor does what it opens", 61 not in [q for _, q in g.left()], g.left())
check("the rest does", [q for k, q in g.left() if k == "turnin"] == [62, 63], g.left())
check("your check-offs are kept", g.do('return SterlingQuestDB.manual[1]') == True)
before = g.steps()
g.do('SterlingQuestDB.manual[1] = nil; S.Recalc(false)'); g.wait()
check("going back to an earlier step leaves the path alone", g.steps() == before and g.now() == ("pickup", 60), g.now())
g.start(); check("Restart brings it all back", { 60, 61, 62, 63 } == { q for _, q in g.steps() }, g.steps())

# ---- your quest log has room for so many
many = { 100 + i: dict(name="Quest %d" % i, objective=THERE) for i in range(30) }
g = Game(many, list(many)); g.P.lua("C_QuestLog = C_QuestLog or {}; C_QuestLog.GetMaxNumQuestsCanAccept = function() return 8 end"); g.start()
bad, most = g.early()
check("never more quests at once than your log holds", most <= 8, most)
check("and all of them are in the path", len([1 for k, _ in g.steps() if k == "turnin"]) == 30, len(g.steps()))
g = Game(many, list(many)[5:], log=list(many)[:5]); g.P.lua("C_QuestLog = C_QuestLog or {}; C_QuestLog.GetMaxNumQuestsCanAccept = function() return 5 end"); g.start()
check("a log full of other quests doesn't leave you without a path", len([1 for k, _ in g.steps() if k == "turnin"]) == 25, len(g.steps()))

# ---- what's too hard waits, what's easy isn't worth a trip
g = Game({ 70: dict(name="Hard Here", level=44), 71: dict(name="Fits Far", zone=FAR, giver=13), 72: dict(name="Easy Near", zone=THERE, giver=12, level=12), 73: dict(name="Fits Here") }, [70, 71, 72, 73])
g.start()
check("fitting quests first, then easy ones, the hard one last", [q for k, q in g.steps() if k == "turnin"] == [73, 71, 72, 70], g.steps())

# ---- a quest in your log, and one with its objective in another zone
g = Game({ 80: dict(name="Skipped by Him", zone=THERE, giver=12), 81: dict(name="After It", single=[80]), 82: dict(name="Do It There", objective=THERE) }, [81, 82], log=[80])
g.start()
check("a quest he skipped that you hold opens its follow-up", [q for k, q in g.steps() if k == "turnin"][-1] == 81 and g.early()[0] == [], g.steps())
check("you do the objective while you're in that zone", g.legs() == ["Riverglades", "Riverpaw Hollow", "Riverglades"], (g.legs(), g.steps()))

# ---- dungeons: Questie has no spots inside them, only the entrance
D = { 90: dict(name="Mage Hunt", zone=700, mob=14), 91: dict(name="Halls and Back", zone=700, giver=13, mob=14), 92: dict(name="Plain", zone=THERE, giver=12), 93: dict(name="Sample", zone=700, objective=700) }
g = Game(D, [90, 91, 92, 93]); g.start()
stops = lambda: [(str(l.title), [(str(s.kind), int(s.qid)) for s in l.steps.values()]) for l in g.do('return S.legs').values()]
at = lambda title: [i for i, (t, _) in enumerate(stops()) if t == title]
check("a dungeon is a stop of its own", len(at("The Sunken Halls")) == 1 and set(stops()[at("The Sunken Halls")[0]][1]) == { ("do", 90), ("do", 91), ("do", 93) }, stops())
check("you go in once, with every quest for it", at("The Sunken Halls")[0] > at("Stranglethorn Vale")[0], stops())
s = g.do('for _, s in ipairs(S.steps) do if s.kind == "do" and s.qid == 90 then return s end end')
check("the arrow points at the entrance", (int(s.map), s.x, s.y) == (1600, 80, 20) and s.place == "The Sunken Halls", (s.map, s.x, s.y, s.place))
check("a dungeon quest nobody knows the spot of goes there too", ("do", 93) in stops()[at("The Sunken Halls")[0]][1])
check("the zone list calls it the same", "The Sunken Halls" in [str(z.name) for z in g.do('return S.CatchupZones("%s")' % BRAN).values()])
g = Game({ 90: D[90], 94: dict(name="Second Run", zone=700, single=[90], mob=14) }, [90, 94]); g.start()
check("a quest that only opens after the dungeon doesn't keep you out of it", len(at("The Sunken Halls")) == 2 and g.early()[0] == [], stops())
g = Game({ 95: dict(name="Outside Too", mob=15) }, [95]); g.start()
check("a monster that's outside as well: outside", at("The Sunken Halls") == [] and at("Riverpaw Hollow") == [1], stops())
g = Game({ 90: D[90] }, [90]); g.start(zone=700)
s = g.do('for _, s in ipairs(S.steps) do if s.kind == "do" then return s end end'); check("the dungeon's own path has the entrance as well", s is not None and int(s.map) == 1600 and s.x == 80, s and s.map)
g = Game({ 90: D[90] }, [90], spf=True); g.start(); g.spf(); g.P.lua('C_QuestLog.GetQuestObjectives = function() return { { text = "0/8 Drowned Mage slain", finished = false } } end'); g.take(90)
c = " ".join(g.chat()); check("chat names the dungeon and where it is", "Do Mage Hunt" in c and "at The Sunken Halls, in Riverpaw Hollow, about" in c, c)
g.do('QUESTIE_Q[90].finishedBy = { { 14 } }'); sp = g.do('return S.SpotText(S.QuestLocations(90).turnin)'); check("a quest giver inside a dungeon: its name and the entrance", str(sp).startswith("Drowned Mage, The Sunken Halls, entrance in ") and str(sp).endswith("(80, 20)"), sp)
card = g.do('S.UI_Toggle(true); S.UI_Tab("path"); S.UI_Update(); return S.UI_Page("path").card.npc:GetText()')
check("so does the Path card, with what's left to do", "The Sunken Halls|r, entrance in" in card and "0/8 Drowned Mage slain" in card, card)
check("the way to the entrance", "go 1600 0.80 0.20" in g.spf())
g.P.lua('INSIDE = true; PM = nil; C_QuestLog.GetQuestObjectives = function() return { { text = "8/8 Drowned Mage slain", finished = true } } end'); g.take(90, complete=True); check("done inside: the way out isn't asked for in there", not any(l.startswith("go") for l in g.spf()) and g.now() == ("turnin", 90), g.now())
g.P.lua("INSIDE = false; PM = 1600"); g.P.fire("PLAYER_ENTERING_WORLD", False, False); g.wait(); log = g.spf(); check("but once you're out", any(l.startswith("go 1500") for l in log), log)

# ---- a level that's only on paper
g = Game({ 96: dict(name="Craftsman's Writ", req=10, level=60), 97: dict(name="Fits Far", zone=FAR, giver=13), 98: dict(name="Hard Here", level=44), 95: dict(name="Far Writ", zone=THERE, giver=12, req=10, level=60) }, [95, 96, 97, 98]); g.start()
check("a writ (level 60, needs 10) isn't a hard quest, but no reason to travel first either", [q for k, q in g.steps() if k == "turnin"] == [96, 97, 95, 98], g.steps())

# ---- the end of it
g = Game({ 54: Q[54], 55: Q[55] }, [54, 55]); g.start(); g.chat()
g.take(54); g.turnin(54); g.at(FAR); g.take(55); g.chat(); g.turnin(55)
c = [t for t in g.chat() if "omplete" in t]
check("the end says so, once", len(c) == 1 and "You're caught up. Path complete." in c[0], c)
g = Game(Q2, [54, 57]); g.start(); g.chat(); g.P.lua("MYLEVEL = 39"); g.turnin(54); c = " ".join(g.chat())
check("quests that opened up since are added at the end", "3 more steps opened up. Next: Pick up Next Level" in c and g.now() == ("pickup", 57), (c, g.now()))
g = Game({ 54: Q[54], 56: Q[56], 99: Q[99] }, [54, 56]); g.start(); g.chat(); g.turnin(54); c = " ".join(g.chat())
check("what's left says what it waits for", "The rest needs Skipped first, in Stranglethorn Vale." in c, c)
g = Game({ 56: Q[56], 99: Q[99] }, [56]); g.start(); c = " ".join(g.chat())
check("nothing to do: chat says why and there's no path", "Nothing you can catch up on right now. It needs Skipped first" in c and g.steps() == [] and g.do('return S.catchupLabel') is None, c)

# ---- stopping, another path, a /reload
g = Game(Q, bran); g.start(wait=False); g.wait(2); g.do('S.StopFollowing()'); g.wait()
check("stopped while it was being worked out: no path turns up", g.steps() == [] and g.do('return S.CatchupBusy()') is None)
g = Game(Q, bran); g.start(wait=False); g.wait(2); g.start(zone=FAR); check("another zone picked meanwhile wins", { q for _, q in g.steps() } == { 55 }, g.steps())
g = Game(Q, bran); g.do('SterlingQuestDB.catchup = { who = "%s", zone = "all", name = "all zones" }; S.CatchupRestore()' % BRAN); g.wait()
check("the path is back after a /reload, without a word in chat", len(g.legs()) == 4 and g.chat() == [], g.legs())
g = Game({ 60: dict(name="Not This One"), 62: dict(name="Plain", zone=THERE, giver=12) }, [60, 62]); g.start()
g.do('SterlingQuestDB.manual[1] = true; S.Recalc(false)'); before = g.steps(); g.P.fire("PLAYER_ENTERING_WORLD", False, False); g.wait()
check("a loading screen (a boat, a portal) leaves the path and its check-offs alone", g.steps() == before and g.do('return SterlingQuestDB.manual[1]') == True and g.now() == ("do", 60), g.now())
g = Game(Q, bran); g.start(wait=False); g.wait(4); g.do('S.snaps["%s"].seq = 4; S.snaps["%s"].completed[99] = true' % (BRAN, BRAN)); g.wait()
check("his quests changed meanwhile: they count", 99 in [q for _, q in g.steps()] and 56 in [q for _, q in g.steps()], g.steps())

# ---- their order
g = Game(Q, [55, 54, 51, 52, 53], order="theirs"); g.start()
check("their order works across zones too", [q for k, q in g.steps() if k == "turnin"] == [55, 54, 51, 52, 53] and g.early()[0] == [], g.steps())
check("with a leg for each stretch", g.legs()[0] == "Stranglethorn Vale" and len(g.legs()) > 3, g.legs())

# ---- Shortest Path Forever picks the next zone and leads the way
T = { 54: Q[54], 55: Q[55], 62: dict(name="Plain", zone=THERE, giver=12) }
g = Game(T, [54, 55, 62]); g.start(); check("without it the nearer zone comes next", g.legs() == ["Riverglades", "Riverpaw Hollow", "Stranglethorn Vale"], g.legs())
g = Game(T, [54, 55, 62], spf=True); g.P.lua("SPF.time = { [1600] = 900, [1434] = 60 }"); g.start()
check("with it the one you reach sooner (a flight, a boat)", g.legs() == ["Riverglades", "Stranglethorn Vale", "Riverpaw Hollow"], g.legs())
log = g.spf()
check("it's asked once for each zone you could go to", sorted(log) == ["estimate 1434", "estimate 1600"], log)
check("one a frame", max(g.P.ev("SPF.frames").values()) == 1)
check("no route is asked for inside a zone", not any(l.startswith("go") for l in log), log)
arrows = len(list(g.P.ev("ARROWS").values()))
g.take(54); g.turnin(54); log = g.spf()
check("on to the next zone: a route there, to the quest giver", "go 1434 0.27 0.77" in log, log)
check("our arrow is up until that route is ready", list(g.P.ev("ARROWS").values())[-1] == 1434)
c = " ".join(g.chat()); check("chat says how far it is", "in Stranglethorn Vale, about 1 min away" in c, c)
r = g.P.ev("REMOVED"); g.P.lua("SPF.tell({ started = true })"); check("a route being worked out leaves our arrow alone", g.P.ev("REMOVED") == r)
g.P.lua("SPF.tell({ replan = true })"); check("a route that's ready takes over from it", g.P.ev("REMOVED") == r + 1)
g.at(FAR, 27, 77); a = len(list(g.P.ev("ARROWS").values())); g.P.lua("SPF.owner = nil; SPF.tell({ ended = true })")
check("you're there: our arrow is back", len(list(g.P.ev("ARROWS").values())) == a + 1)
g.spf(); g.take(55); check("the next step in the same zone asks for nothing", not any(l.startswith("go") for l in g.spf()))
g.turnin(55); check("the way to the last zone", "go 1600 0.10 0.10" in g.spf())
g.do('S.testMode = { level = 38 }; S.TripTo(nil); S.TripTo(S.steps[1]); S.testMode = nil'); check("test mode leaves the route alone", g.spf() == [])
g.do('S.StopFollowing()'); check("Clear ends the route too", g.spf() == ["cancel"])

g = Game(T, [54, 55, 62], spf=True); g.start(); g.spf(); g.take(54); g.P.lua("INFIGHT = true"); g.turnin(54)
check("in a fight the route waits", not any(l.startswith("go") for l in g.spf()))
g.P.lua("INFIGHT = false"); g.P.fire("PLAYER_REGEN_ENABLED"); check("and starts after it", any(l.startswith("go") for l in g.spf()))
g = Game(T, [54, 55, 62], spf=True); g.P.lua("SPF.active = true"); g.start(); g.spf(); g.turnin(54)
check("a route of your own is left alone", not any(l.startswith("go") or l == "cancel" for l in g.spf()))
g = Game(T, [54, 55, 62], spf=True); g.do('SterlingQuestDB.opts.catchupTrips = false'); g.start(); g.spf(); g.turnin(54)
check("switched off in Options: no route", not any(l.startswith("go") for l in g.spf()))
g = Game(T, [54, 55, 62], spf=True); g.do('SterlingQuestDB.path = false'); g.start(); g.spf(); g.turnin(54)
check("no route when Auto arrow is off", not any(l.startswith("go") for l in g.spf()))
g = Game(T, [54, 55, 62], spf=True); g.P.lua('SPF.why = "loading"'); g.start(); check("still loading: asked once, then our own guess", g.spf() == ["estimate 1600"] and len(g.legs()) == 3, g.legs())
g = Game(T, [54, 55, 62], spf=True); g.start(zone=FAR); check("a path for one zone gets the way there too", "go 1434 0.27 0.77" in g.spf())
g = Game(T, [54, 55, 62], spf=True, at=THERE); g.P.lua("SPF.time = { [1500] = 900, [1434] = 60 }"); g.do('DONE[62] = true; S.Refresh()'); g.start()
check("nothing to do where you are: the first zone is picked by time as well", g.legs()[0] == "Stranglethorn Vale", g.legs())
g = Game(T, [54, 55, 62], spf=True); g.P.lua('ShortestPathForever.API.Estimate = function() error("boom") end; ShortestPathForever.API.Navigate = ShortestPathForever.API.Estimate'); g.start(); g.turnin(54)
check("an error in it doesn't stop ours", len(g.legs()) == 3 and g.now() is not None and g.P.errors() == 0 and not any("snag" in t for t in g.chat()), g.legs())

# ---- the Catch-up tab
g = Game(Q, bran); g.do('S.UI_Toggle(true); S.UI_Tab("catchup"); S.UI_Update()'); g.wait()
rows = lambda: [str(r.text.GetText(r.text)).split(" (|c")[0] for r in g.do('return S.UI_Page("catchup").zoneRows').values() if r.IsShown(r)]
check("All zones is the first row, then the zones", rows()[0] == "All zones" and "Riverglades" in rows(), rows())
check("it opens on the zone you're in", g.do('return S.UI_Page("catchup").zone') == HERE)
g.do('local page = S.UI_Page("catchup"); page.zoneOffset = 50; S.UI_Update()'); check("it stays on top when the list scrolls", rows()[0] == "All zones" and len(rows()) == 4, rows())
g.do('local page = S.UI_Page("catchup"); page.zoneRows[1]:GetScript("OnClick")(page.zoneRows[1])')
plan = lambda: [(str(r.text.GetText(r.text)), str(r.meta.GetText(r.meta)), str(r.lvl.GetText(r.lvl))) for r in g.do('return S.UI_Page("catchup").planRows').values() if r.IsShown(r)]
check("picked: it says it's working on it", "Working out the path" in g.do('return S.UI_Page("catchup").planEmpty:GetText()'))
g.wait(); p = plan()
check("then the zones in path order, with steps and levels", [t[0].split("|r ")[1][:2] for t in p if ".  |c" in t[0]] == ["1.", "2.", "3.", "4."] and "Riverglades" in p[0][0] and "Stranglethorn Vale" in p[-1][0] and p[0][1:] == ("4 steps", "36"), p)
check("the first stop shows its quests and what you do for them", "Chain One" in p[1][0] and p[1][1] == "pick up" and "Loner Here" in p[2][0] and p[2][1] == "pick up, do, turn in" and "Riverpaw Hollow" in p[3][0], p)
click = lambda text: g.do('for _, r in ipairs(S.UI_Page("catchup").planRows) do if r:IsShown() and r.text:GetText():find("%s", 1, true) then r:GetScript("OnClick")(r) return true end end' % text)
click("Riverpaw Hollow"); p = plan(); check("a click on a stop shows its quests", len(p) == 9 and "Chain One" in p[4][0] and p[4][1] == "turn in" and "Chain Two" in p[5][0], p)
click("1.  "); click("Riverpaw Hollow"); check("another click hides them", len(plan()) == 4, plan())
click("Stranglethorn Vale"); check("the last one too", len(plan()) == 5 and "Loner Far" in plan()[4][0], plan())
click("Loner Far"); check("a click on a quest under a stop opens its details", g.do('return SterlingQuestDetails ~= nil and SterlingQuestDetails:IsShown() and SterlingQuestDetails.qid') == 55)
g.do('SterlingQuestDetails:Hide()')
check("the line above says what's in it", "6 quests to go" in g.do('return S.UI_Page("catchup").summary:GetText()') and "The path has 4 stops:" in g.do('return S.UI_Page("catchup").summary:GetText()'), g.do('return S.UI_Page("catchup").summary:GetText()'))
check("looking at it starts nothing", g.steps() == [] and g.do('return S.catchupLabel') is None)
check("Show on map is for one zone", not g.do('return S.UI_Page("catchup").map:IsEnabled()'))
g.do('local page = S.UI_Page("catchup"); page.start:GetScript("OnClick")(page.start)')
check("Start path opens the Path tab, which says what's going on", g.do('return S.UI_CurrentTab()') == "path" and "Working out the path" in g.do('return S.UI_Page("path").card.q:GetText()'))
g.wait(); check("and then has the first step", "Loner Here" in g.do('return S.UI_Page("path").card.q:GetText()') or "Chain One" in g.do('return S.UI_Page("path").card.q:GetText()'), g.do('return S.UI_Page("path").card.q:GetText()'))
g.at(THERE); g.do('S.UI_Tab("catchup"); S.UI_Update()'); check("on that path the tab opens on All zones, wherever you are", g.do('return S.UI_Page("catchup").zone') == "all" and g.do('return S.UI_Page("catchup").start:GetText()') == "Restart")
g = Game({ 54: Q[54] }, [54]); g.do('S.UI_Toggle(true); S.UI_Tab("catchup"); S.UI_Update()'); check("one zone only: no All zones row", rows() == ["Riverglades"], rows())
check("no errors on the tab", g.P.errors() == 0)

# ---- several partners at once
YSO, BREG = "Ysolde Fen", "Bregan Holt"
P = { 100: dict(name="Both Did"), 101: dict(name="Only Bran"), 102: dict(name="Only Ysolde"), 103: dict(name="Ysolde There", zone=THERE, giver=12), 104: dict(name="Holds It") }
g = Game(P, [100, 101], order="theirs"); g.partner(YSO, [100, 102, 103], held=[104])
both = str(g.do('return S.CatchupJoin({ "%s", "%s" })' % (YSO, BRAN)))
zones = lambda who: { str(z.name): sorted(z.quests.values()) for z in g.do('return S.CatchupZones("%s")' % who).values() }
check("one name for both, the same whoever is ticked first", both == BRAN + "+" + YSO == g.do('return S.CatchupJoin({ "%s", "%s" })' % (BRAN, YSO)), both)
check("their quests in one list, each of them once", zones(both) == { "Riverglades": [100, 101, 102], "Riverpaw Hollow": [103] }, zones(both))
check("a partner alone keeps their own", zones(BRAN) == { "Riverglades": [100, 101] } and zones(YSO) == { "Riverglades": [100, 102], "Riverpaw Hollow": [103] })
g.do('SterlingQuestDB.opts.catchupLog = true'); check("what one of them only holds comes along when you ask for that", 104 in zones(both)["Riverglades"]); g.do('SterlingQuestDB.opts.catchupLog = nil')
who = lambda q: [(str(d.name), str(d.how)) for d in g.do('return S.CatchupDoers("%s", %d)' % (both, q)).values()]
check("who did it", who(100) == [(BRAN, "done"), (YSO, "done")] and who(102) == [(YSO, "done")] and who(104) == [(YSO, "log")])
g.start(who=both); c = " ".join(g.chat())
check("one path for all of them", { q for _, q in g.steps() } == { 100, 101, 102, 103 } and "in all zones" in g.do('return S.catchupLabel') and "2 partners" in g.do('return S.catchupLabel'), g.steps())
check("in the shortest order, also when one partner's order is chosen", "shortest route" in c and "send the order" not in c and g.do('return S.CatchupOrder("%s")' % both) == "route" and g.do('return S.CatchupOrder("%s")' % BRAN) == "theirs", c)
g.do('S.snaps["%s"].completed[104] = true; S.snaps["%s"].seq = 6' % (YSO, YSO)); check("a quest one of them hands in shows up", 104 in zones(both)["Riverglades"])
g.do('S.catchupLabel = nil; S.CatchupRestore()'); g.wait(); check("the path is there again after a /reload", g.do('return SterlingQuestDB.catchup.who') == both and len(g.legs()) == 2, g.legs())
g.do('S.CatchupStart("%s", 500)' % both); check("one zone works too", { q for _, q in g.steps() } == { 100, 101, 102, 104 } and "2 partners in Riverglades" in g.do('return S.catchupLabel'), g.steps())
g.do('S.RemovePartner = S.RemovePartner; S.snaps["%s"] = nil' % YSO); check("one of them removed: the other one's quests", zones(both) == zones(BRAN) and g.do('return S.CatchupLabel("%s")' % both) == g.do('return S.PartnerLabel("%s")' % BRAN), zones(both))
check("no errors with several partners", g.P.errors() == 0)

# the tab: tick boxes, initials, who did what
g = Game(P, [100, 101], order="theirs"); g.partner(YSO, [100, 102, 103], held=[104]); g.partner(BREG, [100, 103], cls="WARRIOR")
g.P.lua('RAID_CLASS_COLORS = { WARRIOR = { r = .78, g = .61, b = .43 }, MAGE = { r = .25, g = .78, b = .92 } }; C_ClassColor = false')
g.do('S.UI_Toggle(true); S.UI_Tab("catchup"); S.UI_Update()'); g.wait()
menu = lambda: [(str(r.text.GetText(r.text)), bool(r.box.IsShown(r.box)), bool(r.check.IsShown(r.check))) for r in g.do('return SterlingQuestMenu1.rows').values() if r.IsShown(r)] if g.do('return SterlingQuestMenu1 ~= nil and SterlingQuestMenu1:IsShown()') else None
tick = lambda name: (g.do('for _, r in ipairs(SterlingQuestMenu1.rows) do if r:IsShown() and r.text:GetText():find("%s", 1, true) then r:GetScript("OnClick")(r) return end end' % name), g.wait())
press = lambda what: g.do('local b = S.UI_Page("catchup").%s; b:GetScript("OnClick")(b)' % what)
by = lambda: { str(r.it.name): [str(m.GetText(m) or "") for m in r.by.values()] for r in g.do('return S.UI_Page("catchup").planRows').values() if r.IsShown(r) and r.it and r.by }
hdr = lambda: bool(g.do('return S.UI_Page("catchup").hdrWho:IsShown()'))
press("who"); m = menu(); check("every partner has a box, the first one is ticked", len(m) == 3 and all(b for _, b, _ in m) and [t for _, _, t in m] == [True, False, False], m)
check("with one partner there's no Who column", not hdr() and all(not any(v) for v in by().values()), by())
tick("Ysolde"); m = menu(); check("a tick adds one and the menu stays open", m is not None and [t for _, _, t in m] == [True, True, False] and g.do('return S.catchupWho') == both, m)
b = by(); clean = lambda v: [t.split("|r")[0][-1:] if t else "" for t in v]
check("initials say who did it, each in a place of its own", hdr() and clean(b["Both Did"][:2]) == ["B", "Y"] and clean(b["Only Bran"][:2]) == ["B", ""] and clean(b["Only Ysolde"][:2]) == ["", "Y"], b)
check("in their class colours", b["Both Did"][:2] == ["|cffc79c6eB|r", "|cff40c7ebY|r"], b["Both Did"])
check("the line above speaks of all of them", "they finished 3 here" in g.do('return S.UI_Page("catchup").summary:GetText()'), g.do('return S.UI_Page("catchup").summary:GetText()'))
check("the button says how many", g.do('return S.UI_Page("catchup").who.text:GetText()') == "2 partners")
g.P.lua('TIPS = {}; hooksecurefunc = hooksecurefunc or function() end; local add = GameTooltip.AddLine; GameTooltip.AddLine = function(self, t, ...) TIPS[#TIPS + 1] = tostring(t); return add(self, t, ...) end')
g.do('for _, r in ipairs(S.UI_Page("catchup").planRows) do if r:IsShown() and r.it and r.it.qid == 100 then r:GetScript("OnEnter")(r) end end')
tips = [str(t) for t in g.P.ev("TIPS").values()]; check("the tooltip has their names", sum("turned in" in t for t in tips) == 2 and any("Ysolde" in t for t in tips), tips)
tick("Bregan"); b = by(); two = [t.split("|r")[0][10:] for t in b["Both Did"]]
check("two names with the same first letter get the next one that differs", sorted(two) == ["Ba", "Be", "Y"], two)
press("order"); m = menu(); check("their order can't be chosen for several", "one partner at a time" in m[1][0] and g.do('return S.UI_Page("catchup").order.text:GetText()') == "Shortest", m)
press("who"); tick("Bran"); tick("Bregan"); check("a tick off takes one away", g.do('return S.catchupWho') == YSO and not hdr() and set(by()) == { "Both Did", "Only Ysolde" }, by())
tick("Ysolde"); check("the last one stays ticked", g.do('return S.catchupWho') == YSO)
tick("Bran"); g.do('S.catchupWho = nil; S.UI_Update()'); check("the ticks are kept for next time", g.do('return S.catchupWho') == both)
g.do('local page = S.UI_Page("catchup"); page.zoneRows[1]:GetScript("OnClick")(page.zoneRows[1])'); g.wait(); p = plan()
check("All zones: one path, with who did what under each stop", len(g.do('return S.CatchupOverview("%s").legs' % both)) == 2 and clean(by()["Both Did"][:2]) == ["B", "Y"], p)
tick("Bregan"); check("another tick works it out again", "3 partners" == g.do('return S.UI_Page("catchup").who.text:GetText()') and len(plan()) > 0, plan())
press("start"); g.wait(); check("Start path follows them all", g.do('return SterlingQuestDB.catchup.who').count("+") == 2 and { q for _, q in g.steps() } == { 100, 101, 102, 103 }, g.steps())
g.do('S.UI_Tab("catchup"); S.UI_Update()'); check("and the button says Restart", g.do('return S.UI_Page("catchup").start:GetText()') == "Restart")
for i in range(3): g.partner("Extra%s Person" % "abc"[i], [100, 101] if i else [101])
for i in range(3): press("who"); tick("Extra" + "abc"[i])
b = by(); check("more than four: how many of them", b["Both Did"][0] == "5/6" and b["Only Bran"][0] == "4/6", b)
g.do('S.UI_Toggle(false); S.CatchupPick("%s"); S.CatchupPick(S.CatchupJoin({ "%s", "%s", "Extraa Person" }))' % (BRAN, BRAN, YSO))
check("no errors on the tab with several", g.P.errors() == 0)

# a tick while the first list is still being worked out: the new one comes, not the old one
g = Game({ q: dict(name="Many %d" % q, zone=random.Random(q).choice([HERE, THERE, FAR]), giver=10) for q in range(300, 420) }, range(300, 400)); g.partner(YSO, range(350, 420))
g.do('S.UI_Toggle(true); S.UI_Tab("catchup"); S.UI_Page("catchup").zone = "all"; S.UI_Update()'); g.wait(5)
g.do('S.CatchupPick("%s"); S.UI_Update()' % both); g.wait(5); g.do('S.CatchupPick("%s"); S.UI_Update()' % BRAN); g.wait(5); g.do('S.CatchupPick("%s"); S.UI_Update()' % both)
g.wait(3000); legs = g.do('return S.CatchupOverview("%s").legs' % both)
check("ticks while it's working: the list for the last ones", legs is not None and len({ int(q.it.qid) for l in legs.values() for q in l.quests.values() }) == 120 and "120 quests" in g.do('return S.UI_Page("catchup").summary:GetText()'), g.do('return S.UI_Page("catchup").summary:GetText()'))
check("no errors", g.P.errors() == 0)

# for any two partners: the same path as for one who did it all
random.seed(5); other = 0
for n in range(12):
    quests = {}
    for q in range(200, 200 + random.randint(4, 20)):
        zone = random.choice([HERE, THERE, FAR]); who = { HERE: 10, THERE: 12, FAR: 13 }
        quests[q] = dict(name="Quest %d" % q, zone=zone, giver=who[zone], single=[random.choice(list(quests))] if quests and random.random() < .4 else None, objective=random.choice([None, HERE, THERE, FAR, 700]))
    one, two = random.sample(list(quests), len(quests) // 2), random.sample(list(quests), len(quests) // 2)
    g = Game(quests, one); g.partner(YSO, two); g.start(who=both); pair = g.steps()
    g = Game(quests, sorted(set(one) | set(two))); g.start(); other += pair != g.steps()
check("the path for two is the one for a partner who did both their quests", other == 0, other)

# ---- random chains over three zones, both orders: never a pick-up too early, never one left out that could be done
random.seed(11)
bad = lost = errors = 0
for n in range(40):
    quests = {}
    for q in range(200, 200 + random.randint(3, 25)):
        zone = random.choice([HERE, THERE, FAR]); who = { HERE: 10, THERE: 12, FAR: 13 }
        quests[q] = dict(name="Quest %d" % q, zone=zone, giver=who[zone], ender=who[random.choice([HERE, THERE, FAR])], level=random.choice([12, 36, 45]),
                         single=[random.choice(list(quests))] if quests and random.random() < .5 else None, objective=random.choice([None, HERE, THERE, FAR, 700]))
    g = Game(quests, random.sample(list(quests), len(quests)), order=random.choice(["route", "theirs"]), spf=random.random() < .5)
    g.start(); bad += len(g.early()[0]); lost += len(quests) - len({ q for k, q in g.steps() if k in ("turnin", "deliver") }); errors += g.P.errors()
check("40 random sets of chains: no pick-up too early", bad == 0, bad)
check("and every quest is in the path", lost == 0, lost)
check("no errors in them", errors == 0, errors)
print("ALL OK" if ok else "SOME FAILED")
