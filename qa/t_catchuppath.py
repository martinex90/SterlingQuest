# A Catch-up path only has pick-ups you can really make when you get there: a quest that waits on one outside the path (in
# another zone, above your level, one your partner skipped) stays out until that one is done, and the end of the path says
# where to go for it. A quest in your log that is handed in here still opens its follow-up.
import random
import sim
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
ACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true }, told = { Questie = true, TomTom = true } }'
HERE, THERE, FAR = 500, 600, 33
BRAN = "Brannoc Ashvale"

class Game:
    # quests = { id: dict(name=, zone=, giver=, ender=, single=, group=, req=, level=, objective=, exclusive=) }; bran = the ids he finished
    def __init__(self, quests, bran, log=(), done=(), order="route"):
        self.quests = quests
        self.P = sim.Player("Kaelith Emberfall", [(q, quests[q]["name"]) for q in log], [], level=38, account=ACC, questie=True, tomtom=True)
        self.do('for k in pairs(QUESTIE_Q) do QUESTIE_Q[k] = nil end; DONE = {}; for k in pairs(QDONE or {}) do QDONE[k] = nil end')
        lst = lambda v: "{ " + ", ".join(map(str, v)) + " }" if v else "nil"
        for q, d in quests.items():
            self.do('QUESTIE_Q[%d] = { name = "%s", zoneOrSort = %d, requiredLevel = %d, questLevel = %d, startedBy = { { %d } }, finishedBy = { { %d } }, preQuestSingle = %s, preQuestGroup = %s, exclusiveTo = %s, objective = %s }'
                    % (q, d["name"], d.get("zone", HERE), d.get("req", 30), d.get("level", 36), d.get("giver", 10), d.get("ender", 10), lst(d.get("single")), lst(d.get("group")), lst(d.get("exclusive")), "true" if d.get("objective") else "nil"))
        self.do('''
QUESTIE_N[13] = { name = "Dock Hand", spawns = { [33] = { { 27, 77 } } } }
local DB = QuestieLoader:ImportModule("QuestieDB")
-- Questie's own rules: any one of preQuestSingle, every one of preQuestGroup (or a quest that replaces it)
local function open(id)
    local q = QUESTIE_Q[id]; if not q then return false end
    if q.preQuestSingle then local any = false; for _, p in ipairs(q.preQuestSingle) do if DONE[p] then any = true end end; if not any then return false end end
    for _, p in ipairs(q.preQuestGroup or {}) do
        local good = DONE[math.abs(p)]
        if not good and p > 0 then for _, e in ipairs(QUESTIE_Q[p] and QUESTIE_Q[p].exclusiveTo or {}) do if DONE[e] then good = true end end end
        if not good then return false end
    end
    return not q.closed
end
DB.IsDoable = open
DB.IsDoableVerbose = function(id, a) if open(id) then return "Available", true, 0 end return "Unavailable: Incomplete pre-quest", true, 7 end
DB.GetQuest = function(id) local q = QUESTIE_Q[id]; return q and { ObjectiveData = q.objective and { { Type = "event", Text = "Do it", Coordinates = { [500] = { { 50, 50 } } } } } or {} } or nil end
S.ReadCompleted = function() local t = {}; for k in pairs(DONE) do t[k] = true end return t end
SterlingQuestDB.partners = { { name = "%s", on = true, k1 = "aa", k2 = "bb", class = "WARRIOR" } }
SterlingQuestDB.opts.catchupOrder = "%s"
''' % (BRAN, order))
        for q in done: self.do('DONE[%d] = true' % q)
        rank = ", ".join("[%d] = %d" % (q, i + 1) for i, q in enumerate(bran))
        self.do('S.snaps["%s"] = { log = {}, completed = { %s }, rank = { %s }, ordered = true, rankMax = %d, seq = 3, at = time() - 100, level = 39, source = "live", name = "%s" }; S.Refresh()'
                % (BRAN, ", ".join("[%d] = true" % q for q in bran), rank, len(bran), BRAN))
        self.done = set(done); self.P.chat()

    def do(self, code): return self.P.L.eval("function(S) " + code + " end")(self.P.S)
    def start(self, zone=HERE, quiet=False): return self.do('return S.CatchupStart("%s", %d, %s)' % (BRAN, zone, "true" if quiet else "false"))
    def steps(self): return [(str(s.kind), int(s.qid)) for s in self.do('return S.steps').values()]
    def state(self, q): return self.do('for _, item in ipairs(S.CatchupPlan("%s", %d).ordered) do if item.qid == %d then return item.state end end' % (BRAN, self.quests[q].get("zone", HERE), q))

    def turnin(self, q):
        self.done.add(q)
        self.P.lua('DONE[%d] = true; for i = #QLOG, 1, -1 do if QLOG[i].id == %d then table.remove(QLOG, i) end end; if QDONE then QDONE[%d] = true end' % (q, q, q))
        self.P.fire("QUEST_TURNED_IN", q, 0, 0); self.P.fire("QUEST_LOG_UPDATE"); self.P.L.globals().ADVANCE(6)

    # Walks the path on paper: every pick-up must be open by then. Returns the quests that weren't
    def early(self, log=()):
        done, bad = set(self.done), []
        for kind, q in self.steps():
            if kind in ("pickup", "deliver"):
                d = self.quests[q]
                single = not d.get("single") or any(p in done for p in d["single"])
                group = all(abs(p) in done or (p > 0 and any(e in done for e in self.quests.get(p, {}).get("exclusive") or ())) for p in d.get("group") or ())
                if not (single and group): bad.append(q)
            if kind in ("turnin", "deliver"): done.add(q)
        return bad

