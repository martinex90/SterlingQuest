# The Quest sharing window and the two hide options (Options > Sync, both off by default). Unavailable: whatever can't be taken
# now. Low-level: grey for the one who'd take it, so your own quests go by your partner's level.
import sim
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
ACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true }, told = { Questie = true, TomTom = true } }'
GROUPED = '''IsInGroup = function() return true end; IsInRaid = function() return false end; GetNumGroupMembers = function() return 2 end; UnitIsConnected = function() return true end
UnitInParty = function(n) return n == "Brannoc Ashvale" end
local unitName = UnitName; UnitName = function(u) if u == "party1" then return "Brannoc Ashvale" elseif u == "party2" then return nil end return unitName(u) end'''
P = sim.Player("Kaelith Emberfall", [(50, "Mine Fresh"), (51, "Mine Middling"), (52, "Mine Warrior")], [6], level=38, account=ACC, questie=True, pre=GROUPED)
L, S = P.L, P.S
def do(code): return L.eval("function(S) " + code + " end")(S)
# You: a level 38 hunter. Your partner: a level 48 priest. Grey: more than 8 levels under.
do('''
local Q = QUESTIE_Q
local function quest(id, name, level, classes) Q[id] = { name = name, zoneOrSort = 500, requiredLevel = 20, questLevel = level, requiredClasses = classes, startedBy = { { 10 } }, finishedBy = { { 10 } } } end
quest(40, "Theirs Fresh", 38); quest(41, "Theirs Grey", 25); quest(42, "Theirs Warrior", 38, 1); quest(43, "Theirs Edge", 30); quest(44, "Theirs Scaling", -1)
quest(50, "Mine Fresh", 42); quest(51, "Mine Middling", 36); quest(52, "Mine Warrior", 42, 1)
local DB = QuestieLoader:ImportModule("QuestieDB"); local base, verbose = DB.IsDoable, DB.IsDoableVerbose
DB.IsDoable = function(id) if id == 42 then return false end return base(id) end
DB.IsDoableVerbose = function(id, ...) if id == 42 then return "Unavailable: Class requirement", true, 1 end return verbose(id, ...) end
C_QuestLog = C_QuestLog or {}; C_QuestLog.GetTrivialRange = function() return 8 end
S.CanShare = function() return true end
SterlingQuestDB.partners = { { name = "Brannoc Ashvale", on = true, k1 = "aa", k2 = "bb", class = "PRIEST" } }
S.snaps["Brannoc Ashvale"] = { log = { [40] = {}, [41] = {}, [42] = {}, [43] = {}, [44] = {} }, completed = {}, rank = {}, seq = 3, at = time(), level = 48, source = "live", name = "Brannoc Ashvale" }
''')
def lists():
    c = do('S.Refresh(); return S.ShareCandidates("Brannoc Ashvale")')
    return ({int(v.qid) for v in c.theirs.values()}, {int(v.qid) for v in c.mine.values()}, (int(c.hidden.theirs), int(c.hidden.mine)))
def option(key, on): do('SterlingQuestDB.opts = SterlingQuestDB.opts or {}; SterlingQuestDB.opts.%s = %s' % (key, "true" if on else "false"))
ALL = ({40, 41, 42, 43, 44}, {50, 51, 52}, (0, 0))
check("both off: everything is listed", lists() == ALL, lists())
option("catchupHideUnavailable", True)
check("hide unavailable: what neither of you can take is out", lists() == ({40, 41, 43, 44}, {50, 51}, (1, 1)), lists())
option("catchupHideUnavailable", False); option("catchupHideGrey", True)
check("hide low-level: yours go by your partner's level, theirs by yours", lists() == ({40, 42, 43, 44}, {50, 52}, (1, 1)), lists())
do('S.snaps["Brannoc Ashvale"].level = 40'); check("a partner nearer your level: nothing of yours is grey", lists()[1] == {50, 51, 52}, lists())
do('S.snaps["Brannoc Ashvale"].level = 0'); check("their level isn't known: nothing of yours is hidden", lists()[1] == {50, 51, 52}, lists())
do('S.snaps["Brannoc Ashvale"].level = 48; UnitQuestTrivialLevelRange = function(unit) return unit == "Brannoc Ashvale" and 12 or nil end')
check("the game gives their own range: that one counts", lists()[1] == {50, 51, 52}, lists())
do('UnitQuestTrivialLevelRange = nil; C_QuestLog.GetTrivialRange = nil'); check("the game can't say: nothing counts as grey", lists() == ALL, lists())
do('C_QuestLog.GetTrivialRange = function() return 8 end'); option("catchupHideUnavailable", True)
check("both on", lists() == ({40, 43, 44}, {50}, (2, 2)), lists())

# the window
def shown(): return [str(t) for t in do('local out = {}; for _, r in ipairs(SterlingQuestShare.rows) do if r:IsShown() then out[#out + 1] = r.text:GetText() or "" end end return out').values()]
do('S.UI_ShareWindow("Brannoc Ashvale")'); rows = shown()
check("the window lists only those", not any("Warrior" in r or "Grey" in r or "Middling" in r for r in rows) and any("Theirs Fresh" in r for r in rows) and any("Mine Fresh" in r for r in rows), rows)
do('S.snaps["Brannoc Ashvale"].log = { [41] = {}, [42] = {} }; S.UI_ShareWindow("Brannoc Ashvale")'); rows = shown()
check("an empty list says how many are hidden", any("can share with you" in r and "(2 hidden)" in r for r in rows), rows)
do('S.snaps["Brannoc Ashvale"].log = {}; S.UI_ShareWindow("Brannoc Ashvale")'); rows = shown()
check("...or that there's nothing", any("can share with you" in r and "(nothing)" in r for r in rows), rows)

# changing an option while it's open
do('S.snaps["Brannoc Ashvale"].log = { [40] = {}, [41] = {} }; S.UI_ShareWindow("Brannoc Ashvale")'); before = shown()
do('''S.UI_Options()
for _, f in ipairs(FRAMES) do
  if f._kind == "CheckButton" and f.text and f.text:GetText() == "Catch-up: hide low-level (grey) quests" then f:SetChecked(not f:GetChecked()); f._scripts.OnClick(f, "LeftButton") end
end''')
after = shown()
check("switched off while it's open: the low-level quest shows up", not any("Theirs Grey" in r for r in before) and any("Theirs Grey" in r for r in after), (before, after))
check("no Lua errors", P.errors() == 0, P.errors())
print("ALL OK" if ok else "SOME FAILED")
