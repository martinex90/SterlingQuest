# The main window's corner grip: drag it for a bigger window (370 x 510 up to 560 wide and the screen's height), and every tab
# fills the room with more rows. The size is remembered, a double-click puts the standard size back, "Less" on Path still
# shrinks it, and a locked window has no grip. At the standard size nothing looks different.
import sim, re
ok = True
def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (("  " + str(extra)) if extra and not cond else ""))
    if not cond: ok = False
ACC = 'SterlingQuestAccountDB = { welcomed = true, tour = true, hints = { catchup = true, path = true, sessions = true, sync = true }, told = { Questie = true, TomTom = true } }'
def player(skin, saved=""):
    sessions = ", ".join('{ id = "s%d", name = "Session %d", char = "Kaelith Emberfall", start = %d, stop = %d, events = {}, trail = {}, zones = {} }' % (i, i, 1794600000 + i, 1794600100 + i) for i in range(20))
    sv = 'SterlingQuestDB = { opts = { skin = "%s" %s }, sessions = { %s } }' % (skin, saved, sessions)
    return sim.Player("Kaelith Emberfall", [], [6], level=38, sv=sv, account=ACC, questie=True, tomtom=True)
SETUP = '''
local Q = QUESTIE_Q
for i = 1, 60 do Q[1000 + i] = { name = "Quest With A Name Long Enough To Be Cut Short " .. i, zoneOrSort = 500, requiredLevel = 30, questLevel = 34, startedBy = { { 10 } }, finishedBy = { { 11 } } } end
for z = 1, 14 do Q[2000 + z] = { name = "Zone Quest " .. z, zoneOrSort = 3000 + z, requiredLevel = 30, questLevel = 34, startedBy = { { 10 } }, finishedBy = { { 11 } } } end
SterlingQuestDB.partners = {}
for i = 1, 10 do SterlingQuestDB.partners[i] = { name = "Partner" .. string.char(64 + i), on = true, k1 = "a" .. i, k2 = "b" .. i, class = "HUNTER" } end
local done = {}
for i = 1, 60 do done[1000 + i] = true end
for z = 1, 14 do done[2000 + z] = true end
S.snaps["PartnerA"] = { log = {}, completed = done, rank = {}, seq = 3, at = time() - 100, level = 39, source = "live", name = "PartnerA" }
S.UI_Toggle(true); S.UI_Tab("catchup"); local p = S.UI_Page("catchup"); p.zone = 500; p.manual = true; S.UI_Update()
S.CatchupStart("PartnerA", 500, true)
'''
for skin in ("wow", "navy"):
    P = player(skin); L, S = P.L, P.S
    def do(code): return L.eval("function(S) " + code + " end")(S)
    do(SETUP)

    # The window's size, and the rows each tab shows
    def size(): return (round(do('return SterlingQuestFrame:GetWidth()')), round(do('return SterlingQuestFrame:GetHeight()')))
    def rows(tab, field="rows"):
        do('S.UI_Tab("%s"); S.UI_Update(); S.UI_Update()' % tab)
        return do('local n = 0; for _, r in ipairs(S.UI_Page("%s").%s) do if r:IsShown() then n = n + 1 end end return n' % (tab, field))
    def counts(): return {"plan": rows("catchup", "planRows"), "zones": rows("catchup", "zoneRows"), "path": rows("path"), "sessions": rows("sessions"), "sync": rows("sync")}
    # Drags the corner to a size, like the game does
    def drag(w, h):
        do('''local m = SterlingQuestFrame; local g = m.grip; g._scripts.OnMouseDown(g, "LeftButton")
m:SetSize(%d, %d); if m._scripts.OnSizeChanged then m._scripts.OnSizeChanged(m, %d, %d) end''' % (w, h, w, h))
        sim.pump(1)
        mid = size()
        do('local g = SterlingQuestFrame.grip; g._scripts.OnMouseUp(g, "LeftButton")')
        return mid
    def overflow():
        return do('''local bad = {}
for tab, list in pairs({ catchup = "planRows", path = "rows", sessions = "rows", sync = "rows" }) do
    S.UI_Tab(tab); S.UI_Update(); local page = S.UI_Page(tab)
    for i, r in ipairs(page[list]) do if r:IsShown() and r:GetBottom() < page:GetBottom() + 20 then bad[#bad + 1] = tab .. i end end
end
return table.concat(bad, " ")''')

    base = counts()
    check(skin + ": standard size at first", size() == (370, 510), size())
    check(skin + ": the rows it always had", base["zones"] == 5 and base["sessions"] == 7 and base["sync"] == 6, base)
    check(skin + ": the grip is there", do('return SterlingQuestFrame.grip:IsShown()'))
    do('S.UI_Tab("catchup"); S.UI_Update(); NAMEW = S.UI_Page("catchup").planRows[2].text:GetWidth()')

    sim.pump(1)
    mid = drag(500, 740)
    check(skin + ": while you drag, the window isn't pulled back", mid == (500, 740), mid)
    check(skin + ": the size stays when you let go", size() == (500, 740), size())
    check(skin + ": and is saved", (do('return SterlingQuestDB.opts.mainW'), do('return SterlingQuestDB.opts.mainH')) == (500, 740))
    big = counts()
    check(skin + ": every tab shows more rows", all(big[k] > base[k] for k in base), (base, big))
    check(skin + ": every tab keeps the size", size() == (500, 740), size())
    check(skin + ": no row runs into the bottom buttons", overflow() == "", overflow())
    check(skin + ": the Sync list stops at the most partners you can have", big["sync"] == 10, big)
    do('S.UI_Tab("catchup"); S.UI_Update()')
    check(skin + ": wider: long quest names show more", do('return S.UI_Page("catchup").planRows[2].text:GetWidth() > NAMEW'))
    check(skin + ": the sessions list ends at its last row", do('S.UI_Tab("sessions"); local p = S.UI_Page("sessions"); for i = 1, 40 do p.listArea._scripts.OnMouseWheel(p.listArea, -1) end; local last; for _, r in ipairs(p.rows) do if r:IsShown() then last = r end end; return p.offset + p.visible == 20 and last.sess ~= nil'))

    # Less and More on Path
    do('S.UI_Tab("path"); S.UI_Update(); local b = S.UI_Page("path").more; b._scripts.OnClick(b, "LeftButton")')
    check(skin + ": Less: small, as wide as you made it, no grip", size() == (500, 157) and not do('return SterlingQuestFrame.grip:IsShown()'), size())
    do('local b = S.UI_Page("path").more; b._scripts.OnClick(b, "LeftButton")')
    n = do('local n = 0; for _, r in ipairs(S.UI_Page("path").rows) do if r:IsShown() then n = n + 1 end end return n')
    check(skin + ": More: your size again, filled at once", size() == (500, 740) and n == big["path"], (size(), n, big["path"]))

    # lock, limits, standard size
    do('SterlingQuestDB.opts.lock = true; S.UI_ApplyOptions()')
    check(skin + ": a locked window has no grip", not do('return SterlingQuestFrame.grip:IsShown()'))
    do('SterlingQuestDB.opts.lock = false; S.UI_ApplyOptions()')
    check(skin + ": unlocked: it's back", do('return SterlingQuestFrame.grip:IsShown()'))
    sim.pump(1)
    do('S.UI_Tab("catchup"); local g = SterlingQuestFrame.grip; g._scripts.OnMouseDown(g, "LeftButton"); g._scripts.OnMouseUp(g, "LeftButton"); g._scripts.OnMouseDown(g, "LeftButton"); g._scripts.OnMouseUp(g, "LeftButton")')
    check(skin + ": double-click: the standard size", size() == (370, 510) and do('return SterlingQuestDB.opts.mainW') is None, size())
    check(skin + ": with the rows it always had", counts() == base, (counts(), base))
    check(skin + ": no errors", P.errors() == 0, P.errors())

    # after a relog, and with a size that no longer fits
    P = player(skin, ", mainW = 900, mainH = 3000"); L, S = P.L, P.S
    do(SETUP)
    check(skin + ": a saved size is kept within the screen", size() == (560, 768), size())
    do('SterlingQuestDB.opts.scale = 1.5; S.UI_ApplyOptions()')
    check(skin + ": and shrinks with a bigger Window size setting", size()[1] < 768 and size()[1] >= 510, size())
    P = player(skin, ", mainW = 480, mainH = 640"); L, S = P.L, P.S
    do(SETUP)
    check(skin + ": your size is back after a relog", size() == (480, 640), size())
    check(skin + ": no errors after that", P.errors() == 0, P.errors())
print("ALL OK" if ok else "SOME FAILED")
