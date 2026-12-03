-- Stand-in checks for spell scrolls in a bot's bag (bots_party.lua P.scrollUse / P.learnScroll, 2026-12-03):
-- a scroll of its own job's spell is learned, one a few levels ahead is kept, anything else is of no use (sold).
-- Run with LuaJIT:  luajit test_scrolls.lua <the server's modules/custom/lua folder> <scripts/globals/gambits.lua>
local DIR, GAMBITS = arg[1] or '.', arg[2]
local passes, failures = 0, 0
local function check(name, cond, detail)
    if cond then passes = passes + 1; print('ok   ' .. name)
    else failures = failures + 1; print('FAIL ' .. name .. (detail and ('  -- ' .. tostring(detail)) or '')) end
end

-- whatever else bots_party.lua reads while loading: empty tables
local function auto() return setmetatable({}, { __index = function(t, k) local v = auto(); rawset(t, k, v); return v end }) end
xi = auto()
xi.bots = {}
if GAMBITS then dofile(GAMBITS) end
local WHM, WAR, RDM, BLM = 3, 1, 5, 4
-- spell id -> { [job] = level }: Cure (1) WHM 1 / RDM 3, Cure III (3) WHM 21 / RDM 26, Cure IV (4) WHM 41 / RDM 48, Fire (144) BLM 1 / RDM 5
local LV = { [1] = { [WHM] = 1, [RDM] = 3 }, [3] = { [WHM] = 21, [RDM] = 26 }, [4] = { [WHM] = 41, [RDM] = 48 }, [144] = { [BLM] = 1, [RDM] = 5 } }
function GetSpell(id)
    if not LV[id] then return nil end
    return { getLevel = function(_, job) return LV[id][job] or 255 end }
end
local P = dofile(DIR .. '/bots_party.lua')
local SCROLL = function(spell) return 4608 + spell end

local E = {}; E.__index = E
local function bot(t) t.spells = t.spells or {}; t.inv = t.inv or {}; return setmetatable(t, E) end
function E:getMainJob() return self.job end
function E:getMainLvl() return self.lvl end
function E:getSubJob() return self.sub or 0 end
function E:getSubLvl() return self.slvl or 0 end
function E:hasSpell(id) return self.spells[id] == true end
function E:addSpell(id) self.spells[id] = true end
function E:delItem(id, n) if (self.inv[id] or 0) < (n or 1) then return false end self.inv[id] = self.inv[id] - (n or 1); return true end

check('P.scrollUse and P.learnScroll are there (and on xi.bots for bots_craft.lua)', type(P.scrollUse) == 'function' and xi.bots.scrollUse == P.scrollUse and xi.bots.learnScroll == P.learnScroll)
local whm = bot({ job = WHM, lvl = 20 })
check('a level 20 White Mage: Cure is learned', P.scrollUse(whm, SCROLL(1)) == 'learn')
check('... Cure III (level 21) is kept for later', P.scrollUse(whm, SCROLL(3)) == 'later')
check('... Cure IV (level 41) is of no use yet (sold)', P.scrollUse(whm, SCROLL(4)) == nil)
check('... Fire, a Black Mage spell, is of no use (sold)', P.scrollUse(whm, SCROLL(144)) == nil)
whm.spells[1] = true
check('... Cure it already knows is of no use (sold)', P.scrollUse(whm, SCROLL(1)) == nil)
local war = bot({ job = WAR, lvl = 30 })
check('a Warrior: Cure is of no use (sold)', P.scrollUse(war, SCROLL(1)) == nil)
local warRdm = bot({ job = WAR, lvl = 30, sub = RDM, slvl = 16 })
check('a Warrior with Red Mage 16 as sub job: Cure and Fire are learned', P.scrollUse(warRdm, SCROLL(1)) == 'learn' and P.scrollUse(warRdm, SCROLL(144)) == 'learn')
check('... Cure III (Red Mage 26) is kept for later', P.scrollUse(warRdm, SCROLL(3)) == 'later')
check('not a scroll: of no use here', P.scrollUse(whm, 4096) == nil and P.scrollUse(whm, 4608) == nil and P.scrollUse(whm, 4608 + 600) == nil)

local learner = bot({ job = WHM, lvl = 20, inv = { [SCROLL(1)] = 1, [SCROLL(3)] = 1 } })
check('learnScroll: Cure is learned and the scroll used up', P.learnScroll(learner, SCROLL(1)) == true and learner.spells[1] and learner.inv[SCROLL(1)] == 0)
check('learnScroll: Cure III (later) is not learned, the scroll stays', P.learnScroll(learner, SCROLL(3)) == false and not learner.spells[3] and learner.inv[SCROLL(3)] == 1)
local noScroll = bot({ job = WHM, lvl = 20 })
check('learnScroll: no spell when the scroll is not in its bag', P.learnScroll(noScroll, SCROLL(1)) == false and not noScroll.spells[1])
local broken = bot({ job = WHM, lvl = 20 })
broken.hasSpell = function() error('boom') end
check('a failing server call: of no use, nothing breaks', P.scrollUse(broken, SCROLL(1)) == nil)

print(string.format('\n%d passed, %d failed', passes, failures))
os.exit(failures == 0 and 0 or 1)
