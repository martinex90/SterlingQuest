-- Sterling: its own maps. Zone artwork from the client's map tiles (plus the player's explored patches), in a window with
-- numbered pins and a list of the places beside it, and as small maps for other windows.
local _, S = ...
local msg = S.msg

local BG = { bgFile = "Interface\\Buttons\\WHITE8x8", edgeFile = "Interface\\Buttons\\WHITE8x8", edgeSize = 1 }
local BD = BackdropTemplateMixin and "BackdropTemplate" or nil
local CANVAS_W, PANEL_W = 700, 300
local ROW_H, HEAD_H = 32, 22

local win, canvas, art, view, panel, content
local zoom, ox, dy = 1, 0, 0          -- map zoom and pan (content offset inside the viewport, dy <= 0)
local baseH = 466
local tiles, fogs, lines, dots, pins = {}, {}, {}, {}, {}
local lineN, dotN, pinN = 0, 0, 0
local shown, zones                    -- what the window shows, and its places by zone for the side panel
local viewMap                         -- the zone on the map
local artCache, fogCache = {}, {}
local rowFrames, headFrames, collapsed = {}, {}, {}
local lit                             -- the quest whose pins are ringed

local KIND_TEXT = { pickup = "PICK UP", turnin = "TURN IN", ["do"] = "DO" }

---------------------------------------------------------------------------
-- Zone artwork + explored patches
---------------------------------------------------------------------------
local function artInfo(map)
    if artCache[map] ~= nil then return artCache[map] or nil end

    local info

    if C_Map and C_Map.GetMapArtLayers and C_Map.GetMapArtLayerTextures then
        local ok, layers = pcall(C_Map.GetMapArtLayers, map)
        local L = ok and layers and layers[1]

        if L and L.layerWidth and L.layerWidth > 0 then
            local ok2, tex = pcall(C_Map.GetMapArtLayerTextures, map, 1)

            if ok2 and tex and #tex > 0 then
                info = { w = L.layerWidth, h = L.layerHeight, tw = L.tileWidth, th = L.tileHeight, tex = tex }
            end
        end
    end

    artCache[map] = info or false

    return info
end

-- The explored-area textures for a map (cached)
local function exploredInfo(map)
    if fogCache[map] ~= nil then return fogCache[map] or nil end

    local list

    if C_MapExplorationInfo and C_MapExplorationInfo.GetExploredMapTextures then
        local ok, r = pcall(C_MapExplorationInfo.GetExploredMapTextures, map)

        if ok and r then list = r end
    end

    fogCache[map] = list or false

    return list
end

local revealHit, revealMiss

