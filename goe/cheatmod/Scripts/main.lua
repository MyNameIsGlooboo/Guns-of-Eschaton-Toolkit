-- Guns of Eschaton Toolkit: live cheats (UE4SS Lua mod).
-- Numpad keys in game, or the toolkit's Live cheats page through two small files:
--   commands.txt  toolkit -> game   seq <TAB> command <TAB> argument...
--   status.txt    game -> toolkit   key=value lines, rewritten every second
-- Every switch is off when the game starts. Nothing here edits save files.

local DIR = "ue4ss/Mods/GoeCheats/"
local VERSION = 14

local SWITCHES = { "god", "stamina", "powder", "items", "speed", "memory", "loot", "carry", "fly" }
local on = {}
local lastMessage = ""

local STATUS_ATTRIBUTES = {
    "Burn", "Exhaustion", "Exposure", "FearPropaganda", "FearLaw", "PlagueZombie",
    "PlagueParasites", "PlagueMiniBarons", "BleedArterial", "BleedVenous", "BleedVampiricBite",
}
-- switch -> attribute and the value it gets while on
local BOOSTS = {
    memory = { "MemoryMultiplier", function(v) return v * 5 end },
    loot = { "LootChanceMult", function(v) return v * 5 end },
    carry = { "MaxWeight", function() return 9999 end },
}
local UNLIMITED_TABLES = { "DT_Items_Bullets", "DT_Items_SupportConsumable", "DT_Items_AttackConsumable" }
local SPEED = 1.35

local function say(msg)
    lastMessage = msg
    print("[GoeCheats] " .. msg .. "\n")
end

local function valid(o) return o ~= nil and o:IsValid() end

local function Hero()
    for _, pc in ipairs(FindAllOf("PlayerController") or {}) do
        if pc:IsValid() and pc:IsLocalController() then
            local pawn = pc.Pawn
            -- menus and loading screens have other pawns
            if valid(pawn) and pawn:GetClass():GetFName():ToString():find("Hero") then
                if valid(pawn.AttributeSetHero) then return pawn end
            end
        end
    end
end

local highest = {}     -- item row -> highest amount seen while "items" was on
local highestOwner     -- the hero and world those amounts belong to

local cachedHero
local function CurrentHero()
    if not valid(cachedHero) or not valid(cachedHero.AttributeSetHero) then cachedHero = Hero() end
    return cachedHero
end

local function WorldSave()
    local sub = FindFirstOf("DG_SaveGameSubsystem")
    if valid(sub) and valid(sub.WorldSaveGameObject) then return sub.WorldSaveGameObject end
end

local function Set(set, name, value, current)
    local a = set[name]
    a.BaseValue = value
    a.CurrentValue = current or value
end

local function Fill(set, name, maxName)
    local max = set[maxName].CurrentValue
    if max > 0 and set[name].CurrentValue < max then Set(set, name, max) end
end

local saved = {}       -- switch -> { set = attribute set name, base, current = normal values }
local function ApplyBoosts(set)
    local owner = set:GetFullName()
    for key, boost in pairs(BOOSTS) do
        local name, value = boost[1], boost[2]
        local old = saved[key]
        if on[key] then
            if not old or old.set ~= owner then
                -- current includes the game's own bonuses, so keep both
                old = { set = owner, base = set[name].BaseValue, current = set[name].CurrentValue }
                saved[key] = old
            end
            local want = value(old.current)
            local now = set[name].CurrentValue
            if now ~= want then
                -- the game changed a value we had set: noted once, to decide how to treat it
                if old.written and not old.logged and math.abs(now - want) > 0.01 then
                    old.logged = true
                    print(string.format("[GoeCheats] %s changed by the game: was %s, set %s, now %s\n",
                                        name, tostring(old.current), tostring(want), tostring(now)))
                end
                Set(set, name, want)
                old.written = true
            end
        elseif old then
            if old.set == owner then Set(set, name, old.base, old.current) end
            saved[key] = nil
        end
    end