Q = {
    50: dict(name="Loner Here"),
    51: dict(name="Chain One", giver=11, ender=12),
    52: dict(name="Chain Two", zone=THERE, giver=12, ender=12, single=[51]),
    53: dict(name="Chain Three", single=[52]),
    54: dict(name="Over There", zone=THERE, giver=12, ender=12),
    55: dict(name="Follow Up", giver=11, ender=11, single=[54]),
    56: dict(name="Bran Skipped It", zone=THERE, giver=12, ender=12),
    57: dict(name="After The Skipped One", giver=11, ender=11, single=[56]),
    58: dict(name="Local One"),
    59: dict(name="Local Two", single=[58]),
    60: dict(name="Too High", req=45, level=46),
    61: dict(name="After Too High", single=[60]),
    62: dict(name="After That", single=[61]),
}
BRAN_DONE = [51, 52, 53, 50, 54, 55, 57, 58, 59, 60, 61, 62]

for order in ("route", "theirs"):
    g = Game(Q, BRAN_DONE, order=order)
    check(order + ": path starts", g.start() is True)
    path = {q for _, q in g.steps()}
    check(order + ": no pick-up you can't make yet", g.early() == [], g.early())
    check(order + ": what you can do is all there", path == {50, 51, 58, 59}, path)
    seq = g.steps()
    check(order + ": a follow-up in this zone still comes after its first quest", seq.index(("turnin", 58)) < next(i for i, s in enumerate(seq) if s[1] == 59), seq)
    said = " ".join(g.P.chat())
    check(order + ": says how many are left out", "5 quests stay out until" in said, said)
    check(order + ": the list still shows them", [g.state(q) for q in (53, 55, 57)] == ["locked"] * 3)
    check(order + ": no errors", g.P.errors() == 0, g.P.errors())

# the other zone: its second part waits on the first one here
g = Game(Q, BRAN_DONE); g.start(THERE)
check("other zone: only what's open there", {q for _, q in g.steps()} == {54}, g.steps())

# play it: the end of the path says where to go, and coming back picks up what opened
g = Game(Q, BRAN_DONE); g.start(); g.P.chat()
for q in (50, 58, 59): g.turnin(q)
check("not at the end yet: no next zone", "Next zone" not in " ".join(g.P.chat()))
g.turnin(51)
said = " ".join(g.P.chat())
check("end of path: names the quest and zone to do first", "Path complete. More in Riverglades needs Chain Two first, in Riverpaw Hollow." in said, said)
card = lambda: str(g.do('S.UI_Toggle(true); S.UI_Tab("path"); S.UI_Update(); return S.UI_Page("path").card.npc:GetText()'))
check("the Path card says it too, shorter", card() == "Next: Chain Two, in Riverpaw Hollow", card())
g.start(THERE); check("then that zone has it", {q for _, q in g.steps()} == {52, 54}, g.steps())
for q in (52, 54): g.turnin(q)
said = " ".join(g.P.chat())
check("back again: the first zone is next", "Next zone: Riverglades, 2 quests you can do now." in said, said)
g.start(); check("back here: the quests that opened up are in", {q for _, q in g.steps()} == {53, 55} and g.early() == [], g.steps())
for q in (53, 55): g.turnin(q)
said = " ".join(g.P.chat())
check("one your partner skipped is named as well", "needs Bran Skipped It first, in Riverpaw Hollow." in said, said)
g.turnin(56); check("done with that: the last one opened up here", "1 more quest opened up in Riverglades" in str(g.do('return (S.CatchupNext())')), g.do('return (S.CatchupNext())'))
g.start(); g.turnin(57)
said = " ".join(g.P.chat())
check("only quests above your level left: just complete", "You're caught up. Path complete." in said, said)
check("played through: no errors", g.P.errors() == 0, g.P.errors())

# nothing open here at all
g = Game(Q, [54, 55, 57]); r = g.start(); said = " ".join(g.P.chat())
check("nothing open: no path, and says what's first", r is False and "Nothing you can do in Riverglades yet. It needs Over There first, in Riverpaw Hollow." in said, (r, said))
g = Game(Q, [61]); r = g.start(); said = " ".join(g.P.chat())
check("nothing open, first quest above your level", r is False and "Nothing you can do in Riverglades yet." in said and "needs" not in said, (r, said))

# a quest skipped with Done isn't offered again as if it had just opened up
g = Game({50: Q[50], 58: Q[58]}, [50, 58]); g.start(); g.turnin(50)
check("a step you skipped isn't 'opened up'", g.do('return (S.CatchupNext())') is None, g.do('return (S.CatchupNext())'))

