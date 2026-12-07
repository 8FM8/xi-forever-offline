-- Stand-in checks for bots_gear.lua GR.fillEmpty: a piece from the bag is only tried in the slots the gear index puts it
-- (2026-12-06: every piece used to be tried in every empty slot, one server warning per refusal).
-- Run: texlua test_gear_fill.lua <folder with bots_gear.lua>
local DIR = (arg and arg[1]) or '.'
local passes, failures = 0, 0
local function check(name, cond, detail)
    if cond then
        passes = passes + 1
        print('ok   ' .. name)
    else
        failures = failures + 1
        print('FAIL ' .. name .. (detail ~= nil and ('  (' .. tostring(detail) .. ')') or ''))
    end
end

xi = { itemType = { ARMOR = 0x08, WEAPON = 0x10 } }
-- the index: { level, slot mask, ... }; 900 a body piece (slot 5), 901 a ring (slots 13, 14), 902 unknown to it
package.preload['modules/custom/lua/bots_gear_index'] = function()
    return { [900] = { 1, 2 ^ 5 }, [901] = { 1, 2 ^ 13 + 2 ^ 14 } }
end

local GR = dofile(DIR .. '/bots_gear.lua')

local SLOT_OF = { [900] = { [5] = true }, [901] = { [13] = true, [14] = true }, [902] = { [9] = true } }
local tries = {}
local bot = { eq = {}, bag = { 900, 901, 902 } }
function bot:getName() return 'Fill' end
function bot:getMainLvl() return 10 end
function bot:getMainJob() return 1 end
function bot:getEquipID(s) return self.eq[s] or 0 end
function bot:getWeaponSkillType() return 0 end
function bot:getItems()
    local out = {}
    for _, id in ipairs(self.bag) do
        out[#out + 1] = { getID = function() return id end, getReqLvl = function() return 1 end,
                          isType = function(_, t) return t == 0x08 end }
    end
    return out
end
function bot:equipItem(id, _, slot)
    tries[#tries + 1] = id .. '@' .. slot
    local worn = false
    for _, v in pairs(self.eq) do if v == id then worn = true end end
    if SLOT_OF[id][slot] and not worn then self.eq[slot] = id end
end

GR.fillEmpty(bot)
local wrong = {}
for _, t in ipairs(tries) do
    local id, slot = t:match('(%d+)@(%d+)')
    if (id == '900' and slot ~= '5') or (id == '901' and slot ~= '13' and slot ~= '14') then wrong[#wrong + 1] = t end
end
check('the body piece goes on (slot 5)', bot.eq[5] == 900, bot.eq[5])
check('the ring goes on (slot 13)', bot.eq[13] == 901, bot.eq[13])
check('pieces the index knows are never tried in another slot', #wrong == 0, table.concat(wrong, ' '))
check('a piece the index does not know is still tried, and goes on where it fits (slot 9)', bot.eq[9] == 902, bot.eq[9])

print(string.format('\n%d passed, %d failed', passes, failures))
os.exit(failures == 0 and 0 or 1)
