import sim, re
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
ACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true }, told = { Questie = true, TomTom = true } }'
SV = ACC + '\nSterlingQuestDB = { opts = { chat_sync = 1 }, partners = { { name = "Kaelith", on = true } } }'
P = sim.Player("Brannoc Ashvale", [(1, "A")], [], level=41, sv=SV)
L, S = P.L, P.S
def do(code): return L.eval("function(S) " + code + " end")(S)
do('STATE = "on"; SRC = "guild"; S.PartnerStatus = function(n) if STATE == "on" then return true, SRC elseif STATE == "off" then return false, SRC else return false, nil end end; S.RequestPartner = function() end; S.AutoSync = function() end')
sim.pump(40)
SEEN = [0]
def notes():
    SEEN[0] += sum(1 for c in P.chat() if "is online" in str(c)); return SEEN[0]
P.fire("GUILD_ROSTER_UPDATE"); base = notes()
check("first sighting after login can note once", base <= 1, base)
def roster(state, wait):
    do('STATE = "%s"' % state); sim.pump(wait); P.fire("GUILD_ROSTER_UPDATE")
# roster can't find them for a long stretch (empty list), then finds them
for _ in range(6): roster("unknown", 60)
roster("on", 5)
check("an empty roster read for 6 minutes doesn't make a new 'is online'", notes() == base, notes())
# they were whispering us recently, roster says offline for a while
do('S.LastHeard = function() return 100 end')
for _ in range(5): roster("off", 60)
roster("on", 5)
check("heard from them in the last 10 min: no 'is online'", notes() == base, notes())
# a real logout: roster says offline, nothing heard, 4 minutes, then back
do('S.LastHeard = function() return nil end')
sim.pump(700)
for _ in range(5): roster("off", 60)
roster("on", 5)
check("a real logout and back still notes it", notes() == base + 1, notes())
# Quiet chat detail: no line
do('SterlingQuestDB.opts.chat_sync = 0')
sim.pump(700)
for _ in range(5): roster("off", 60)
roster("on", 5)
check("Quiet sync chat: no line", notes() == base + 1, notes())
check("no Lua errors", P.errors() == 0, P.errors())
# ---------- the sharing window when a partner joins your group
GACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true }, told = { Questie = true, TomTom = true } }'
GROUPED = '''IsInGroup = function() return true end; IsInRaid = function() return false end; GetNumGroupMembers = function() return 2 end; UnitIsConnected = function() return true end
local unitName = UnitName; UnitName = function(u) if u == "party1" then return "Brannoc Ashvale" elseif u == "party2" then return nil end return unitName(u) end'''
def grouping(event_alone=False, already=False, offer=None):
    sim.reset()
    g = sim.Player("Kaelith Emberfall", [(188, "Tiger Mastery")], [185], account=GACC, sv='SterlingQuestDB = { partners = { { name = "Brannoc Ashvale", on = true } } }', pre=GROUPED if already else None)
    h = sim.Player("Brannoc Ashvale", [(200, "Raptor Mastery")], [185], account=GACC); h.S.AddPartner("Kaelith Emberfall", True)
    if already or event_alone: g.fire("GROUP_ROSTER_UPDATE")
    sim.pump(20); g.S.SyncWith("Brannoc Ashvale", "full"); sim.pump(40)
    if offer: g.L.eval('function(S) S.ShareCandidates = function() return { %s, hidden = { theirs = 0, mine = 0 } } end end' % offer)(g.S)
    if not already: g.lua(GROUPED)
    g.fire("GROUP_ROSTER_UPDATE"); sim.pump(1); g.fire("GROUP_ROSTER_UPDATE"); sim.pump(10)
    return g, g.ev('SterlingQuestShare ~= nil and SterlingQuestShare:IsShown() == true')
g, up = grouping(); check("a partner joins, the first group event since login: the sharing window opens", up); e = g.errors()
g, up = grouping(event_alone=True); check("a group event before that changes nothing", up); e += g.errors()
g.lua('SterlingQuestShare:Hide()'); g.fire("GROUP_ROSTER_UPDATE"); sim.pump(10); check("once per join", not g.ev('SterlingQuestShare:IsShown()'))
g, up = grouping(already=True); check("a /reload while grouped isn't a join", not up); e += g.errors()
CAN, CANT = '{ { qid = 7, name = "A", ok = true }, { qid = 8, name = "B", ok = false, why = "Warrior only" } }', '{ { qid = 8, name = "B", ok = false, why = "Warrior only" } }'
g, up = grouping(offer="theirs = %s, mine = %s" % (CANT, CANT)); check("only quests neither of you can take: it stays closed", not up); e += g.errors()
g, up = grouping(offer="theirs = {}, mine = %s" % CAN); check("one they can take from you: it opens", up); e += g.errors()
g, up = grouping(offer="theirs = %s, mine = %s" % (CAN, CANT)); check("one you can take from them: it opens", up); e += g.errors()
check("no Lua errors (grouping)", e == 0, e)
print("ALL OK" if ok else "FAILED")
