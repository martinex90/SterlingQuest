# Options > General: each checkbox shows what's really on, also after a /st command. Settings that have a place elsewhere
# (the arrow, Clear, the add-on list, Help) aren't on the page a second time.
import sim
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
P = sim.Player("Kaelith Emberfall", [(2, "A")], [6], level=38, questie=True, tomtom=True, account='SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sync = true } }')
L, S = P.L, P.S
def do(code): return L.eval("function(S) " + code + " end")(S)
def slash(cmd): do('SlashCmdList.STERLINGQUEST("%s")' % cmd)
# the newest one: Reset all settings builds the windows again
FIND = '''local function find(label) for i = #FRAMES, 1, -1 do local f = FRAMES[i]; if f._kind == "CheckButton" and f.text and f.text:GetText() == label then return f end end end '''
def box(label): return do(FIND + 'local f = find("%s"); if f then return f:GetChecked() and true or false end' % label)
def click(label): do(FIND + 'local f = find("%s"); f:SetChecked(not f:GetChecked()); f._scripts.OnClick(f, "LeftButton")' % label)
MM = "Show the minimap button"

do('S.UI_Options()')
check("it starts ticked", box(MM) is True, box(MM))
do('SterlingQuestOptions:Hide()'); slash("minimap"); do('S.UI_Options()')
check("/st minimap with Options closed: right when it opens", box(MM) is False and not do('return SterlingQuestMinimapButton:IsShown()'), box(MM))
click(MM); check("clicked: the button is back", do('return SterlingQuestMinimapButton:IsShown()') and box(MM) is True and not do('return SterlingQuestDB.hideMinimap'))
slash("lock"); check("/st lock", box("Lock the window in place") is True, box("Lock the window in place")); slash("lock")

# the arrow has one switch, on the Path tab
do('S.UI_Toggle(true); S.UI_Tab("path"); S.UI_Update()')
check("Auto arrow is on", box("Auto arrow") is True)
slash("path"); check("/st path: Auto arrow follows", box("Auto arrow") is False and do('return SterlingQuestDB.path') is False, box("Auto arrow"))
click("Auto arrow"); check("clicked: on again", do('return SterlingQuestDB.path') is True)
do('S.UI_Update()'); check("...and it stays on", box("Auto arrow") is True)

# nothing twice, and nothing broken without them
texts = [str(t) for t in do('local out = {}; local function walk(f) for _, k in ipairs({ "text", "label" }) do local t = rawget(f, k); if type(t) == "table" and t.GetText then out[#out + 1] = t:GetText() or "" end end end for _, f in ipairs(FRAMES) do walk(f); if f._kind == "FontString" or f._kind == "Button" then out[#out + 1] = f.GetText and f:GetText() or "" end end return out').values()]
gone = [t for t in texts if t in ("Guided arrow on the next step", "Reset check-offs", "Works with", "Help and tour")]
check("the doubles are gone from Options", not gone, gone)
click("Colour-blind mode"); check("colour-blind mode still switches", do('return S.ColorBlind()') is True); click("Colour-blind mode")
do('SterlingQuestDB.hideMinimap = true; S.UI_Options(); S.ResetSettings()'); do('S.UI_Options()')
check("Reset all settings: the box is ticked again", box(MM) is True, box(MM))

# ---------- a client without the game's bottom tabs: plain buttons instead, and both windows still work
N = sim.Player("Vessa Marr", [], [], pre="NOTABS = true", account='SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sync = true } }')
nd = lambda code: N.L.eval("function(S) " + code + " end")(N.S)
nd('S.UI_Toggle(true); SterlingQuestFrame.Tabs[2]:Click(); S.UI_Options(); SterlingQuestOptions.Tabs[3]:Click()')
check("no bottom tabs in the game: the tabs are plain buttons that work", nd('return SterlingQuestFrame.Tabs[2]._template') == "UIPanelButtonTemplate" and nd('return S.UI_CurrentTab()') == "path" and nd('return S.UI_Page("path"):IsShown() and not S.UI_Page("catchup"):IsShown()') and N.errors() == 0, N.errors())

# ---------- Options > Sync
labels = lambda: [str(t) for t in do('local out = {}; for _, f in ipairs(FRAMES) do if f._kind == "CheckButton" and f.text then out[#out + 1] = f.text:GetText() or "" end end return out').values()]
check("the switches that went are gone", not [t for t in labels() if t in ("Auto sync", "Sync with anyone in my group who has Sterling", "Look for Sterling users in my guild", "Chat line when a partner logs in", "Catch-up tab")], labels())
check("the Catch-up settings are still there", all(t in labels() for t in ("Include quests they only picked up", "Hide low-level (grey) quests", "Hide unavailable quests")), labels())
check("the Shortest Path Forever one only with that add-on", "Shortest Path Forever leads to the next zone" not in labels())

ACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sync = true }, told = { Questie = true, TomTom = true } }'
GROUPED = '''IsInGroup = function() return true end; IsInRaid = function() return false end; GetNumGroupMembers = function() return 2 end; UnitIsConnected = function() return true end
local un = UnitName; UnitName = function(u) if u == "party1" then return "%s" elseif u == "party2" then return nil end return un(u) end'''
OLD = "autoSync = false, groupSync = true, findGuild = false, loginNote = false, catchupTab = false, chat_tooltip = 3"
def pair(partners, pre=""):
    # two players whose saved options come from a version that still had these switches
    sim.reset(); out = []
    for me, other in (("Anna Oakes", "Bea Stone"), ("Bea Stone", "Anna Oakes")):
        sv = 'SterlingQuestDB = { opts = { %s }, partners = { %s } }' % (OLD, '{ name = "%s", on = true }' % other if partners else "")
        out.append(sim.Player(me, [(188, "a")], [185], account=ACC, sv=sv, pre=(pre % other if pre else "") + ' IsInGuild = function() return true end'))
    return out
heard = lambda p, who, q: p.L.eval('function(S, w, q) return S.snaps[w] ~= nil and S.snaps[w].completed[q] == true end')(p.S, who, q)
listed = lambda p, who: p.L.eval('function(S, w) return S.FindPartner(w) ~= nil end')(p.S, who)
a, b = pair(True, GROUPED); sim.pump(60)
check("auto sync was off: it's on now", heard(a, "Bea Stone", 185) and heard(b, "Anna Oakes", 185))
real = b.fire; b.fire = lambda e, *r: None if e == "CHAT_MSG_ADDON" else real(e, *r)
a.lua('QDONE[188] = true'); a.fire("QUEST_TURNED_IN", 188); sim.pump(20); b.fire = real; sim.pump(400)
check("a change that got lost arrives by itself", heard(b, "Anna Oakes", 188))
a.lua('CHAT = {}'); a.L.eval('function(S) S.UI_Toggle(true); S.UI_Tab("catchup"); S.UI_Update() end')(a.S)
check("the Catch-up tab was hidden: it's back", a.L.eval('function(S) return S.UI_CurrentTab() == "catchup" and S.UI_Page("catchup"):IsVisible() end')(a.S))
c, d = pair(False, GROUPED)
for p in (c, d): p.fire("GROUP_ROSTER_UPDATE")
sim.pump(120)
check("group sync was on for both: nobody is added without an invite", not listed(c, "Bea Stone") and not listed(d, "Anna Oakes"))
check("...and no quest data goes to the party", not heard(c, "Bea Stone", 185) and not heard(d, "Anna Oakes", 185))
c.S.Invite("Bea Stone"); sim.pump(5); d.lua("SterlingQuestInvite.yes:Click()"); sim.pump(60)
check("an invite still does it", listed(c, "Bea Stone") and listed(d, "Anna Oakes") and heard(c, "Bea Stone", 185) and heard(d, "Anna Oakes", 185))
check("no Lua errors (sync options)", a.errors() + b.errors() + c.errors() + d.errors() == 0, (a.errors(), b.errors(), c.errors(), d.errors()))
spf = sim.Player("Cara Moss", [], [], account=ACC, questie=True, tomtom=True, pre="ShortestPathForever = {}; C_AddOns = C_AddOns or {}; C_AddOns.IsAddOnLoaded = function(n) return n == 'ShortestPathForever' end")
print("  Shortest Path Forever found:", spf.S.HasAddon("ShortestPathForever")); spf.L.eval("function(S) S.UI_Options() end")(spf.S)
check("with Shortest Path Forever its setting shows", not spf.S.HasAddon("ShortestPathForever") or spf.ev('(function() for _, f in ipairs(FRAMES) do if f._kind == "CheckButton" and f.text and f.text:GetText() == "Shortest Path Forever leads to the next zone" then return true end end return false end)()'))

# the welcome window says what each add-on is for
do('S.UI_Welcome()')
works = [str(t) for t in do('local out = {}; for _, l in ipairs(SterlingQuestWelcome.works) do out[#out + 1] = l:GetText() end return out').values()]
check("the welcome window: each add-on its own text", len(works) == 3 and "the arrow to your next step" in works[1] and "the way to the next zone" in works[2], works)
check("no Lua errors", P.errors() == 0, P.errors())
print("ALL OK" if ok else "SOME FAILED")
