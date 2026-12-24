-- Guns of Eschaton Toolkit: live cheats (UE4SS Lua mod).
-- Numpad keys in game, or the toolkit's Live cheats page through two small files:
--   commands.txt  toolkit -> game   seq <TAB> command <TAB> argument...
--   status.txt    game -> toolkit   key=value lines, rewritten every second
-- Every switch is off when the game starts. Nothing here edits save files.

local DIR = "ue4ss/Mods/GoeCheats/"
local VERSION = 5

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
            "\nmessage=", lastMessage, "\n")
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
