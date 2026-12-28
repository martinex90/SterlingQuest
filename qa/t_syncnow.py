# Sync now and Sync all: one manual sync that sends whole logs both ways and repairs whatever is wrong
import os, random, re, sys
import sim
SRC2 = sys.argv[1] if len(sys.argv) > 1 else None   # another copy of the add-on for the partner's side
def clean(c): return re.sub(r"\|c\w{8}|\|r", "", str(c))
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
ACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true }, told = { Questie = true, TomTom = true } }'
A, B = "Anna Oakes", "Bea Stone"
def friends(names): return 'C_FriendList = { GetNumFriends = function() return %d end, GetFriendInfoByIndex = function(i) return { name = ({ %s })[i], connected = true } end }' % (len(names), ", ".join('"%s"' % n for n in names))
def world(names, done=(185,), log=((188, "a"), (200, "b")), **more):
    # the first one has all the others as partners; each of them has only the first
    sim.reset(); out = []
    for me in names:
        others = names[1:] if me == names[0] else names[:1]
        kw = dict(more, src=SRC2) if SRC2 and me != names[0] else more
        out.append(sim.Player(me, list(log), list(done), account=ACC, pre=friends(others), sv='SterlingQuestDB = { opts = { chat_sync = 1 }, partners = { %s } }' % ", ".join('{ name = "%s", on = true }' % o for o in others), **kw))
    sim.pump(400); [p.chat() for p in out]
    return out
def noauto(p): p.S.AutoSync = p.L.eval("function() end"); p.S.AutoSyncAll = p.L.eval("function() end")
def deaf(p, on):
    if on: p.real = p.fire; p.fire = lambda e, *r: None if e == "CHAT_MSG_ADDON" else p.real(e, *r)
    else: p.fire = p.real
def turnin(p, q): p.lua("QDONE[%d] = true" % q); p.fire("QUEST_TURNED_IN", q)
def lost(p, q, other): deaf(other, True); turnin(p, q); sim.pump(20); deaf(other, False)
knows = lambda p, who, q: p.L.eval("function(S, w, q) return S.snaps[w] ~= nil and S.snaps[w].completed[q] == true end")(p.S, who, q)
busy = lambda p: p.L.eval("function(S) return next(S.pending) ~= nil end")(p.S)
menu = lambda p, name: [str(t) for t in p.L.eval('function(S, n) S.UI_PartnerMenu(n); local out = {}; for _, r in ipairs(SterlingQuestMenu1.rows) do if r:IsShown() then out[#out + 1] = r.text:GetText() end end return out end')(p.S, name).values()]
def syncnow(p, name): menu(p, name); p.L.eval('function() for _, r in ipairs(SterlingQuestMenu1.rows) do if r:IsShown() and r.text:GetText() == "Sync now" then r:GetScript("OnClick")(r, "LeftButton") return end end error("no Sync now") end')()
def syncall(p): p.L.eval('function(S) S.UI_Toggle(true); S.UI_Tab("sync"); S.UI_Update(); local b = S.UI_Page("sync").syncAll; b:GetScript("OnClick")(b) end')(p.S)

# ---------- one choice, in the menu and on the button
a, b = world([A, B]); m = menu(a, B)
check("right-click a partner: Sync now", "Sync now" in m, m)
check("the four old types are gone", not [t for t in m if t == "Sync" or "Quick" in t or "Send mine" in t or "Get theirs" in t or "Full" in t], m)

# ---------- it repairs every kind of damage
spoil = lambda p, who: p.L.eval("function(S, w) S.snaps[w].completed[185] = nil end")(p.S, who)
wipe = lambda p, who: p.L.eval("function(S, w) S.snaps[w] = nil end")(p.S, who)
for title, harm, good in (
    ("a change of mine they never got", lambda: lost(a, 188, b), lambda: knows(b, A, 188)),
    ("a change of theirs I never got", lambda: lost(b, 200, a), lambda: knows(a, B, 200)),
    ("their copy of me is gone", lambda: wipe(b, A), lambda: knows(b, A, 185)),
    ("my copy of them is gone", lambda: wipe(a, B), lambda: knows(a, B, 185)),
    ("their copy of me is wrong", lambda: spoil(b, A), lambda: knows(b, A, 185)),
    ("my copy of them is wrong", lambda: spoil(a, B), lambda: knows(a, B, 185))):
    a, b = world([A, B]); noauto(a); noauto(b); harm(); bad = good(); syncnow(a, B); sim.pump(20)
    check("Sync now repairs: " + title, not bad and good() and not busy(a), (bad, good(), busy(a)))