end

-- The game recomputes walk speed itself, so the whole hero runs on a faster clock instead.
-- Only a normal clock is changed: the game's own slow or stop effects stay.
local function ApplySpeed(hero)
    local now = hero.CustomTimeDilation
    if on.speed then
        if math.abs(now - 1) < 0.01 then hero.CustomTimeDilation = SPEED end
    elseif math.abs(now - SPEED) < 0.01 then
        hero.CustomTimeDilation = 1
    end
end

local function EachItem(hero, fn)
    local inv = hero.Inventory
    if not valid(inv) then return end
    inv.AllItems:ForEach(function(_, element)
        local item = element:get()
        local data = item.Data
        local ok, tableName = pcall(function() return data.DataTable:GetFName():ToString() end)
        if ok then return fn(inv, item, tableName, data.RowName:ToString()) end
    end)
end

local function ApplyItems(hero)
    if not on.items then highest = {} return end
    -- another character or slot has its own amounts
    local save = WorldSave()
    local owner = hero:GetFullName() .. "|" .. (save and save:GetFullName() or "")
    if owner ~= highestOwner then highest, highestOwner = {}, owner end

    local refill = {}
    EachItem(hero, function(_, item, tableName, row)
        for _, wanted in ipairs(UNLIMITED_TABLES) do
            if tableName == wanted then
                local key, amount = tableName .. ":" .. row, item.Amount
                local best = highest[key]
                if not best or amount > best then
                    highest[key] = amount
                elseif amount < best then
                    refill[key] = best - amount
                end
            end
        end
    end)
    -- adding can move the inventory's array, so never add while walking it
    for key, missing in pairs(refill) do
        local inventory, data
        EachItem(hero, function(inv, item, tableName, row)
            if tableName .. ":" .. row == key then
                inventory, data = inv, item.Data
                return true
            end
        end)
        if data then pcall(function() inventory:AddOrRemoveItem(data, missing, true, true) end) end
    end
end

local function Heal(hero)
    local set = hero.AttributeSetHero
    Fill(set, "Health", "MaxHealth")
    Fill(set, "Stamina", "MaxStamina")
    Fill(set, "Powder", "MaxPowder")
    for _, name in ipairs(STATUS_ATTRIBUTES) do
        if set[name].CurrentValue > 0 then Set(set, name, 0) end
    end
end

-- one remembered place, forgotten when the world is loaded again
local mark
local function Mark(hero)
    local l = hero:K2_GetActorLocation()
    mark = { X = l.X, Y = l.Y, Z = l.Z, world = hero:GetWorld():GetFullName() }
    say("place marked")
end

local function Back(hero)
    if not mark then return say("mark a place first") end
    if mark.world ~= hero:GetWorld():GetFullName() then return say("that place is in another area") end
    local ok = hero:K2_TeleportTo({ X = mark.X, Y = mark.Y, Z = mark.Z + 50.0 }, hero:K2_GetActorRotation())
    say(ok and "back at the marked place" or "could not move there")
end

-- A see-through bar along the top of the screen, drawn by the game's own UI. It takes no clicks and
-- no focus. Numpad * hides it; bar.txt remembers that.
local BAR = {
    { "1 God", "god" }, { "2 Stamina", "stamina" }, { "3 Powder", "powder" }, { "4 Items", "items" },
    { "5 Fast", "speed" }, { "6 Memory x5", "memory" }, { "7 No weight", "carry" }, { "8 Loot", "loot" }, { "+ Fly", "fly" },
    { "9 +10000" }, { "0 All off" }, { "/ Mark" }, { ". Back" }, { "* Hide" },
}
local function Color(r, g, b) return { SpecifiedColor = { R = r, G = g, B = b, A = 1.0 }, ColorUseRule = 0 } end
local ON, OFF, PLAIN = Color(0.45, 1.0, 0.4), Color(0.55, 0.55, 0.55), Color(0.95, 0.9, 0.8)

