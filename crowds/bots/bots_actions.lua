-----------------------------------
-- FFXI Offline: bot players - NPC Tool & Action Runner (world_chronicle.py bridge).
--
-- Reads tab-separated lines appended by world_chronicle.py to:
--   modules/custom/lua/bots_actions_out.txt
-- Format:
--   ACTION <TAB> <bot_name> <TAB> <action> <TAB> <arg> <TAB> <by_player>
--
-- Supported actions:
--   powerlevel_heal  follow <by_player> outside their party and cast Cure/Regen/Protect/Shell/Haste
--   emergency_raise  move to dead <by_player> and cast Raise/Raise II/Raise III
--   teleport_taxi    cast Teleport-Holla/Dem/Mea/Yhoat/Altep/Vahzl or Warp II
--   follow / stay    follow or stop following <by_player>
--   get_signet       apply Signet to the bot
--   craft_commission / trade_item / visit_ah / go_hunt / go_quest
-----------------------------------
local A = {}

local ACTIONS_FILE = 'modules/custom/lua/bots_actions_out.txt'
local offset = nil
local plState = {}     -- [botName] = { target = playerName, lastCast = 0 }
local followState = {} -- [botName] = playerName

local CURE_SPELLS = {
    { id = 4, name = 'Cure IV', mp = 88, minLvl = 41 },
    { id = 3, name = 'Cure III', mp = 46, minLvl = 21 },
    { id = 2, name = 'Cure II', mp = 24, minLvl = 11 },
    { id = 1, name = 'Cure', mp = 8, minLvl = 1 },
}

local RAISE_SPELLS = {
    { id = 140, name = 'Raise III', mp = 150, minLvl = 70 },
    { id = 139, name = 'Raise II', mp = 150, minLvl = 56 },
    { id = 12, name = 'Raise', mp = 150, minLvl = 25 },
}

local TELEPORT_IDS = {
    ['Teleport-Holla'] = 122,
    ['Teleport-Dem']   = 123,
    ['Teleport-Mea']   = 124,
    ['Teleport-Yhoat'] = 126,
    ['Teleport-Altep'] = 127,
    ['Teleport-Vahzl'] = 125,
    ['Warp II']        = 262,
}

local function findPlayer(name)
    if not name or name == '' then return nil end
    if type(GetPlayerByName) == 'function' then
        local ok, p = pcall(GetPlayerByName, name)
        if ok and p then return p end
    end
    return nil
end

local function bestSpell(bot, list)
    local lvl = bot:getMainLvl()
    local mp = bot:getMP()
    for _, sp in ipairs(list) do
        if lvl >= sp.minLvl and mp >= sp.mp then
            if type(bot.hasSpell) ~= 'function' or bot:hasSpell(sp.id) then
                return sp.id
            end
        end
    end
    return nil
end

local function moveNear(bot, target)
    if not bot or not target then return end
    if bot:getZoneID() ~= target:getZoneID() then return end
    local pos = target:getPos()
    if pos and type(bot.pathTo) == 'function' then
        pcall(bot.pathTo, bot, pos.x + 1.5, pos.y, pos.z + 1.5)
    end
end

local function tryCast(bot, spellId, target)
    if not bot or not spellId or not target then return false end
    if type(bot.castSpell) == 'function' then
        local ok = pcall(bot.castSpell, bot, spellId, target)
        return ok
    end
    return false
end

local function handleAction(botName, action, arg, byPlayer)
    local bot = findPlayer(botName)
    if not bot then return end
    local player = findPlayer(byPlayer)

    if action == 'powerlevel_heal' and player then
        plState[botName] = { target = byPlayer, lastCast = 0 }
        followState[botName] = byPlayer
        moveNear(bot, player)
    elseif action == 'emergency_raise' and player then
        moveNear(bot, player)
        if player:isDead() then
            local sid = bestSpell(bot, RAISE_SPELLS)
            if sid then tryCast(bot, sid, player) end
        end
    elseif action == 'teleport_taxi' and player then
        local sid = TELEPORT_IDS[arg]
        if sid then
            tryCast(bot, sid, arg == 'Warp II' and player or bot)
        end
    elseif action == 'follow' and player then
        followState[botName] = byPlayer
        moveNear(bot, player)
    elseif action == 'stay' then
        followState[botName] = nil
        plState[botName] = nil
    elseif action == 'get_signet' then
        if xi and xi.effect and xi.effect.SIGNET and not bot:hasStatusEffect(xi.effect.SIGNET) then
            pcall(bot.addStatusEffect, bot, xi.effect.SIGNET, 0, 0, 18000)
        end
    end
end

local function pollFile()
    local f = io.open(ACTIONS_FILE, 'rb')
    if not f then return end
    local size = f:seek('end') or 0
    if offset == nil then
        offset = size
        f:close()
        return
    end
    if size < offset then
        offset = 0
    end
    if size == offset then
        f:close()
        return
    end
    f:seek('set', offset)
    local chunk = f:read('*a') or ''
    offset = f:seek('cur') or size
    f:close()
    for line in chunk:gmatch('[^\r\n]+') do
        local kind, botName, action, arg, byPlayer = line:match('^([^\t]+)\t([^\t]+)\t([^\t]+)\t([^\t]*)\t(.*)$')
        if kind == 'ACTION' and botName and action then
            pcall(handleAction, botName, action, arg or '', byPlayer or '')
        end
    end
end

local function tickPowerlevel()
    local t = os.time()
    for botName, st in pairs(plState) do
        local bot = findPlayer(botName)
        local player = findPlayer(st.target)
        if not bot or not player or bot:isDead() then
            plState[botName] = nil
        elseif bot:getZoneID() == player:getZoneID() then
            moveNear(bot, player)
            if t - (st.lastCast or 0) >= 4 then
                if player:isDead() then
                    local rid = bestSpell(bot, RAISE_SPELLS)
                    if rid and tryCast(bot, rid, player) then
                        st.lastCast = t
                    end
                elseif player:getHPP() < 75 then
                    local cid = bestSpell(bot, CURE_SPELLS)
                    if cid and tryCast(bot, cid, player) then
                        st.lastCast = t
                    end
                elseif xi and xi.effect and xi.effect.PROTECT and not player:hasStatusEffect(xi.effect.PROTECT) then
                    if tryCast(bot, 43, player) then
                        st.lastCast = t
                    end
                end
            end
        end
    end
end

local function tickFollow()
    for botName, targetName in pairs(followState) do
        if not plState[botName] then
            local bot = findPlayer(botName)
            local player = findPlayer(targetName)
            if not bot or not player then
                followState[botName] = nil
            else
                moveNear(bot, player)
            end
        end
    end
end

function A.tick()
    pcall(pollFile)
    pcall(tickPowerlevel)
    pcall(tickFollow)
end

return A