c = [clean(x) for x in a.chat()]
check("chat says it started and completed", any("Sync started with Bea" in x for x in c) and any("Sync complete with Bea" in x for x in c) and not any("Full" in x for x in c), c)

# ---------- paused with /sterling sync: a click still syncs
a, b = world([A, B]); a.lua("SterlingQuestDB.sync = false"); turnin(a, 188); sim.pump(30); before = knows(b, A, 188); syncnow(a, B); sim.pump(20)
check("while paused, Sync now still sends", not before and knows(b, A, 188))

# ---------- clicking again while it runs
a, b = world([A, B]); a.chat(); syncnow(a, B); syncnow(a, B); syncnow(a, B); c = [clean(x) for x in a.chat()]
check("more clicks don't start it again", sum("Sync started" in x for x in c) == 1 and sum("Already syncing with Bea" in x for x in c) == 2, c)
sim.pump(20); a.chat(); syncnow(a, B); sim.pump(20); check("when it's done, a new one can start", any("Sync complete" in clean(x) for x in a.chat()))

# ---------- someone who never answers
a, b = world([A, B]); deaf(b, True); a.chat(); syncnow(a, B); sim.pump(50); early = [clean(x) for x in a.chat()]; sim.pump(20); c = [clean(x) for x in a.chat()]
check("no answer: says so after a minute, not earlier", not any("didn't finish" in x for x in early) and any("didn't finish after 60 seconds" in x for x in c) and not busy(a), (early, c))
deaf(b, False); sim.pump(320); check("...and it heals by itself later", knows(b, A, 185) and knows(a, B, 185))

# ---------- Sync all, with long quest histories and the game's own message limit (10 at once, then one a second)
random.seed(4); ids = random.sample(range(2, 9000), 1025)
ps = world([A, B, "Cara Moss", "Dina Vale"], ids[:1000], [(q, "q") for q in ids[1000:]]); a = ps[0]
for p in ps:
    st = {"left": 10.0, "t": 0.0}
    def send(prefix, text, chan, target=None, orig=p.L.globals().SEND, st=st, now=p.L.eval("GetTime")):
        t = now(); st["left"] = min(10.0, st["left"] + t - st["t"]); st["t"] = t
        if st["left"] < 1: return 3
        st["left"] -= 1; return orig(prefix, text, chan, target)
    p.L.globals().SEND = send
for p in ps[1:]: p.L.eval("function(S, w, q) S.snaps[w].completed[q] = nil end")(p.S, A, ids[5])
a.chat(); syncall(a); t = 0
while busy(a) and t < 400: sim.pump(1); t += 1
c = [clean(x) for x in a.chat()]
check("Sync all: everyone completes, nobody is called failed too early (%d s)" % t, sum("Sync complete" in x for x in c) == 3 and not any("didn't finish" in x for x in c), c)
check("...and their copies are right again", all(knows(p, A, ids[5]) for p in ps[1:]))
a, b = world([A, B]); a.lua("C_FriendList = { GetNumFriends = function() return 0 end }"); a.L.eval("function(S) S.PartnerOnline = function() return false end end")(a.S); a.chat(); syncall(a)
check("Sync all with nobody online says so", any("nobody online to sync with" in clean(x) for x in a.chat()))
# ---------- Catch-up without a synced partner links to the Sync tab
sim.reset(); n = sim.Player("Ella Marsh", [(188, "a")], [185], account=ACC, questie=True, sv="SterlingQuestDB = { opts = {}, partners = {} }")
link = lambda p: p.L.eval('function(S) S.UI_Toggle(true); S.UI_Tab("catchup"); S.UI_Update(); return S.UI_Page("catchup").toSync:IsVisible() end')(p.S)
check("Catch-up with nobody to catch up to: a link to the Sync tab", link(n))
n.L.eval('function(S) local b = S.UI_Page("catchup").toSync; b:GetScript("OnClick")(b) end')(n.S)
check("...that opens it", n.L.eval('function(S) return S.UI_CurrentTab() == "sync" and S.UI_Page("sync"):IsVisible() end')(n.S))
a2, b2 = world([A, B], questie=True); check("no link once a partner has synced", knows(a2, B, 185) and not link(a2))
check("no Lua errors (link)", n.errors() + a2.errors() == 0)
check("no Lua errors", a.errors() + b.errors() + sum(p.errors() for p in ps) == 0)
print("ALL OK" if ok else "SOME FAILED")
