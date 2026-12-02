-- Stand-in checks for bot players stacking their bags (bots_stack.lua).
-- Run with LuaJIT or texlua --luaonly (it needs the bit library): test_stack.lua <folder with bots_stack.lua>
-- The three "stacking is off until restart" lines are expected: those checks make it fail on purpose.
local STACK = ((arg and arg[1]) or '.') .. '/bots_stack.lua'
bit=bit or require'bit'; xi={itemState={FREE=0},itemFlag={RARE=0x8000},inv={INVENTORY=0},bots={}}
local DEL,ADD; local ISBOT=true; BotIsBot=function() return ISBOT end
local function mk(rows)
 local b={inv={},size={}}
 for i,r in ipairs(rows) do b.inv[i]={id=r[1],q=r[2],st=r.st or 0,fl=r.fl or 0,ex=r.ex or 0}; b.size[r[1]]=r[3] end
 function b:getID() return 1 end function b:getName() return'T' end
 function b:isEngaged() return self.eng end function b:isDead() return false end
 function b:getItemCount(id) local n=0 for _,v in pairs(self.inv) do if v.id==id then n=n+v.q end end return n end
 function b:getItems() local o={} for s=1,80 do local v=self.inv[s] if v then o[#o+1]={getID=function()return v.id end,getSlotID=function()return s end,getQuantity=function()return v.q end,state=function()return v.st end,getFlag=function()return v.fl end,getExDataRaw=function()return{[0]=v.ex}end} end end return o end
 function b:delItemAt(id,q,c,s) if DEL==s then return false end local v=self.inv[s]; assert(v.id==id and v.q==q and v.st==0); self.inv[s]=nil return true end
 function b:addItem(id,q) if ADD then return nil end assert(q<=self.size[id]) for s=1,80 do if not self.inv[s] then self.inv[s]={id=id,q=q,st=0,fl=0,ex=0} return{} end end end
 function b:getStorageItem(_,_,e) local x=self.gear and self.gear[e] if x then return{getLocationID=function()return 0 end,getSlotID=function()return x end} end end
 function b:n() local n=0 for _ in pairs(self.inv) do n=n+1 end return n end
 BotInventory=function() local o={} for s=1,80 do local v=b.inv[s] if v then o[#o+1]={slot=s,id=v.id,qty=v.q,stack=b.size[v.id]} end end return o end
 return b end
local function S() return dofile(STACK) end
local P=print print=function(...) local m=tostring((...)) if not m:find('contents checked') then P(...) else SAMPLE=SAMPLE or m end end local out={} local function ok(n,c) out[#out+1]=(c and'ok ' or'FAIL ')..n end
DEL=nil;ADD=nil
local r={} for i=1,30 do r[i]={10,1,12} end local b=mk(r) local f=S().stack(b) ok('30 singles -> 3',f==27 and b:n()==3 and b:getItemCount(10)==30)
r={} for i=1,80 do r[i]={10,1,12} end b=mk(r) S().stack(b) ok('full bag',b:n()==7 and b:getItemCount(10)==80)
for _,k in ipairs{'worn','bazaar','transaction'} do local st=({worn=1,bazaar=2,transaction=4})[k] b=mk{{10,1,12,st=st},{10,1,12},{10,2,12}} ok(k..' untouched',S().stack(b)==1 and b.inv[1].st==st and b:getItemCount(10)==4) end
b=mk{{10,1,12,ex=5},{10,1,12}} ok('signed untouched',S().stack(b)==0 and b:n()==2)
b=mk{{10,1,12,fl=0x8000},{10,1,12,fl=0x8000}} ok('rare untouched',S().stack(b)==0)
b=mk{{10,1,1},{10,1,1}} ok('unstackable',S().stack(b)==0)
b=mk{{10,11,12},{10,11,12}} ok('no gain no churn',S().stack(b)==0)
DEL=2 b=mk{{10,1,12},{10,2,12},{10,3,12}} S().stack(b) ok('failed delete loses nothing',b:getItemCount(10)==6) DEL=nil
ADD=true b=mk{{10,1,12},{10,1,12},{11,1,12},{11,1,12}} local s=S() s.stack(b) ok('failed add switches off after one item',b:getItemCount(10)+b:getItemCount(11)==2 and s.stack(b)==0) ADD=nil
local T=1000 os.time=function()return T end b=mk{{10,1,12},{10,1,12}} s=S() s.check(b) T=2000 b.eng=true ok('not in a fight',s.check(b)==0) b.eng=false ok('after fight',s.check(b)==1)
b=mk{{10,1,12},{10,1,12}} ok('throttled',s.check(b)==0)
math.randomseed(1) local good=true for i=1,20000 do local r,c={}, {} for j=1,math.random(80) do local id=math.random(6) r[j]={id,math.random(12),12,st=math.random()<.1 and 1 or 0} end b=mk(r) for id=1,6 do c[id]=b:getItemCount(id) end local n=b:n() local m,f=S(),0 for k=1,10 do f=f+m.stack(b) end for id=1,6 do good=good and c[id]==b:getItemCount(id) end good=good and n-b:n()==f end ok('20000 random bags conserve items',good)


b=mk{{10,1,12},{10,1,12},{10,1,12}} b.gear={[3]=2} S().stack(b) ok('slot gear points at is untouched even if FREE',b.inv[2] and b.inv[2].q==1 and b:getItemCount(10)==3)
b=mk{{10,1,12},{10,1,12},{11,5,12}} local oa=b.addItem b.addItem=function(self,id,q) self.inv[70]={id=99,q=1,st=0,fl=0,ex=0} self.size[99]=1 return oa(self,id,q) end s=S() s.stack(b) ok('a surprise extra item is caught', (function() b.inv[71]={id=10,q=1,st=0,fl=0,ex=0} b.inv[72]={id=10,q=1,st=0,fl=0,ex=0} return s.stack(b)==0 end)())
b=mk{{10,1,12},{10,1,12}} oa=b.addItem b.addItem=function(self,id,q) return oa(self,id,q+1) end s=S() s.stack(b) local n1=b:getItemCount(10) b.inv[9]={id=10,q=1,st=0,fl=0,ex=0} ok('a simulated duplicate is caught and stops it',n1==3 and s.stack(b)==0 and b:n()==2)
b=mk{{10,1,12},{10,2,12},{11,12,12},{12,1,1}} s=S() s.stack(b) local sn={} for k,v in pairs(b.inv) do sn[k]=v end for i=1,20 do s.stack(b) end local st=true for k,v in pairs(sn) do st=st and b.inv[k]==v end ok('sorting again changes nothing',st and b:n()==3)
ISBOT=false b=mk{{10,1,12},{10,1,12}} ok('real player bag untouched',S().stack(b)==0 and b:n()==2)
local oldf=BotIsBot BotIsBot=nil ok('no bot check available: does nothing',S().stack(b)==0) BotIsBot=oldf ISBOT=true
b=mk{} local inv=b.inv for i=1,30 do inv[i]={id=10,q=1,st=0,fl=0,ex=0} inv[30+i]={id=11,q=1,st=0,fl=0,ex=0} end b.size={[10]=12,[11]=12}
s=S() ok('work capped, rest next time',s.stack(b)==27 and s.stack(b)==27 and b:n()==6)
do local oldprint=print print=function() end
 local m=S() local looks,last,lo,hi,peak,cur={}, {},1e9,0,0,0
 local e={getStorageItem=function()end,getName=function()return'' end,isEngaged=function() return false end,isDead=function()return false end}
 local N,cid=2000,0 e.getID=function() return cid end e.getItems=function()return{} end
 BotInventory=function() return{} end e.getItems=function() local id=cid cur=cur+1 looks[id]=(looks[id] or 0)+1 if last[id] then local d=T-last[id] lo=math.min(lo,d) hi=math.max(hi,d) end last[id]=T return{} end
 for sec=1,3600 do T=100000+sec cur=0 for i=1,N do cid=i m.check(e) end peak=math.max(peak,cur) end
 local mn=1e9 for i=1,N do mn=math.min(mn,looks[i] or 0) end
 ok(string.format('2000 bots, 1 hour: gap %d-%d s, peak %d per second, every bot at least %d looks',lo,hi,peak,mn),lo>=300 and peak<=5 and mn>=4) print=oldprint end
 

-----------------------------------
-- (2026-12-01) more inventory safety checks
-----------------------------------
local function snapshot(bag)
    local o = {}
    for slot, v in pairs(bag.inv) do o[slot] = { id = v.id, q = v.q } end
    return o
end

local function sameAt(bag, snap, slots)
    for _, slot in ipairs(slots) do
        local v, w = bag.inv[slot], snap[slot]
        if not v or not w or v.id ~= w.id or v.q ~= w.q then return false end
    end
    return true
end

-- only the loose stacks of the same item move: every other item keeps its place and amount
b = mk{ {10, 1, 12}, {20, 12, 12}, {10, 1, 12}, {30, 1, 1}, {10, 1, 12}, {40, 5, 12} }
local snap = snapshot(b)
S().stack(b)
ok('other items keep their place and amount', sameAt(b, snap, { 2, 4, 6 }) and b:getItemCount(10) == 3 and b:getItemCount(20) == 12 and b:getItemCount(30) == 1 and b:getItemCount(40) == 5)

-- full stacks are never taken out, only the loose ones
b = mk{ {10, 12, 12}, {10, 12, 12}, {10, 1, 12}, {10, 1, 12} }
snap = snapshot(b)
ok('full stacks stay where they are', S().stack(b) == 1 and sameAt(b, snap, { 1, 2 }) and b:getItemCount(10) == 26)

-- gil (slot 0, id 65535) is not in BotInventory and is never touched
b = mk{ {10, 1, 12}, {10, 1, 12} }
b.inv[0] = { id = 65535, q = 5000, st = 0, fl = 0, ex = 0 }
local oldGet = b.getItems
b.getItems = function(self)
    local o = oldGet(self)
    local g = self.inv[0]
    table.insert(o, 1, { getID = function() return g.id end, getSlotID = function() return 0 end, getQuantity = function() return g.q end,
        state = function() return 0 end, getFlag = function() return 0 end, getExDataRaw = function() return {} end })
    return o
end
local inv0 = BotInventory
BotInventory = function() local o = {} for _, r in ipairs(inv0()) do if r.slot ~= 0 and r.id ~= 65535 then o[#o + 1] = r end end return o end
S().stack(b)
ok('gil is never touched', b.inv[0] and b.inv[0].id == 65535 and b.inv[0].q == 5000 and b:getItemCount(10) == 2)

-- a slot whose item changed since BotInventory was read is skipped (another item there now)
b = mk{ {10, 1, 12}, {10, 1, 12}, {10, 1, 12} }
local inv1 = BotInventory
BotInventory = function() local o = inv1() o[2].id = 99 return o end
S().stack(b)
ok('a slot that changed is left alone', b.inv[2] and b.inv[2].q == 1 and b:getItemCount(10) == 3)

-- every special item at once, next to plain ones: only the plain ones move
b = mk{ {10, 1, 12, st = 1}, {10, 1, 12, st = 2}, {10, 1, 12, st = 4}, {10, 1, 12, ex = 7}, {10, 1, 12, fl = 0x8000}, {10, 1, 12}, {10, 1, 12}, {10, 1, 12} }
b.gear = { [0] = 1 }
snap = snapshot(b)
ok('worn, bazaar, trade, signed and Rare stay put; the plain ones are stacked', S().stack(b) == 2 and sameAt(b, snap, { 1, 2, 3, 4, 5 }) and b:getItemCount(10) == 8)

-- no BotInventory (no bots.cpp): nothing is done
b = mk{ {10, 1, 12}, {10, 1, 12} }
local inv2 = BotInventory
BotInventory = nil
ok('no BotInventory: nothing is done', S().stack(b) == 0 and b:n() == 2)
BotInventory = inv2

-- never while dead or casting
T = 50000
b = mk{ {10, 1, 12}, {10, 1, 12} }
s = S()
s.check(b) T = T + 700
function b:isDead() return true end
ok('dead: waits', s.check(b) == 0 and b:n() == 2)
function b:isDead() return false end
xi.bots.isCasting = function() return true end
ok('casting: waits', s.check(b) == 0 and b:n() == 2)
xi.bots.isCasting = nil
ok('then it stacks', s.check(b) == 1 and b:n() == 1)

-- switched off once: no bag is touched again (every bot, through check as bots.lua calls it)
do
    local quiet = print
    print = function() end
    ADD = true
    b = mk{ {10, 1, 12}, {10, 1, 12} }
    s = S()
    s.stack(b)
    ADD = nil
    local c = mk{ {11, 1, 12}, {11, 1, 12} }
    local touched = false
    for _ = 1, 3 do T = T + 700; touched = touched or s.check(c) ~= 0 end
    print = quiet
    ok('after it switched itself off: no bag is touched until restart', not touched and c:n() == 2)
end

-- 20000 random bags with every kind of special item: nothing is ever made or lost, specials never move
do
    math.randomseed(7)
    local good, specialsKept = true, true
    for _ = 1, 20000 do
        local rows = {}
        for j = 1, math.random(80) do
            local kind = math.random(10)
            rows[j] = { math.random(5), math.random(12), 12,
                st = kind == 1 and 1 or kind == 2 and 2 or kind == 3 and 4 or 0,
                ex = kind == 4 and 9 or 0, fl = kind == 5 and 0x8000 or 0 }
        end
        local bag = mk(rows)
        local count, specials = {}, {}
        for id = 1, 5 do count[id] = bag:getItemCount(id) end
        for slot, v in pairs(bag.inv) do
            if v.st ~= 0 or v.ex ~= 0 or v.fl ~= 0 then specials[slot] = { id = v.id, q = v.q } end
        end
        local m = S()
        for _ = 1, 3 do m.stack(bag) end
        for id = 1, 5 do good = good and count[id] == bag:getItemCount(id) end
        for slot, v in pairs(specials) do
            local now = bag.inv[slot]
            specialsKept = specialsKept and now ~= nil and now.id == v.id and now.q == v.q
        end
    end
    ok('20000 random bags with special items: same totals, every special item in its place', good and specialsKept)
end

-- the hook in the server patch (bots.lua): loaded and called inside pcall, stops for that bot after an error
do
    local f = io.open(((arg and arg[1]) or '.') .. '/bots-stacking-server-v0.4.5.patch', 'rb')
    local p = f and f:read('*a') or ''
    if f then f:close() end
    ok('patch: bots_stack.lua is loaded in a pcall, a missing file only turns stacking off',
        p:find("pcall(require, 'modules/custom/lua/bots_stack')", 1, true) ~= nil and p:find('stacking = nil', 1, true) ~= nil)
    ok('patch: called in a pcall each think; after an error that bot stops stacking',
        p:find('pcall(stacking.check, bot)', 1, true) ~= nil and p:find('st.stackErr = true', 1, true) ~= nil and p:find('not st.stackErr', 1, true) ~= nil)
end

local failed = 0
for _, line in ipairs(out) do
    P(line)
    if line:find('^FAIL') then failed = failed + 1 end
end
P(string.format('%d checks, %d failed', #out, failed))
if failed > 0 then error('checks failed') end
