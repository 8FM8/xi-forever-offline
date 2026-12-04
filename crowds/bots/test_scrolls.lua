-- Stand-in checks for spell scrolls in a bot's bag (bots_party.lua P.scrollUse / P.learnScroll, 2026-12-03).
-- A bot learns its spells by itself (P.learn): all of them with "Spells from scrolls" off, those below level 18 with
-- it on. So a scroll is only worth something to it with the switch on and for a level 18+ spell of its own job:
-- learned at its level, kept when its job learns it within 10 levels; any other scroll is of no use (sold).
-- Run with LuaJIT:  luajit test_scrolls.lua <the server's modules/custom/lua folder> <scripts/globals/gambits.lua>
local DIR, GAMBITS = arg[1] or '.', arg[2]
local passes, failures = 0, 0
local function check(name, cond, detail)
    if cond then passes = passes + 1; print('ok   ' .. name)
    else failures = failures + 1; print('FAIL ' .. name .. (detail and ('  -- ' .. tostring(detail)) or '')) end
end

local NOW = 100000
os.time = function() return NOW end
local scrollsSwitch = true
function squadScrollsOn() return scrollsSwitch end -- (squad.lua: the world's "Spells from scrolls" switch)
local function setSwitch(on) scrollsSwitch = on; NOW = NOW + 61 end -- (P.scrollsOn looks again after 60 s)

-- whatever else bots_party.lua reads while loading: empty tables
local function auto() return setmetatable({}, { __index = function(t, k) local v = auto(); rawset(t, k, v); return v end }) end
xi = auto()
xi.bots = {}
if GAMBITS then dofile(GAMBITS) end
local WHM, WAR, RDM, BLM = 3, 1, 5, 4
-- spell id -> { [job] = level }: Cure (1) WHM 1, Cure III (3) WHM 21 / RDM 26, Protect II (44) WHM 25 / RDM 30,
-- Cure IV (4) WHM 41 / RDM 48, Stonega II (190) BLM 40
local LV = { [1] = { [WHM] = 1, [RDM] = 3 }, [3] = { [WHM] = 21, [RDM] = 26 }, [44] = { [WHM] = 25, [RDM] = 30 },
             [4] = { [WHM] = 41, [RDM] = 48 }, [190] = { [BLM] = 40 } }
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

-- the switch on
setSwitch(true)
local whm = bot({ job = WHM, lvl = 22 })
check('switch on, a level 22 White Mage: Cure III (21) is learned', P.scrollUse(whm, SCROLL(3)) == 'learn')
check('... Protect II (25) is kept for later', P.scrollUse(whm, SCROLL(44)) == 'later')
check('... Cure IV (41) is of no use yet (sold)', P.scrollUse(whm, SCROLL(4)) == nil)
check('... Cure (level 1, it learns it by itself) is of no use (sold)', P.scrollUse(whm, SCROLL(1)) == nil)
check('... Stonega II, a Black Mage spell, is of no use (sold)', P.scrollUse(whm, SCROLL(190)) == nil)
whm.spells[3] = true
check('... Cure III it already knows is of no use (sold)', P.scrollUse(whm, SCROLL(3)) == nil)
check('a Warrior: Cure III is of no use (sold)', P.scrollUse(bot({ job = WAR, lvl = 40 }), SCROLL(3)) == nil)
local warRdm = bot({ job = WAR, lvl = 40, sub = RDM, slvl = 20 })
check('a Warrior with Red Mage 20 as sub job: Cure III (Red Mage 26) and Protect II (30) are kept for later',
    P.scrollUse(warRdm, SCROLL(3)) == 'later' and P.scrollUse(warRdm, SCROLL(44)) == 'later')
warRdm.slvl = 26
check('... at Red Mage 26 Cure III is learned', P.scrollUse(warRdm, SCROLL(3)) == 'learn')
check('not a scroll: of no use here', P.scrollUse(whm, 4096) == nil and P.scrollUse(whm, 4608) == nil and P.scrollUse(whm, 4608 + 600) == nil)

local learner = bot({ job = WHM, lvl = 22, inv = { [SCROLL(3)] = 1, [SCROLL(44)] = 1 } })
check('learnScroll: Cure III is learned and the scroll used up', P.learnScroll(learner, SCROLL(3)) == true and learner.spells[3] and learner.inv[SCROLL(3)] == 0)
check('learnScroll: Protect II (later) is not learned, the scroll stays', P.learnScroll(learner, SCROLL(44)) == false and not learner.spells[44] and learner.inv[SCROLL(44)] == 1)
local noScroll = bot({ job = WHM, lvl = 22 })
check('learnScroll: no spell when the scroll is not in its bag', P.learnScroll(noScroll, SCROLL(3)) == false and not noScroll.spells[3])
local broken = bot({ job = WHM, lvl = 22 })
broken.hasSpell = function() error('boom') end
check('a failing server call: of no use, nothing breaks', P.scrollUse(broken, SCROLL(3)) == nil)

-- the switch off: it learns every spell by itself, so no scroll is worth keeping
setSwitch(false)
local whm2 = bot({ job = WHM, lvl = 22, inv = { [SCROLL(3)] = 1 } })
check('switch off: Cure III and Protect II are of no use to a White Mage (sold)', P.scrollUse(whm2, SCROLL(3)) == nil and P.scrollUse(whm2, SCROLL(44)) == nil)
check('switch off: learnScroll does nothing, the scroll stays (to be sold)', P.learnScroll(whm2, SCROLL(3)) == false and whm2.inv[SCROLL(3)] == 1)

print(string.format('\n%d passed, %d failed', passes, failures))
os.exit(failures == 0 and 0 or 1)