local barWidget, barTexts, barShown = nil, {}, {}
local barFailures = 0 -- a game update may break the widgets: give up instead of trying forever
local barHidden = io.open(DIR .. "bar.txt", "r")
if barHidden then
    local text = barHidden:read("a")
    barHidden:close()
    barHidden = text:match("hidden") ~= nil
else
    barHidden = false
end

local function New(class, owner, name)
    local object = StaticConstructObject(StaticFindObject(class), owner, FName(name))
    assert(valid(object), "could not create " .. class)
    return object
end

local function BuildBar()
    local instance = FindFirstOf("GameInstance")
    assert(valid(instance), "no game instance")
    local widget = New("/Script/UMG.UserWidget", instance, "GoeCheatBar")
    widget.WidgetTree = New("/Script/UMG.WidgetTree", widget, "GoeCheatBarTree")
    local canvas = New("/Script/UMG.CanvasPanel", widget.WidgetTree, "GoeCheatBarCanvas")
    widget.WidgetTree.RootWidget = canvas
    local border = New("/Script/UMG.Border", widget.WidgetTree, "GoeCheatBarBack")
    border:SetBrushColor({ R = 0.0, G = 0.0, B = 0.0, A = 0.55 })
    border:SetPadding({ Left = 10.0, Top = 2.0, Right = 10.0, Bottom = 2.0 })
    local slot = canvas:AddChildToCanvas(border)
    slot:SetAnchors({ Minimum = { X = 0.0, Y = 0.0 }, Maximum = { X = 1.0, Y = 0.0 } })
    slot:SetOffsets({ Left = 0.0, Top = 0.0, Right = 0.0, Bottom = 22.0 })
    local row = New("/Script/UMG.HorizontalBox", widget.WidgetTree, "GoeCheatBarRow")
    border:SetContent(row)
    barTexts, barShown = {}, {}
    for i = 1, #BAR do
        local text = New("/Script/UMG.TextBlock", widget.WidgetTree, "GoeCheatBarText" .. i)
        local font = text.Font
        font.Size = 11
        text:SetFont(font)
        row:AddChildToHorizontalBox(text)
        barTexts[i] = text
    end
    widget:AddToViewport(999)
    return widget
end

-- shown only while a hero is in the world; a level change drops it, so it is built again
local function UpdateBar()
    if barFailures >= 3 then return end
    local ok, err = pcall(function()
        local there = valid(barWidget) and barWidget:IsInViewport()
        if barHidden or not CurrentHero() then
            if there then barWidget:SetVisibility(1) end -- collapsed
            return
        end
        if not there then barWidget = BuildBar() end
        barWidget:SetVisibility(3) -- visible, but mouse clicks pass through
        for i, entry in ipairs(BAR) do
            local label, key = entry[1], entry[2]
            local text = key and (label .. (on[key] and " ON" or " off")) or label
            if barShown[i] ~= text then
                barTexts[i]:SetText(FText(text .. "    "))
                barTexts[i]:SetColorAndOpacity((not key and PLAIN) or (on[key] and ON) or OFF)
                barShown[i] = text
            end
        end
    end)
    if not ok then
        barWidget = nil
        barFailures = barFailures + 1
        print("[GoeCheats] top bar: " .. tostring(err) .. "\n")
    end
end

local function ToggleBar()
    barHidden = not barHidden
    local f = io.open(DIR .. "bar.txt", "w")
    if f then
        f:write(barHidden and "hidden" or "shown")
        f:close()
    end
    say(barHidden and "top bar hidden" or "top bar shown")
    UpdateBar()
end

-- Flying: the hero's movement is set to UE's flying mode. Space goes up and C goes down.
-- Switching it off lowers the hero to the ground first, so there is no fall.
local WALKING, FALLING, FLYING = 1, 3, 5
local flyer        -- the hero that was put into flying mode
local landingSteps -- frames spent lowering it

local function Held(hero, key)
    local ok, down = pcall(function() return hero.Controller:IsInputKeyDown({ KeyName = FName(key) }) end)
    return ok and down == true
