# Options > General: each checkbox shows what's really on, also after a /st command. Settings that have a place elsewhere
# (the arrow, Clear, the add-on list, Help) aren't on the page a second time.
import sim
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
P = sim.Player("Kaelith Emberfall", [(2, "A")], [6], level=38, questie=True, tomtom=True, account='SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true } }')
L, S = P.L, P.S
def do(code): return L.eval("function(S) " + code + " end")(S)
def slash(cmd): do('SlashCmdList.STERLINGQUEST("%s")' % cmd)
# the newest one: Reset all settings builds the windows again
FIND = '''local function find(label) for i = #FRAMES, 1, -1 do local f = FRAMES[i]; if f._kind == "CheckButton" and f.text and f.text:GetText() == label then return f end end end '''
def box(label): return do(FIND + 'local f = find("%s"); if f then return f:GetChecked() and true or false end' % label)
def click(label): do(FIND + 'local f = find("%s"); f:SetChecked(not f:GetChecked()); f._scripts.OnClick(f, "LeftButton")' % label)
TRAIL, MM = "Trail on the minimap when you follow a recording", "Show the minimap button"

do('S.UI_Options()')
check("both start ticked", box(TRAIL) is True and box(MM) is True, (box(TRAIL), box(MM)))
slash("trail"); check("/st trail with Options open: the box follows", box(TRAIL) is False and do('return SterlingQuestDB.hideMinimapTrail') is True, box(TRAIL))
slash("trail"); check("...and back", box(TRAIL) is True)
do('SterlingQuestOptions:Hide()'); slash("minimap"); do('S.UI_Options()')
check("/st minimap with Options closed: right when it opens", box(MM) is False and not do('return SterlingQuestMinimapButton:IsShown()'), box(MM))
click(MM); check("clicked: the button is back", do('return SterlingQuestMinimapButton:IsShown()') and box(MM) is True and not do('return SterlingQuestDB.hideMinimap'))
click(TRAIL); check("clicked: the trail is off", do('return SterlingQuestDB.hideMinimapTrail') is True and box(TRAIL) is False)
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
do('SterlingQuestDB.hideMinimapTrail = true; S.UI_Options(); S.ResetSettings()'); do('S.UI_Options()')
check("Reset all settings: the boxes are ticked again", box(TRAIL) is True and box(MM) is True, (box(TRAIL), box(MM)))

# the welcome window says what each add-on is for
do('S.UI_Welcome()')
works = [str(t) for t in do('local out = {}; for _, l in ipairs(SterlingQuestWelcome.works) do out[#out + 1] = l:GetText() end return out').values()]
check("the welcome window: each add-on its own text", len(works) == 3 and "the arrow to your next step" in works[1] and "the way to the next zone" in works[2], works)
check("no Lua errors", P.errors() == 0, P.errors())
print("ALL OK" if ok else "SOME FAILED")
