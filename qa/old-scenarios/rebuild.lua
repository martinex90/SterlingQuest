-- Reset all settings builds every window again: from each tab, twice over, with other windows open
local S = ...

local function fire(ev, ...) for _, f in ipairs(FRAMES) do local h = f._scripts.OnEvent; if h then pcall(h, f, ev, ...) end end end

fire("ADDON_LOADED", "Sterling"); fire("PLAYER_LOGIN")

local snag = 0

S.Safe = function(what, fn, ...) local ok, e = pcall(fn, ...); if not ok then snag = snag + 1; print("SNAG", what, e) end end

S.UI_Toggle(true); S.UI_Options()

for _, k in ipairs({ "sync", "path", "catchup", "sync" }) do
    S.UI_Tab(k)
    S.ResetSettings()

    if S.UI_CurrentTab() ~= k or not SterlingQuestFrame:IsShown() then print("FAIL " .. k .. ": the window or its tab didn't come back") end

    for _, tab in ipairs({ "sync", "path", "catchup" }) do S.UI_Tab(tab); S.UI_Update() end
end

print("windows after:", #S.windows, "compare:", pcall(S.UI_Compare), "profile:", pcall(S.UI_Profile), "share:", pcall(S.UI_ShareWindow))
print("snags:", snag)