# handing in a quest from your log moves it to your done list; the list used to miss that and kept showing it as "in your log"
g = Game({58: Q[58], 59: Q[59]}, [58, 59], log=[58])
check("in your log: the follow-up is locked", g.state(59) == "locked"); g.turnin(58)
check("handed in: the list sees it straight away", g.state(59) == "ready" and g.state(58) is None, (g.state(58), g.state(59)))

# in your log already: a delivery from another zone, handed in here, opens the follow-up
D = {
    70: dict(name="Letter To Tal", zone=THERE, giver=12, ender=10),
    71: dict(name="Tal's Answer", single=[70]),
    72: dict(name="Letter Elsewhere", zone=THERE, giver=12, ender=13),
    73: dict(name="Answer To That", single=[72]),
}
for order in ("route", "theirs"):
    g = Game(D, [70, 71, 72, 73], log=[70, 72], order=order); g.start(); seq = g.steps()
    check(order + ": hand in the letter here, then its follow-up", ("turnin", 70) in seq and 71 in {q for _, q in seq} and seq.index(("turnin", 70)) < next(i for i, s in enumerate(seq) if s[1] == 71), seq)
    check(order + ": one handed in elsewhere stays out", not {q for _, q in seq} & {72, 73}, seq)

# quests that need several others, or any one of several
M = {
    80: dict(name="Half A"), 81: dict(name="Half B", giver=11, ender=11), 82: dict(name="Both Halves", group=[80, 81], giver=11),
    83: dict(name="Half C"), 84: dict(name="Half D", zone=THERE, giver=12, ender=12), 85: dict(name="One Half Away", group=[83, 84]),
    86: dict(name="Way One", zone=THERE, giver=12, ender=12), 87: dict(name="Way Two", giver=11, ender=11), 88: dict(name="Either Way", single=[86, 87]),
    89: dict(name="Replaced", exclusive=[90]), 90: dict(name="Replacement"), 91: dict(name="Last Half", giver=11, ender=11), 92: dict(name="After Replaced", group=[89, 91]),
}
for order in ("route", "theirs"):
    g = Game(M, [82, 85, 88, 92, 80, 81, 83, 84, 86, 87, 91], done=[90], order=order); g.start(); path = {q for _, q in g.steps()}
    check(order + ": needs both, both are here: after both", 82 in path and g.early() == [], g.steps())
    check(order + ": needs both, one is elsewhere: stays out", 85 not in path, path)
    check(order + ": any one will do and one is here", 88 in path, path)
    check(order + ": a replaced quest counts as done", 92 in path, path)

# a made-up circle never hangs, and a long chain stays in order
g = Game({95: dict(name="Ring A", single=[96]), 96: dict(name="Ring B", single=[95]), 50: Q[50]}, [95, 96, 50]); g.start()
check("two quests that wait on each other stay out", {q for _, q in g.steps()} == {50}, g.steps())
chain = {100 + i: dict(name="Link %d" % i, single=[99 + i] if i else None, giver=10 + i % 2, ender=10 + (i + 1) % 2) for i in range(14)}
for order in ("route", "theirs"):
    g = Game(chain, sorted(chain, reverse=True), order=order); g.start()
    check(order + ": a chain of 14, finished in an odd order, comes out in order", len({q for _, q in g.steps()}) == 14 and g.early() == [], g.early())

# lots of random chains across three zones: never an early pick-up, and never one left out that could have been in
random.seed(7)
bad = []
for n in range(60):
    qs = {}
    for i in range(200, 224):
        before = list(qs)
        pick = lambda k: random.sample(before, min(k, len(before)))
        kind = random.random()
        zone = random.choice((HERE, HERE, THERE, FAR)); npc = {HERE: (10, 11), THERE: (12,), FAR: (13,)}[zone]
        qs[i] = dict(name="R%d" % i, zone=zone, giver=random.choice(npc), ender=random.choice((10, 11, 12, 13)), single=pick(random.choice((1, 2))) if before and kind < .45 else None,
                     group=pick(2) if before and kind > .8 else None, req=random.choice((30, 30, 30, 45)))
    bran = random.sample(list(qs), 20); done = {q for q in list(qs)[:6] if random.random() < .4}
    g = Game(qs, bran, done=done, order=random.choice(("route", "theirs"))); g.start(quiet=True) if any(qs[q]["zone"] == HERE for q in bran) else None
    if not g.do('return S.catchupLabel ~= nil'): continue
    listed = {q for q in bran if qs[q]["zone"] == HERE and q not in done and qs[q]["req"] <= 38}
    can, got = set(done), None
    while got != can:
        got = set(can)
        for q in listed:
            if (not qs[q]["single"] or any(p in can for p in qs[q]["single"])) and all(p in can for p in qs[q]["group"] or ()): can.add(q)
    path = {q for _, q in g.steps()}
    if g.early() or path != can - done: bad.append((n, g.early(), path ^ (can - done)))
    if g.P.errors(): bad.append((n, "errors", g.P.errors()))
check("60 random quest webs: every pick-up open, nothing missing", not bad, bad[:3])
print("ALL OK" if ok else "SOME FAILED")