end

-- returns how far the hero really moved; walls and floors stop it
local function Lift(hero, amount)
    local before = hero:K2_GetActorLocation().Z
    hero:K2_AddActorWorldOffset({ X = 0.0, Y = 0.0, Z = amount }, true, {}, false)
    return math.abs(hero:K2_GetActorLocation().Z - before)
end

local function Fly()
    if not on.fly and not flyer then return end
    local hero = CurrentHero()
    if not hero then flyer, landingSteps = nil, nil return end
    local movement = hero.CharacterMovement
    if not valid(movement) then return end
    if on.fly then
        flyer, landingSteps = hero:GetFullName(), nil
        if movement.MovementMode ~= FLYING then movement:SetMovementMode(FLYING, 0) end
        movement.MaxFlySpeed = 1000.0
        movement.BrakingDecelerationFlying = 4000.0 -- stop when the stick is released
        if Held(hero, "SpaceBar") then Lift(hero, 12.0) end
        if Held(hero, "C") then Lift(hero, -12.0) end
    elseif flyer ~= hero:GetFullName() then
        flyer, landingSteps = nil, nil -- another hero: that one never flew
    else
        landingSteps = (landingSteps or 0) + 1
        if movement.MovementMode ~= FLYING then movement:SetMovementMode(FLYING, 0) end
        if Lift(hero, -15.0) < 1.0 then
            movement:SetMovementMode(WALKING, 0)
            flyer, landingSteps = nil, nil
        elseif landingSteps > 1800 then -- about 30 s with no ground below
            movement:SetMovementMode(FALLING, 0)
            flyer, landingSteps = nil, nil
        end
    end
end

local tickCount = 0
local function Tick()
    tickCount = tickCount + 1
    local hero = CurrentHero()
    if not hero then highest = {} return end -- menus and loading screens
    local set = hero.AttributeSetHero
    if on.god then
        Fill(set, "Health", "MaxHealth")
        Fill(set, "Poise", "MaxPoise")
        for _, name in ipairs(STATUS_ATTRIBUTES) do
            if set[name].CurrentValue > 0 then Set(set, name, 0) end
        end
    end
    if on.stamina then Fill(set, "Stamina", "MaxStamina") end
    if on.powder then Fill(set, "Powder", "MaxPowder") end
    ApplyBoosts(set)
    ApplySpeed(hero)
    if tickCount % 5 == 0 then ApplyItems(hero) end -- walks the whole inventory
end

local function Switch(key, value)
    for _, name in ipairs(SWITCHES) do
        if name == key then
            on[key] = value or nil
            say(key .. (value and " on" or " off"))
        end
    end
end

local windowJob -- a window repair asked by the toolkit, run over a few ticks

local function Run(command, arg)
    if command == "set" then
        local key, value = arg:match("^(%a+)=(%d)$")
        if key then Switch(key, value == "1") end
    elseif command == "off" then
        for _, name in ipairs(SWITCHES) do on[name] = nil end
        say("everything off")
    elseif command == "mark" or command == "back" then
        local hero = CurrentHero()
        if hero then (command == "mark" and Mark or Back)(hero) end
    elseif command == "window" then
        windowJob = { method = arg, step = 0 }
    elseif command == "bar" then
        ToggleBar()
    elseif command == "heal" then
        local hero = CurrentHero()
        if hero then Heal(hero) say("healed") end
    elseif command == "memory" then
        local save, amount = WorldSave(), math.tointeger(tonumber(arg))
        if save and amount then
            save.MemoryAmount = math.max(0, math.min(9999999, save.MemoryAmount + amount))
            say("Memory is now " .. save.MemoryAmount)
        end
    end
end

local lastSeq = os.time() * 1000 -- older commands are never run
local function ReadCommands()
    local f = io.open(DIR .. "commands.txt", "r")
    if not f then return end
    for line in f:lines() do
        local seq, command, arg = line:match("^(%d+)\t(%a+)\t?(.*)$")
        seq = tonumber(seq)
        if seq and seq > lastSeq then
            lastSeq = seq
            local ok, err = pcall(Run, command, arg)
            if not ok then say("error: " .. tostring(err)) end
        end
    end
    f:close()