-- Paints a map's art into a frame at W x H: base tiles, then explored and revealed areas. tiles and fogs are that
-- frame's own texture pools. Returns the art info, or nil when the client has no art for the map.
local function paintArt(frame, tiles, fogs, map, W, H)
    revealHit, revealMiss = 0, 0

    for _, tile in ipairs(tiles) do tile:Hide() end
    for _, fog in ipairs(fogs) do fog:Hide() end

    local info = artInfo(map)

    if not info then return nil end

    local art = frame
    local cols = math.ceil(info.w / info.tw)
    local sx, sy = W / info.w, H / info.h
    local n = 0

    for i, fileID in ipairs(info.tex) do
        n = n + 1

        local texture = tiles[n]

        if not texture then texture = art:CreateTexture(nil, "BACKGROUND", nil, 0); tiles[n] = texture end

        local col, row = (i - 1) % cols, math.floor((i - 1) / cols)

        texture:SetTexture(fileID); texture:SetTexCoord(0, 1, 0, 1)
        texture:ClearAllPoints()
        texture:SetPoint("TOPLEFT", art, "TOPLEFT", col * info.tw * sx, -row * info.th * sy)
        texture:SetSize(info.tw * sx, info.th * sy)
        texture:Show()
    end

    -- Explored patches (same layout rules as Blizzard's MapExplorationDataProvider), plus every
    -- unexplored patch we know the texture for, so the whole zone is visible.
    local ex = exploredInfo(map)
    local patches, seen = {}, {}

    if ex then
        for _, e in ipairs(ex) do
            patches[#patches + 1] = e
            seen[e.textureWidth .. ":" .. e.textureHeight .. ":" .. e.offsetX .. ":" .. e.offsetY] = true
        end
    end

    if S.Reveal then
        local zone = S.Reveal[map]

        if zone then
            for key, files in pairs(zone) do
                if not seen[key] then
                    local w, h, x, y = key:match("^(%d+):(%d+):(%d+):(%d+)$")

                    if w then
                        local ids = {}

                        for id in files:gmatch("%d+") do ids[#ids + 1] = tonumber(id) end

                        patches[#patches + 1] = { textureWidth = tonumber(w), textureHeight = tonumber(h), offsetX = tonumber(x), offsetY = tonumber(y), fileDataIDs = ids }
                    end
                end
            end
        end
    end

    do
        local TILE = 256
        local f = 0

        for _, patch in ipairs(patches) do
            local wide, tall = math.ceil(patch.textureWidth / TILE), math.ceil(patch.textureHeight / TILE)

            for j = 1, tall do
                local ph, fh

                if j < tall then ph, fh = TILE, TILE else ph = patch.textureHeight % TILE; if ph == 0 then ph = TILE end; fh = 16; while fh < ph do fh = fh * 2 end end

                for k = 1, wide do
                    local pw, fw

                    if k < wide then pw, fw = TILE, TILE else pw = patch.textureWidth % TILE; if pw == 0 then pw = TILE end; fw = 16; while fw < pw do fw = fw * 2 end end

                    local id = patch.fileDataIDs[(j - 1) * wide + k]

                    if id then
                        f = f + 1

                        local texture = fogs[f]

                        if not texture then texture = art:CreateTexture(nil, "BACKGROUND", nil, 1); fogs[f] = texture end

                        local okT = texture:SetTexture(id)

                        if okT == false then texture:Hide(); texture:SetTexture(nil); revealMiss = (revealMiss or 0) + 1 else revealHit = (revealHit or 0) + 1 end

                        texture:SetTexCoord(0, pw / fw, 0, ph / fh)
                        texture:ClearAllPoints()
                        texture:SetPoint("TOPLEFT", art, "TOPLEFT", (patch.offsetX + (k - 1) * TILE) * sx, -(patch.offsetY + (j - 1) * TILE) * sy)
                        texture:SetSize(pw * sx, ph * sy)
                        texture:Show()
                    end
                end
            end
        end
    end

    return info
end

-- Draws the map window's art: sizes the view and canvas for the zoom and pan, then paints
local function drawArt(map)
    local info = artInfo(map)

    baseH = info and math.floor(CANVAS_W * info.h / info.w + .5) or math.floor(CANVAS_W * 2 / 3)

    view:SetSize(CANVAS_W, baseH)

    local W, H = CANVAS_W * zoom, baseH * zoom

    -- clamp the pan so the map always fills the viewport, then place the canvas
    ox = math.max(CANVAS_W - W, math.min(0, ox)); dy = math.max(baseH - H, math.min(0, dy))

    canvas:SetSize(W, H)
    canvas:ClearAllPoints(); canvas:SetPoint("TOPLEFT", view, "TOPLEFT", ox, -dy)
    art.fallback:SetShown(not info)
    paintArt(art, tiles, fogs, map, W, H)

    if not info then art.fallbackText:SetText(S.MapName(map) .. "\n|cff8891a5(no map art available on this client)|r") end

    return W, H
end

---------------------------------------------------------------------------
-- A small zone map for other windows (quest details): the zone's art with pins and paths. It opens zoomed in to a
-- quarter of the zone (half its width and height) around a spot; the wheel zooms, a drag pans, a plain click calls
-- frame.onClick(map). frame:SetPlace(map, x, y, pins, paths) shows a zone; pins = { { x =, y =, kind =, title = } },
-- kind "pickup", "turnin" or "both"; paths = { { { x =, y = }, ... } }. Coordinates are 0-100.
---------------------------------------------------------------------------
local MINI_COLOR = { pickup = { 1, .82, .2 }, turnin = { .49, .89, .64 }, both = { .95, .77, .42 }, ["do"] = { .54, .72, 1 } }
local MINI_MARK = { pickup = "!", turnin = "?", both = "!", ["do"] = "o" }
local MINI_ZOOM = 2

-- Makes a small zone map, w x h, on parent
function S.ZoneMap(parent, w, h)
    local frame = CreateFrame("Frame", nil, parent, BD)
    local st = { tiles = {}, fogs = {}, lines = {}, pins = {}, zoom = MINI_ZOOM, ox = 0, dy = 0, pinList = {}, paths = {} }

    frame:SetSize(w, h); frame:SetBackdrop(BG); frame:SetBackdropColor(.06, .07, .1, 1); frame:SetBackdropBorderColor(.25, .28, .4, 1)

    local vw, vh = w - 2, h - 2
    local view = CreateFrame("Frame", nil, frame); view:SetPoint("TOPLEFT", 1, -1); view:SetSize(vw, vh)

    if view.SetClipsChildren then view:SetClipsChildren(true) end

    local canvas = CreateFrame("Frame", nil, view); canvas:SetPoint("TOPLEFT", 0, 0); canvas:SetSize(vw, vh)

    canvas.fallback = canvas:CreateTexture(nil, "BACKGROUND", nil, 2); canvas.fallback:SetAllPoints(); canvas.fallback:SetColorTexture(.14, .16, .22, 1)
    frame.note = view:CreateFontString(nil, "OVERLAY", S.FONT_SMALL); frame.note:SetPoint("BOTTOM", 0, 6); frame.note:SetWidth(vw - 12); frame.note:SetTextColor(.6, .65, .75)
    frame.st, frame.view, frame.canvas = st, view, canvas

    -- The canvas size at the current zoom: the zone fills the view at zoom 1 (cut to fit, never stretched)
    local function size()
        local info = st.map and artInfo(st.map)
        local k = info and math.max(vw / info.w, vh / info.h) or 1
        local bw, bh = info and info.w * k or vw, info and info.h * k or vh

        return bw * st.zoom, bh * st.zoom
    end

    -- Keeps the canvas covering the view, then places it
    local function place(W, H)
        st.ox = math.max(vw - W, math.min(0, st.ox)); st.dy = math.max(vh - H, math.min(0, st.dy))

        canvas:ClearAllPoints(); canvas:SetPoint("TOPLEFT", view, "TOPLEFT", st.ox, -st.dy)
    end

    -- The canvas's line number i, made when first needed
    local function getLine(i) st.lines[i] = st.lines[i] or canvas:CreateLine(nil, "ARTWORK"); return st.lines[i] end

    -- The canvas's pin number i, made when first needed
    local function getPin(i)
        local pin = st.pins[i]

        if pin then return pin end

        pin = CreateFrame("Frame", nil, canvas); pin:SetSize(13, 13); pin:SetFrameLevel(canvas:GetFrameLevel() + 5)
        pin.ring = pin:CreateTexture(nil, "BACKGROUND"); pin.ring:SetPoint("TOPLEFT", -1, 1); pin.ring:SetPoint("BOTTOMRIGHT", 1, -1); pin.ring:SetColorTexture(0, 0, 0, .8)
        pin.bg = pin:CreateTexture(nil, "BORDER"); pin.bg:SetAllPoints(); pin.bg:SetColorTexture(1, 1, 1, 1)
        pin.mark = pin:CreateFontString(nil, "OVERLAY", S.FONT_SMALL); pin.mark:SetPoint("CENTER", 0, 0); pin.mark:SetTextColor(0, 0, 0)

        pin:EnableMouse(true)
        pin:SetScript("OnEnter", function(self) GameTooltip:SetOwner(self, "ANCHOR_RIGHT"); GameTooltip:AddLine(self.title or ""); GameTooltip:Show() end)
        pin:SetScript("OnLeave", function() GameTooltip:Hide() end)
        pin:SetScript("OnMouseUp", function() if frame.onClick and st.map then frame.onClick(st.map) end end)

        st.pins[i] = pin

        return pin
    end

    -- Paints the zone, its paths and pins at the current zoom and pan
    local function redraw()
        local W, H = size()

        canvas:SetSize(W, H)
        place(W, H)

        local info = st.map and paintArt(canvas, st.tiles, st.fogs, st.map, W, H)

        canvas.fallback:SetShown(not info)
        frame.note:SetText(info and "" or (st.map and S.MapName(st.map) or ""))

        for _, line in ipairs(st.lines) do line:Hide() end
        for _, pin in ipairs(st.pins) do pin:Hide() end

        local n = 0

        for _, path in ipairs(canvas.CreateLine and st.paths or {}) do
            for i = 2, #path do
                n = n + 1

                local line = getLine(n)

                line:SetColorTexture(.95, .77, .42, .85); line:SetThickness(2)
                line:SetStartPoint("TOPLEFT", canvas, path[i - 1].x / 100 * W, -path[i - 1].y / 100 * H)
                line:SetEndPoint("TOPLEFT", canvas, path[i].x / 100 * W, -path[i].y / 100 * H)
                line:Show()
            end
        end

        for i, mark in ipairs(st.pinList) do
            local pin = getPin(i)
            local color = MINI_COLOR[mark.kind] or MINI_COLOR.both

            pin.bg:SetVertexColor(color[1], color[2], color[3], 1); pin.mark:SetText(MINI_MARK[mark.kind] or "!"); pin.title = mark.title

            pin:ClearAllPoints(); pin:SetPoint("CENTER", canvas, "TOPLEFT", mark.x / 100 * W, -mark.y / 100 * H)
            pin:Show()
        end
    end

    -- Shows a zone, zoomed to a quarter of it around x, y
    function frame:SetPlace(map, x, y, pins, paths)
        st.map, st.pinList, st.paths, st.zoom = map, pins or {}, paths or {}, MINI_ZOOM

        local W, H = size()

        st.ox, st.dy = vw / 2 - (x or 50) / 100 * W, vh / 2 - (y or 50) / 100 * H

        redraw()
    end

    -- The cursor's spot inside the view, down-positive
    local function cursor()
        local cx, cy = GetCursorPosition()
        local sc = view:GetEffectiveScale() or 1

        return cx / sc - (view:GetLeft() or 0), (view:GetTop() or 0) - cy / sc
    end

    view:EnableMouse(true); view:EnableMouseWheel(true)
    view:SetScript("OnMouseWheel", function(_, delta)
        if not st.map then return end

        local cx, cy = cursor()
        local px, py = (cx - st.ox) / st.zoom, (cy - st.dy) / st.zoom

        st.zoom = math.max(1, math.min(6, st.zoom * (delta > 0 and 1.25 or 0.8)))
        st.ox, st.dy = cx - px * st.zoom, cy - py * st.zoom

        redraw()
    end)

    -- a press and release without moving is a click (the full map); moving more than a few pixels drags the map
    view:SetScript("OnMouseDown", function(_, btn)
        if btn ~= "LeftButton" or not st.map then return end

        st.down, st.dragged = true, false
        st.sx, st.sy = cursor(); st.ox0, st.dy0 = st.ox, st.dy
    end)

    view:SetScript("OnUpdate", function()
        if not st.down then return end
        if IsMouseButtonDown and not IsMouseButtonDown("LeftButton") then st.down = false return end

        local cx, cy = cursor()

        if not st.dragged and math.abs(cx - st.sx) + math.abs(cy - st.sy) < 4 then return end

        st.dragged = true
        st.ox, st.dy = st.ox0 + (cx - st.sx), st.dy0 + (cy - st.sy)

        place(size())
    end)

    view:SetScript("OnMouseUp", function(_, btn)
        local click = st.down and not st.dragged and btn == "LeftButton"

        st.down = false

        if click and frame.onClick and st.map then frame.onClick(st.map) end
    end)

    -- lights up on hover
    view:SetScript("OnEnter", function() frame:SetBackdropBorderColor(S.AR, S.AG, S.AB, 1) end)
    view:SetScript("OnLeave", function() frame:SetBackdropBorderColor(.25, .28, .4, 1) end)

    return frame
end

---------------------------------------------------------------------------
-- The map window: a zone with places on it, and a list of them beside it. shown = { name =, places =, marks =, paths =, tag = },
-- marks being every spot of every place: { place =, map =, x =, y = }.
---------------------------------------------------------------------------

-- The maps with something on them, in the order of the list
local function shownMaps()
    local seen, list = {}, {}

    for _, mark in ipairs(shown and shown.marks or {}) do if not seen[mark.map] then seen[mark.map] = true; list[#list + 1] = mark.map end end

    return list
end

-- The side panel's list: a heading per zone, a row per place
local function buildZones()
    local byMap = {}

    zones = {}

    for _, p in ipairs(shown.places) do
        local key = p.map or 0
        local zone = byMap[key]

        if not zone then
            zone = { map = p.map, name = p.map and S.MapName(p.map) or "No place on a map", rows = {} }
            byMap[key] = zone; zones[#zones + 1] = zone
        end

        local spawns = p.spawns or {}
        local sp = spawns[1]
        local bits = {}

        if p.npc and p.npc ~= "" then bits[#bits + 1] = p.npc .. (sp and (" (%.0f, %.0f)"):format(sp.x, sp.y) or "") end
        if #spawns > 1 then bits[#bits + 1] = #spawns .. " places" end
        if p.note and p.note ~= "" then bits[#bits + 1] = p.note end

        zone.rows[#zone.rows + 1] = { place = p, sub = table.concat(bits, "  -  "), x = sp and sp.x, y = sp and sp.y }
    end
end

-- A row in the side panel, made when first needed
local function rowFrame(i)
    local row = rowFrames[i]

    if row then return row end

    row = CreateFrame("Button", nil, content)

    row:SetHeight(ROW_H)

    row.bg = row:CreateTexture(nil, "BACKGROUND"); row.bg:SetAllPoints(); row.bg:SetColorTexture(1, 1, 1, .035)
    row.hl = row:CreateTexture(nil, "BORDER"); row.hl:SetAllPoints(); row.hl:SetColorTexture(S.AR, S.AG, S.AB, .18); row.hl:Hide()
    row.badge = row:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall"); row.badge:SetPoint("LEFT", 6, 0); row.badge:SetWidth(20); row.badge:SetJustifyH("RIGHT"); row.badge:SetTextColor(.6, .65, .75)
    row.kind = row:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall"); row.kind:SetPoint("TOPLEFT", 30, -4); row.kind:SetWidth(52); row.kind:SetJustifyH("LEFT")
    row.label = row:CreateFontString(nil, "OVERLAY", S.FONT_SMALL); row.label:SetPoint("TOPLEFT", 84, -4); row.label:SetPoint("RIGHT", -6, 0); row.label:SetJustifyH("LEFT"); row.label:SetWordWrap(false)
    row.sub = row:CreateFontString(nil, "OVERLAY", S.FONT_SMALL); row.sub:SetPoint("BOTTOMLEFT", 84, 4); row.sub:SetPoint("RIGHT", -6, 0); row.sub:SetJustifyH("LEFT"); row.sub:SetWordWrap(false); row.sub:SetTextColor(.56, .6, .7)

    row:SetScript("OnEnter", function(self) self.hl:Show(); if self.row then S.ViewerLight(self.row.place.qid) end end)
    row:SetScript("OnLeave", function(self) self.hl:Hide(); if lit then S.ViewerLight(nil) end end)

    -- its zone, with the place in the middle when zoomed in
    row:SetScript("OnClick", function(self)
        if not (self.row and self.row.x) then return end

        viewMap = self.row.place.map
        ox, dy = CANVAS_W / 2 - self.row.x / 100 * CANVAS_W * zoom, baseH / 2 - self.row.y / 100 * baseH * zoom

        S.ViewerRedraw()
    end)

    rowFrames[i] = row

    return row
end

-- A zone heading in the side panel, made when first needed
local function headFrame(i)
    local h = headFrames[i]

    if h then return h end

    h = CreateFrame("Button", nil, content)

    h:SetHeight(HEAD_H)

    h.bg = h:CreateTexture(nil, "BACKGROUND"); h.bg:SetAllPoints(); h.bg:SetColorTexture(.16, .2, .33, 1)
    h.chev = h:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall"); h.chev:SetPoint("LEFT", 8, 0); h.chev:SetTextColor(.7, .75, .85)
    h.name = h:CreateFontString(nil, "OVERLAY", "GameFontNormal"); h.name:SetPoint("LEFT", 22, 0); h.name:SetPoint("RIGHT", -6, 0); h.name:SetJustifyH("LEFT"); h.name:SetWordWrap(false)

    h:RegisterForClicks("LeftButtonUp", "RightButtonUp")
    h:SetScript("OnClick", function(self, btn)
        if btn == "RightButton" then collapsed[self.idx] = not collapsed[self.idx] else viewMap = self.zone.map or viewMap end

        S.ViewerRedraw()
    end)

    h:SetScript("OnEnter", function(self) GameTooltip:SetOwner(self, "ANCHOR_LEFT"); GameTooltip:AddLine(self.zone.name); GameTooltip:AddLine("Click: jump here.  Right-click: fold / unfold.", .5, .55, .65); GameTooltip:Show() end)
    h:SetScript("OnLeave", function() GameTooltip:Hide() end)

    headFrames[i] = h

    return h
end

-- Draws the side panel; the zone on the map has a gold heading
local function drawList()
    for _, r in ipairs(rowFrames) do r:Hide() end
    for _, h in ipairs(headFrames) do h:Hide() end

    local y, n = 0, 0

    for i, zone in ipairs(zones) do
        local h = headFrame(i)

        h.zone, h.idx = zone, i

        h.chev:SetText(collapsed[i] and "+" or "-")
        h.name:SetText(zone.name)

        if zone.map == viewMap then h.name:SetTextColor(1, .85, .3) else h.name:SetTextColor(.9, .92, 1) end

        h:ClearAllPoints(); h:SetPoint("TOPLEFT", content, "TOPLEFT", 0, -y); h:SetPoint("RIGHT", content, "RIGHT", 0, 0)
        h:Show()

        y = y + HEAD_H + 1

        for _, row in ipairs(collapsed[i] and {} or zone.rows) do
            n = n + 1

            local r = rowFrame(n)
            local color = MINI_COLOR[row.place.kind] or MINI_COLOR.both

            r.row = row

            r.kind:SetText(KIND_TEXT[row.place.kind] or ""); r.kind:SetTextColor(color[1], color[2], color[3])
            r.label:SetText(row.place.quest or "")
            r.sub:SetText(row.sub)
            r.badge:SetText(row.place.n and tostring(row.place.n) or "")

            if row.place.later then r.label:SetTextColor(.7, .72, .78) else r.label:SetTextColor(S.TR, S.TG, S.TB) end

            r:ClearAllPoints(); r:SetPoint("TOPLEFT", content, "TOPLEFT", 0, -y); r:SetPoint("RIGHT", content, "RIGHT", 0, 0)
            r:Show()

            y = y + ROW_H + 1
        end
    end

    content:SetHeight(math.max(y, 10))
end

---------------------------------------------------------------------------
-- Map drawing
---------------------------------------------------------------------------

-- A stretch of a walking route in canvas pixels (top-left origin): the game's line object when the client has it, dots otherwise
local function segment(x1, y1, x2, y2)
    if canvas.CreateLine then
        lineN = lineN + 1

        local l = lines[lineN]

        if not l then l = canvas:CreateLine(nil, "ARTWORK"); lines[lineN] = l end

        l:SetColorTexture(.95, .77, .42, .85); l:SetThickness(2)
        l:SetStartPoint("TOPLEFT", canvas, x1, -y1); l:SetEndPoint("TOPLEFT", canvas, x2, -y2)
        l:Show()

        return
    end

    local dx, dy = x2 - x1, y2 - y1
    local n = math.max(1, math.floor(math.sqrt(dx * dx + dy * dy) / 3))

    for i = 0, n do
        dotN = dotN + 1

        local d = dots[dotN]

        if not d then d = canvas:CreateTexture(nil, "ARTWORK"); d:SetColorTexture(.95, .77, .42, .85); d:SetSize(2, 2); dots[dotN] = d end

        d:ClearAllPoints(); d:SetPoint("CENTER", canvas, "TOPLEFT", x1 + dx * i / n, -(y1 + dy * i / n))
        d:Show()
    end
end

-- A pin's tooltip: each NPC there, with its quests
local function pinTip(marks)
    local who

    for _, mark in ipairs(marks) do
        local p = mark.place
        local at = (p.npc or "") .. (" (%.0f, %.0f)"):format(mark.x, mark.y)
        local color = MINI_COLOR[p.kind] or MINI_COLOR.both

        if at ~= who then GameTooltip:AddLine(at, 1, 1, 1); who = at end

        GameTooltip:AddDoubleLine((p.n and (p.n .. ". ") or "") .. (p.quest or ""), (KIND_TEXT[p.kind] or ""):lower(), .85, .88, .95, color[1], color[2], color[3])

        if p.note and p.note ~= "" then GameTooltip:AddLine(p.note, .56, .6, .7) end
    end

    GameTooltip:AddLine("Click: set arrow.", .5, .55, .65)
    GameTooltip:Show()
end

-- The next free pin
local function getPin()
    pinN = pinN + 1

    local pin = pins[pinN]

    if pin then return pin end

    pin = CreateFrame("Frame", nil, canvas)

    pin:SetSize(14, 14); pin:SetFrameLevel(canvas:GetFrameLevel() + 5)

    pin.glow = pin:CreateTexture(nil, "BACKGROUND", nil, -1); pin.glow:SetPoint("TOPLEFT", -4, 4); pin.glow:SetPoint("BOTTOMRIGHT", 4, -4); pin.glow:SetColorTexture(1, 1, 1, .9); pin.glow:Hide()
    pin.ring = pin:CreateTexture(nil, "BACKGROUND"); pin.ring:SetPoint("TOPLEFT", -1, 1); pin.ring:SetPoint("BOTTOMRIGHT", 1, -1); pin.ring:SetColorTexture(0, 0, 0, .7)
    pin.bg = pin:CreateTexture(nil, "BORDER"); pin.bg:SetAllPoints(); pin.bg:SetColorTexture(1, 1, 1, 1)
    pin.num = pin:CreateFontString(nil, "OVERLAY", S.FONT_SMALL); pin.num:SetPoint("CENTER", 0, 0); pin.num:SetTextColor(0, 0, 0)

    pin:EnableMouse(true)
    pin:SetScript("OnEnter", function(self) GameTooltip:SetOwner(self, "ANCHOR_RIGHT"); pinTip(self.list) end)
    pin:SetScript("OnLeave", function() GameTooltip:Hide() end)

    -- the arrow goes there
    pin:SetScript("OnMouseUp", function(self)
        local mark = self.list[1]
        local p = mark.place

        S.SetWaypoint({ kind = p.kind, qid = p.qid, quest = p.quest, npc = p.npc, map = mark.map, x = mark.x, y = mark.y })
        msg("Arrow set: " .. (p.quest or "") .. ((p.npc and p.npc ~= "") and (", " .. p.npc) or "") .. ".")
    end)

    pins[pinN] = pin

    return pin
end

-- The pins on a map. Places closer together than a pin is wide share one; zooming in splits them up.
-- It carries their numbers, or ! and ? when they have none, and is faded when nothing there can be done yet.
local function drawPins(map, W, H)
    local spots = {}

    for _, mark in ipairs(shown.marks) do
        if mark.map == map then
            local x, y = mark.x / 100 * W, mark.y / 100 * H
            local spot

            for _, other in ipairs(spots) do if math.abs(other.x - x) < 17 and math.abs(other.y - y) < 14 then spot = other break end end

            if not spot then spot = { x = x, y = y, list = {} }; spots[#spots + 1] = spot end

            spot.list[#spot.list + 1] = mark
        end
    end

    for _, spot in ipairs(spots) do
        local pin = getPin()
        local kind, later, numbers, seen = nil, true, {}, {}

        for _, mark in ipairs(spot.list) do
            local p = mark.place

            kind = (kind == nil or kind == p.kind) and p.kind or "both"

            if not p.later then later = false end
            if p.n and not seen[p.n] then seen[p.n] = true; numbers[#numbers + 1] = p.n end
        end

        local color = MINI_COLOR[kind] or MINI_COLOR.both
        local text = table.concat(numbers, ",", 1, math.min(#numbers, 3)) .. (#numbers > 3 and "+" or "")

        if text == "" then text = MINI_MARK[kind] or "!" end

        pin.bg:SetVertexColor(color[1], color[2], color[3], 1)
        pin.num:SetText(text)

        pin:SetWidth(math.max(14, (pin.num:GetStringWidth() or 8) + 6))

        pin.list = spot.list

        pin:ClearAllPoints(); pin:SetPoint("CENTER", canvas, "TOPLEFT", spot.x, -spot.y)
        pin:SetAlpha(later and .55 or 1)
        pin:Show()
    end

    S.ViewerLight(lit)
end

-- Draws the map window: art, routes, pins, side panel
local function redraw()
    if not (win and win:IsShown() and shown) then return end

    lineN, dotN, pinN = 0, 0, 0

    for _, line in ipairs(lines) do line:Hide() end
    for _, dot in ipairs(dots) do dot:Hide() end
    for _, pin in ipairs(pins) do pin:Hide() end

    local map = viewMap
    local W, H = drawArt(map)

    win:SetHeight(math.max(baseH + 50, 420))
    panel:SetHeight(baseH)

    local maps = shownMaps()
    local idx = 0

    for i, m in ipairs(maps) do if m == map then idx = i end end

    win.title:SetText(shown.name)
    win.sub:SetText(S.MapName(map) .. (#maps > 1 and ("   " .. idx .. "/" .. #maps .. " zones") or "")
        .. (zoom > 1 and ("   %.1fx zoom  (wheel to zoom, drag to pan, double-click to reset)"):format(zoom) or ""))
    win.prev:SetEnabled(#maps > 1); win.next:SetEnabled(#maps > 1)

    -- where an NPC that walks about goes
    for _, path in ipairs(shown.paths) do
        for i = 2, path.map == map and #path.points or 0 do
            local a, b = path.points[i - 1], path.points[i]

            segment(a.x / 100 * W, a.y / 100 * H, b.x / 100 * W, b.y / 100 * H)
        end
    end

    drawPins(map, W, H)
    drawList()
end

local queued = false

-- Redraws the map window on the next frame
function S.ViewerRedraw()
    if queued then return end

    queued = true

    C_Timer.After(0.05, function() queued = false; if not S.InCombat() then S.Safe("viewer", redraw) end end)
end

---------------------------------------------------------------------------
-- Window
---------------------------------------------------------------------------
local function build()
    win = CreateFrame("Frame", "SterlingQuestMapViewer", UIParent, BD)

    S.SkinWindow(win)
    win:SetSize(CANVAS_W + PANEL_W + 18, 600); win:SetPoint("CENTER", UIParent, "CENTER", 0, 40)
    win:SetFrameStrata("HIGH"); win:SetToplevel(true)
    win:SetMovable(true); win:EnableMouse(true); win:SetClampedToScreen(true); win:RegisterForDrag("LeftButton")
    win:SetScript("OnDragStart", function(self) self:StartMoving() end)
    win:SetScript("OnDragStop", function(self)
        self:StopMovingOrSizing()

        local p, _, rp, x, y = self:GetPoint(); SterlingQuestDB.pos = SterlingQuestDB.pos or {}; SterlingQuestDB.pos.viewer = { p, rp, x, y }
    end)

    local pos = SterlingQuestDB.pos and SterlingQuestDB.pos.viewer

    if pos then win:ClearAllPoints(); win:SetPoint(pos[1], UIParent, pos[2], pos[3], pos[4]) end

    tinsert(UISpecialFrames, "SterlingQuestMapViewer")

    -- header
    local head = win:CreateTexture(nil, "ARTWORK"); head:SetPoint("TOPLEFT", 1, -1); head:SetPoint("TOPRIGHT", -1, -1); head:SetHeight(42); head:SetColorTexture(.16, .2, .33, 1)

    if S.WowSkin() then head:SetColorTexture(0, 0, 0, 0); if win.titleTile then win.titleTile:SetHeight(42) end end

    local logo = win:CreateTexture(nil, "OVERLAY"); logo:SetSize(18, 18); logo:SetPoint("TOPLEFT", 10, -6); logo:SetTexture("Interface\\AddOns\\Sterling\\Media\\icon")

    win.title = win:CreateFontString(nil, "OVERLAY", "GameFontNormal"); win.title:SetPoint("LEFT", logo, "RIGHT", 7, 0); win.title:SetTextColor(.96, .97, 1); win.title:SetText("Sterling Quest Sync Map")
    win.sub = win:CreateFontString(nil, "OVERLAY", S.FONT_SMALL); win.sub:SetPoint("TOPLEFT", 10, -26); win.sub:SetTextColor(.75, .8, .9)

    local close = CreateFrame("Button", nil, win, "UIPanelCloseButton"); close:SetScale(.8); close:SetPoint("CENTER", head, "TOPRIGHT", -17, -19)   -- centred on the title row

    close:SetScript("OnClick", function() win:Hide() end)   -- the template's default goes through HideUIPanel, which addons can't use in combat

    win.close = close

    win.next = CreateFrame("Button", nil, win, "UIPanelButtonTemplate"); win.next:SetSize(26, 20); win.next:SetPoint("TOPRIGHT", -30, -11); win.next:SetText(">")
    win.prev = CreateFrame("Button", nil, win, "UIPanelButtonTemplate"); win.prev:SetSize(26, 20); win.prev:SetPoint("RIGHT", win.next, "LEFT", -2, 0); win.prev:SetText("<")

    -- Moves to the previous or next map with something on it
    local function step(d)
        local maps = shownMaps(); if #maps < 2 then return end
        local idx = 1; for i, map in ipairs(maps) do if map == viewMap then idx = i end end

        idx = ((idx - 1 + d) % #maps) + 1
        viewMap = maps[idx]; S.ViewerRedraw()
    end

    win.prev:SetScript("OnClick", function() step(-1) end)
    win.next:SetScript("OnClick", function() step(1) end)

    win.world = CreateFrame("Button", nil, win, "UIPanelButtonTemplate"); win.world:SetSize(74, 20); win.world:SetPoint("RIGHT", win.prev, "LEFT", -6, 0); win.world:SetText("World map")

    win.world:SetScript("OnClick", function() S.ShowZoneOnMap(viewMap) end)

    -- map art + canvas
    view = CreateFrame("Frame", nil, win); view:SetPoint("TOPLEFT", 6, -44); view:SetSize(CANVAS_W, 466)

    if view.SetClipsChildren then view:SetClipsChildren(true) end

    view:EnableMouse(true); view:EnableMouseWheel(true)

    -- The cursor's spot inside the map view
    local function cursorInView()
        local x, y = GetCursorPosition(); local sc = view:GetEffectiveScale()

        return x / sc - view:GetLeft(), view:GetTop() - y / sc      -- down-positive
    end

    view:SetScript("OnMouseWheel", function(_, delta)
        local cx, cy = cursorInView()
        local px, py = (cx - ox) / zoom, (cy - dy) / zoom        -- map point under the cursor
        local nz = math.max(1, math.min(6, zoom * (delta > 0 and 1.25 or 0.8)))

        if nz < 1.05 then nz = 1 end

        zoom = nz
        ox, dy = cx - px * zoom, cy - py * zoom

        if zoom == 1 then ox, dy = 0, 0 end

        S.ViewerRedraw()
    end)

    local panning, sx0, sy0, ox0, dy0
    local lastClick = 0

    view:SetScript("OnMouseDown", function(_, btn)
        if btn ~= "LeftButton" then return end

        local now = GetTime()

        if now - lastClick < 0.35 then lastClick = 0; zoom, ox, dy = 1, 0, 0; panning = false; S.ViewerRedraw() return end

        lastClick = now

        if zoom == 1 then return end

        panning = true; sx0, sy0 = cursorInView(); ox0, dy0 = ox, dy
    end)

    view:SetScript("OnMouseUp", function() panning = false end)
    view:SetScript("OnUpdate", function()
        if not panning then return end
        if not IsMouseButtonDown or not IsMouseButtonDown("LeftButton") then panning = false return end

        local cx, cy = cursorInView()
        local nox, ndy = ox0 + (cx - sx0), dy0 + (cy - sy0)

        nox = math.max(CANVAS_W - CANVAS_W * zoom, math.min(0, nox)); ndy = math.max(baseH - baseH * zoom, math.min(0, ndy))

        if nox ~= ox or ndy ~= dy then
            ox, dy = nox, ndy

            canvas:ClearAllPoints(); canvas:SetPoint("TOPLEFT", view, "TOPLEFT", ox, -dy)
        end
    end)

    art = CreateFrame("Frame", nil, view); art:SetPoint("TOPLEFT", 0, 0)
    art.fallback = art:CreateTexture(nil, "BACKGROUND", nil, 2); art.fallback:SetAllPoints(); art.fallback:SetColorTexture(.14, .16, .22, 1)
    art.fallbackText = art:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge"); art.fallbackText:SetPoint("CENTER")
    canvas = art

    art:SetSize(CANVAS_W, 466)

    -- the list beside it
    panel = CreateFrame("Frame", nil, win, BD)

    S.SkinBox(panel); panel:SetBackdropColor(.08, .09, .13, 1); panel:SetBackdropBorderColor(.25, .28, .4, 1)
    panel:SetPoint("TOPLEFT", view, "TOPRIGHT", 6, 0); panel:SetSize(PANEL_W, 466)

    local scroll = CreateFrame("ScrollFrame", "SterlingQuestViewerScroll", panel, "UIPanelScrollFrameTemplate")

    scroll:SetPoint("TOPLEFT", 4, -4); scroll:SetPoint("BOTTOMRIGHT", -26, 4)

    content = CreateFrame("Frame", nil, scroll)

    content:SetSize(PANEL_W - 32, 10)
    scroll:SetScrollChild(content)
    scroll:SetScript("OnSizeChanged", function(self, w) content:SetWidth(w) end)

    win:SetScript("OnShow", function() S.ViewerRedraw() end)
    win:SetScript("OnHide", function() shown = nil end)

    win:Hide()
end

-- Rings a quest's pins on the map; nil: none
function S.ViewerLight(qid)
    lit = qid

    for i = 1, pinN do
        local pin = pins[i]
        local on = false

        for _, mark in ipairs(qid and pin.list or {}) do if mark.place.qid == qid then on = true end end

        pin.glow:SetShown(on); pin:SetFrameLevel(canvas:GetFrameLevel() + (on and 7 or 5))
    end
end

-- The mark of the places the map window shows now; nil when it's closed or its places have none
function S.ViewerTag() return win and win:IsShown() and shown and shown.tag or nil end

-- Opens the map window on places. places = { { kind = "pickup", "do" or "turnin", qid =, quest =, npc =, map =,
-- spawns = { { x =, y = } }, paths =, n = number on the pin, later = can't be done yet (faded), note = why } }, in the order
-- the side panel lists them. tag: the caller's own mark for S.ViewerTag. Without a map it's an update of the places on show:
-- zone and zoom stay.
function S.ViewerShowPlaces(title, places, map, tag)
    if not win then build() end

    shown = { name = title, places = places, marks = {}, paths = {}, tag = tag }

    for _, p in ipairs(places) do
        for _, sp in ipairs(p.map and p.spawns or {}) do shown.marks[#shown.marks + 1] = { place = p, map = p.map, x = sp.x, y = sp.y } end
        for _, points in ipairs(p.paths or {}) do shown.paths[#shown.paths + 1] = { map = p.map, points = points } end
    end

    buildZones()

    if map then viewMap, zoom, ox, dy, collapsed = map, 1, 0, 0, {} end

    win:Show(); S.ViewerRedraw()

    if S.InCombat() then S.Safe("viewer", redraw) end     -- you asked for it, so draw it once now
end
