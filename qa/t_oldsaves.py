# Saved data from before sessions went (0.3.22.20 and older): recordings, the trash, a recording that was running and a
# recording being followed. It loads cleanly, every tab opens, and the recordings stay in the saved data. A session that a
# friend on an old copy sends is left alone.
import os as _os; QA = _os.path.dirname(_os.path.abspath(__file__))
import sim, re
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
def clean(t): return re.sub(r"\|c\w{8}|\|r", "", str(t))
ACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true }, told = { Questie = true, TomTom = true } }'
EVENTS = '{ { t = 1794600100, k = "A", q = 1, quest = "Riverglade Cleanup", map = 1500, x = 40.5, y = 60.2, npc = "Warden Tal" }, { t = 1794600900, k = "T", q = 1, quest = "Riverglade Cleanup", map = 1500, x = 40.5, y = 60.2, npc = "Warden Tal" } }'
SESSION = '{ id = "%s", name = "%s", char = "%s", realm = "R", start = 1794600000, stop = 1794607200, lvl0 = 33, lvl1 = 34, events = ' + EVENTS + ', trail = { { t = 1794600000, map = 1500, x = 40, y = 60 }, { t = 1794600500, map = 1500, x = 41, y = 61 } }, zones = { Riverglades = true }, note = "" }'
SV = '''SterlingQuestDB = { opts = { autoRecord = true, autoResume = true, packOld = true, skin = "%s" }, following = "a1", manual = { [1] = true, [3] = true }, hideMinimapTrail = true,
sessions = { ''' + SESSION % ("a1", "Evening in the Glades", "Kaelith Emberfall") + ''', { id = "b2", name = "Packed one", char = "Brannoc Ashvale", imported = true, start = 1794500000, stop = 1794504000, zones = {}, pk = "xyz", sum = { ev = 3 } } },
trash = { ''' + SESSION % ("c3", "Deleted one", "Kaelith Emberfall") + ''' }, recording = ''' + SESSION % ("d4", "Still running", "Kaelith Emberfall") + ''' }'''
for skin in ("wow", "navy"):
    sim.reset()
    P = sim.Player("Kaelith Emberfall", [(2, "Fishy Business")], [6], level=38, sv=SV % skin, account=ACC, questie=True, tomtom=True)
    B = sim.Player("Tovak", [(2, "Fishy Business")], [6], src=_os.path.join(QA, "fixtures", "sterling-6.29"), level=30, account=ACC)
    def do(code): return P.L.eval("function(S) " + code + " end")(P.S)
    P.S.AddPartner("Tovak", True); B.S.AddPartner("Kaelith Emberfall", True)
    saved = do('KEEP = S.Serialize({ SterlingQuestDB.sessions, SterlingQuestDB.trash, SterlingQuestDB.recording }); return KEEP')
    sim.pump(40)
    check(skin + ": logs in without errors", P.errors() == 0, P.errors())
    check(skin + ": no path left from the recording, and its check-offs are gone", do('return #(S.steps or {}) == 0 and SterlingQuestDB.following == nil and next(SterlingQuestDB.manual) == nil'))
    do('S.UI_Toggle(true); for _, tab in ipairs({ "catchup", "path", "sync" }) do S.UI_Tab(tab); S.UI_Update() end; S.UI_Options()')
    check(skin + ": every tab opens", P.errors() == 0, P.errors())
    P.S.SyncWith("Tovak", "full"); sim.pump(60); P.chat()
    before = do('return S.sync.recv')
    B.L.eval('function(S, s) SterlingQuestDB.sessions = { s }; S.SendSession(s) end')(B.S, B.L.eval(SESSION % ("e5", "From a friend", "Tovak")))
    sim.pump(60)
    said, sent = [clean(c) for c in P.chat()], any("Sent session" in c for c in B.chat())
    check(skin + ": a session an old copy sends arrives and is left alone", sent and do('return S.sync.recv') > before and do('return #SterlingQuestDB.sessions') == 2 and not [c for c in said if "ession" in c or "From a friend" in c], said)
    P.fire("PLAYER_LOGOUT")
    check(skin + ": the recordings are still in the saved data, unchanged", do('return S.Serialize({ SterlingQuestDB.sessions, SterlingQuestDB.trash, SterlingQuestDB.recording }) == KEEP'))
    check(skin + ": no errors, no snags", P.errors() == 0 and not [c for c in said if "snag" in c], (P.errors(), said))
print("ALL OK" if ok else "SOME FAILED")