end

-- Graphics options, kept in step between the toolkit and the game's menu.
--   graphics.txt  name=value the player keeps. The toolkit writes it; the script changes it when
--                 the player changes a kept option in the game's own menu.
--   game.txt      name=value the game has now, for the toolkit's page.
-- The game keeps its own values in its settings object (an Unreal GameUserSettings), so they are
-- read and set there. It also puts some back by itself, so outside its menu the kept values win.
-- The window (mode and size) is the exception: it is set when the game starts, when a level loads
-- and when the toolkit saves, so that Ctrl+Enter keeps working in between.
local QUALITY = {
    ["sg.ViewDistanceQuality"] = "ViewDistanceQuality", ["sg.AntiAliasingQuality"] = "AntiAliasingQuality",
    ["sg.ShadowQuality"] = "ShadowQuality", ["sg.GlobalIlluminationQuality"] = "GlobalIlluminationQuality",
    ["sg.ReflectionQuality"] = "ReflectionQuality", ["sg.PostProcessQuality"] = "PostProcessingQuality",
    ["sg.TextureQuality"] = "TextureQuality", ["sg.EffectsQuality"] = "VisualEffectQuality",
    ["sg.FoliageQuality"] = "FoliageQuality", ["sg.ShadingQuality"] = "ShadingQuality",
}
local CAMERA = {
    "DG.Setting.Camera.FieldOfView", "DG.Setting.Camera.Bloom", "DG.Setting.Camera.LensFlare",
    "DG.Setting.Camera.DepthOfField",
}
-- the order matters: the window mode goes before the size
local NAMES = { "screen.mode", "screen.size", "t.MaxFPS", "r.VSync", "DG.Setting.NVidia.DLSSMode",
                "DG.Setting.NVidia.ReflexModes", "sg.ResolutionQuality" }
for name in pairs(QUALITY) do NAMES[#NAMES + 1] = name end
for _, name in ipairs(CAMERA) do NAMES[#NAMES + 1] = name end

local wanted, wantedText, graphicsWorld = {}, "", nil
local graphicsFailed, graphicsErrors, menuSeen, gameText = "", 0, nil, nil

-- only reported in game.txt: what their values mean is not known yet
local PROBE = {
    "DG.Setting.Graphics.Upscaling", "DG.Setting.Graphics.AntiAliasing", "DG.Setting.Graphics.Gamma",
    "DG.Setting.Gameplay.Weapon.Offset",
}

local function int(v) return math.tointeger(math.floor(tonumber(v) + 0.5)) end

local function Console()
    return StaticFindObject("/Script/Engine.Default__KismetSystemLibrary")
end

-- name -> the value the game has now, as text
local function ReadValue(settings, name)
    if QUALITY[name] then return tostring(int(settings["Get" .. QUALITY[name]](settings))) end
    if name == "screen.mode" then return tostring(int(settings:GetFullscreenMode())) end
    if name == "screen.size" then
        local size = settings:GetScreenResolution()
        return int(size.X) .. "x" .. int(size.Y)
    end
    if name == "t.MaxFPS" then return tostring(int(settings:GetFrameRateLimit())) end
    if name == "r.VSync" then return settings:IsVSyncEnabled() and "1" or "0" end
    if name == "DG.Setting.NVidia.DLSSMode" then return tostring(int(settings:GetDLSSMode())) end
    return tostring(int(Console():GetConsoleVariableFloatValue(name)))
end

-- returns which kind of apply the settings object needs afterwards
local function SetValue(settings, controller, name, value)
    if QUALITY[name] then
        settings["Set" .. QUALITY[name]](settings, int(value))
        return "other"
    elseif name == "screen.mode" then -- 1 borderless, 2 windowed
        settings:SetFullscreenMode(int(value))
        if value == "1" then -- borderless is always the desktop's size
            local desktop = settings:GetDesktopResolution()
            settings:SetScreenResolution({ X = desktop.X, Y = desktop.Y })
        end
        return "screen"
    elseif name == "screen.size" then
        local w, h = value:match("^(%d+)x(%d+)$")
        settings:SetScreenResolution({ X = int(w), Y = int(h) })
        return "screen"
    elseif name == "t.MaxFPS" then
        settings:SetFrameRateLimit(tonumber(value) + 0.0)
        return "other"
    elseif name == "r.VSync" then
        settings:SetVSyncEnabled(value == "1")
        return "other"
    elseif name == "sg.ResolutionQuality" then -- the menu's screen percentage
        settings:SetResolutionScaleValueEx(tonumber(value) + 0.0)
        return "other"
    elseif name == "DG.Setting.NVidia.DLSSMode" then
        settings:SetDLSSMode(int(value))
        return "nvidia"
    end
    -- the game's own setter leaves its menu able to change the value; a console command does not
    local utils = StaticFindObject("/Script/DG.Default__DG_AutoSettings_ConsoleUtils")
    pcall(function() utils:DG_SetFloatCVar(FName(name), tonumber(value) + 0.0) end)
    if ReadValue(settings, name) ~= value then
        Console():ExecuteConsoleCommand(controller, name .. " " .. value, controller)
    end
end

local function ReadFile(name)
    local f = io.open(DIR .. name, "r")
    if not f then return "" end
    local text = f:read("a")
    f:close()
    return text
end

local function WriteFile(name, text)
    local f = io.open(DIR .. name, "w")
    if not f then return end
    f:write(text)
    f:close()
end

-- true when the toolkit has saved something new
local function ReadGraphics()
    local text = ReadFile("graphics.txt")
    if text == wantedText then return false end
    wanted, wantedText = {}, text
    for line in text:gmatch("[^\r\n]+") do
        local name, value = line:match("^([%a%._]+)=([%w]+)$")
        if name then wanted[name] = value end
    end
    return true
end

local function MenuOpen()
    for _, class in ipairs({ "WBP_SettingsScreen_C", "WBP_Settings3-1_C" }) do
        for _, widget in ipairs(FindAllOf(class) or {}) do
            local ok, active = pcall(function() return widget:IsActivated() end)
            if ok and active then return true end
        end
    end
    return false
end

local function ApplyGraphics()
    local saved = ReadGraphics()
    local controller
    for _, pc in ipairs(FindAllOf("PlayerController") or {}) do
        if pc:IsValid() and pc:IsLocalController() then controller = pc break end
    end
    local settings = FindFirstOf("DG_SettingsLocal")
    if not controller or not valid(settings) then return end
    if MenuOpen() then menuSeen = os.time() end
    local inMenu = menuSeen ~= nil and os.time() - menuSeen <= 3 -- and just after closing it
    local world = controller:GetWorld():GetFullName()
    local newWorld = world ~= graphicsWorld
    graphicsWorld = world

    local failed, apply, lines, adopted = {}, {}, {}, false
    for _, name in ipairs(NAMES) do
        local want = wanted[name]
        -- borderless has no size of its own, and the game locks that list too
        local locked = name == "screen.size" and settings:GetFullscreenMode() == 1
        if want and not locked then
            if inMenu and not saved then -- the player is choosing in the game: follow
                local now = ReadValue(settings, name)
                -- a size or mode the menu only previews (not applied) is not the player's choice yet
                local preview = (name == "screen.size" and settings:IsScreenResolutionDirty())
                    or (name == "screen.mode" and settings:IsFullscreenModeDirty())
                if now ~= want and not preview then wanted[name], adopted = now, true end
            elseif saved or newWorld
                or (name ~= "screen.mode" and name ~= "screen.size" and ReadValue(settings, name) ~= want) then
                local kind = SetValue(settings, controller, name, want)
                if kind then apply[kind] = true end
                if ReadValue(settings, name) ~= want then failed[#failed + 1] = name end
            end
        end
        lines[#lines + 1] = name .. "=" .. ReadValue(settings, name)
    end
    if apply.screen then
        settings:ApplyResolutionSettings(false)
        settings:ConfirmVideoMode()
    end
    if apply.other then settings:ApplyNonResolutionSettings() end
    if apply.nvidia then settings:ApplyNvidiaSettings() end
    if next(apply) then settings:SaveSettings() end -- so the game's own menu shows the same
    graphicsFailed = table.concat(failed, ",")

    if adopted then
        local out = {}
        for _, name in ipairs(NAMES) do
            if wanted[name] then out[#out + 1] = name .. "=" .. wanted[name] .. "\n" end
        end
        wantedText = table.concat(out)
        WriteFile("graphics.txt", wantedText)
    end
    for _, name in ipairs(PROBE) do
        lines[#lines + 1] = name .. "=" .. tostring(Console():GetConsoleVariableFloatValue(name))
    end
    local text = table.concat(lines, "\n") .. "\n"
    if text ~= gameText then
        WriteFile("game.txt", text)
        gameText = text
    end
end

local function Graphics()
    if graphicsErrors >= 3 then return end
    local ok, err = pcall(ApplyGraphics)
    if not ok then
        graphicsErrors = graphicsErrors + 1
        graphicsFailed = "error"
        print("[GoeCheats] graphics: " .. tostring(err) .. "\n")
    end
end

-- Repairs for a picture that stays small in a corner of the monitor. Which one helps depends on
-- the PC, so the toolkit offers each as a button. The report is shown on the toolkit's page.
local function Window()
    if not windowJob then return end
    local job = windowJob
    job.step = job.step + 1
    local settings = FindFirstOf("DG_SettingsLocal")
    local controller
    for _, pc in ipairs(FindAllOf("PlayerController") or {}) do
        if pc:IsValid() and pc:IsLocalController() then controller = pc break end
    end
    if not controller or not valid(settings) then windowJob = nil return end
    local desktop = settings:GetDesktopResolution()
    local W, H = int(desktop.X), int(desktop.Y)
    local function apply(mode, w, h)
        settings:SetFullscreenMode(mode)
        settings:SetScreenResolution({ X = w, Y = h })
        settings:ApplyResolutionSettings(false)
        settings:ConfirmVideoMode()
        settings:SaveSettings()
    end
    local function console(text) Console():ExecuteConsoleCommand(controller, "r.SetRes " .. text, controller) end
    if job.step == 1 then
        wanted["screen.mode"], wanted["screen.size"] = nil, nil
        if job.method == "fill" then apply(1, W, H)
        elseif job.method == "toggle" then apply(2, 1280, 720)
        elseif job.method == "console" then console(W .. "x" .. H .. "wf")
        elseif job.method == "full1080" then apply(0, 1920, 1080) console("1920x1080f")
        elseif job.method == "fullnative" then apply(0, W, H) console(W .. "x" .. H .. "f")
        else windowJob = nil end
    elseif job.step == 2 and job.method == "toggle" then -- a second later
        apply(1, W, H)
    elseif job.step >= 3 then
        local size = settings:GetScreenResolution()
        say(("window: mode %d, %dx%d, monitor %dx%d"):format(int(settings:GetFullscreenMode()),
            int(size.X), int(size.Y), W, H))
        windowJob = nil
    end
end

-- The turtle of the W7m Winchester's Spiritual Guidance: its wings are loud. sound.txt has
-- turtle=0..100, set on every sound the turtle itself plays.
local turtleLowered, turtleErrors = false, 0

local function TurtleVolume()
    if turtleErrors >= 3 then return end
    local volume = tonumber(ReadFile("sound.txt"):match("turtle=(%d+)")) or 100
    if volume >= 100 and not turtleLowered then return end
    local ok, err = pcall(function()
        local class = StaticFindObject("/Script/AkAudio.AkComponent")
        for _, turtle in ipairs(FindAllOf("BP_W7_SpiritualGuidence_Actor_C") or {}) do
            if turtle:IsValid() then
                local function set(c)
                    if valid(c) then c:SetOutputBusVolume(math.min(volume, 100) / 100) end
                end
                set(turtle.DG_Ak)
                -- sounds started by its animation have a component of their own
                local all = turtle:K2_GetComponentsByClass(class)
                for i = 1, #all do
                    local c = all[i]
                    set(type(c.get) == "function" and c:get() or c)
                end
            end
        end
    end)
    turtleLowered = volume < 100
    if not ok then
        turtleErrors = turtleErrors + 1
        print("[GoeCheats] turtle volume: " .. tostring(err) .. "\n")
    end
end

local function WriteStatus()
    local hero, save = CurrentHero(), WorldSave()
    local list = {}
    for _, name in ipairs(SWITCHES) do
        if on[name] then list[#list + 1] = name end
    end
    local f = io.open(DIR .. "status.txt", "w")
    if not f then return end
    f:write("time=", os.time(), "\nversion=", VERSION, "\nhero=", hero and 1 or 0,
            "\nmemory=", save and save.MemoryAmount or "", "\non=", table.concat(list, ","),
            "\nmessage=", lastMessage, "\ngraphics=", graphicsFailed, "\n")
    f:close()
end

-- commands left over from an earlier game session must not run again
local leftover = io.open(DIR .. "commands.txt", "w")
if leftover then leftover:close() end

-- Everything runs on the game thread. LoopAsync runs Lua on a second thread and crashed the game.
local count, failed = 0, nil
LoopInGameThreadWithDelay(100, function()
    count = count + 1
    local ok, err = pcall(function()
        Tick()
        if count % 3 == 0 then ReadCommands() UpdateBar() end
        if count % 5 == 0 then TurtleVolume() end
        if count % 10 == 0 then Window() end
        if count % 10 == 0 then Graphics() end
        if count % 10 == 0 then WriteStatus() end
    end)
    if not ok and err ~= failed then
        failed = err
        say("error: " .. tostring(err))
    end
end)

-- every frame, so going up and down is smooth; does nothing while nobody flies
local flyFailed
LoopInGameThreadWithDelay(16, function()
    local ok, err = pcall(Fly)
    if not ok and err ~= flyFailed then
        flyFailed = err
        say("flying error: " .. tostring(err))
    end
end)

local KEYS = {
    NUM_ONE = "god", NUM_TWO = "stamina", NUM_THREE = "powder", NUM_FOUR = "items",
    NUM_FIVE = "speed", NUM_SIX = "memory", NUM_SEVEN = "carry", NUM_EIGHT = "loot", ADD = "fly",
}
local pressed = {}
for keyName, switch in pairs(KEYS) do
    RegisterKeyBind(Key[keyName], function()
        ExecuteInGameThread(function()
            -- a quick second press would undo the first one before anything is seen
            local now = os.clock()
            if now - (pressed[switch] or -1) < 0.5 then return end
            pressed[switch] = now
            Switch(switch, not on[switch])
            WriteStatus()
        end)
    end)
end
RegisterKeyBind(Key.MULTIPLY, function()
    ExecuteInGameThread(function() Run("bar", "") WriteStatus() end)
end)
RegisterKeyBind(Key.DIVIDE, function()
    ExecuteInGameThread(function() Run("mark", "") WriteStatus() end)
end)
RegisterKeyBind(Key.DECIMAL, function()
    ExecuteInGameThread(function() Run("back", "") WriteStatus() end)
end)
RegisterKeyBind(Key.NUM_NINE, function()
    ExecuteInGameThread(function() Run("memory", "10000") end)
end)
RegisterKeyBind(Key.NUM_ZERO, function()
    ExecuteInGameThread(function() Run("off", "") WriteStatus() end)
end)

say("loaded, version " .. VERSION)
