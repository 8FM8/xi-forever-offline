-- Stand-in test for crystalboy-lua/xifo.lua (XI: Forever Offline glue). Run from the kit:
--   texlua dev/crystalboy-tests/test_xifo.lua      (or luajit)
-- Uses a temporary Ashita folder; fakes AshitaCore, ashita.fs and the clock.
local kit = arg and arg[0] and arg[0]:match('^(.*)[/\\]dev[/\\]') or '.'
local tmp = os.getenv('TMPDIR') or '/tmp'
local root = tmp .. '/xifo-test-' .. tostring(os.time()) .. tostring(math.random(1000000))
os.execute('mkdir -p "' .. root .. '/addons/crystalboy" "' .. root .. '/config/addons/crystalboy/saves/Hurami"')

-- Lua 5.2+ stand-ins for LuaJIT's loadstring/setfenv
if not setfenv then
    loadstring = function(src, name) return load(src, name, 't', {}) end
    setfenv = function() end
end
require = (function(old) return function(n) if n == 'common' then return true end return old(n) end end)(require)

local name = 'Hurami'
AshitaCore = {
    GetInstallPath = function() return root .. '/' end,
    GetMemoryManager = function() return { GetParty = function() return { GetMemberName = function() return name end } end } end,
}
local function exists(p) local f = io.open(p, 'rb') if f then f:close() return true end return os.execute('test -d "' .. p .. '"') == true end
ashita = { fs = { exists = exists, create_directory = function(p) os.execute('mkdir -p "' .. p .. '"') end } }

-- the addon uses Windows separators; on this test system turn them into /
local real_open, real_rename, real_remove = io.open, os.rename, os.remove
local function fix(p) return (p:gsub('\\', '/')) end
io.open = function(p, m) return real_open(fix(p), m) end
os.rename = function(a, b) return real_rename(fix(a), fix(b)) end
os.remove = function(p) return real_remove(fix(p)) end
ashita.fs.exists = function(p) return exists(fix(p)) end
ashita.fs.create_directory = function(p) os.execute('mkdir -p "' .. fix(p) .. '"') end

local clock = 1000000
os.time = function() return clock end
os.date = function() return '2026-12-02 22:00' end

-- rules: the kit's default file, as the launcher ships it next to the addon
local f = real_open(kit .. '/crystalboy-lua/rewards_default.lua', 'rb')
local rules = f:read('*a'); f:close()
f = real_open(root .. '/addons/crystalboy/rewards_default.lua', 'wb'); f:write(rules); f:close()

package.path = kit .. '/crystalboy-lua/?.lua;' .. package.path
local X = require('xifo')

local pass, fail = 0, 0
local function check(what, ok) if ok then pass = pass + 1 else fail = fail + 1; print('FAIL: ' .. what) end end
local function load_file(p)
    local h = real_open(p, 'rb'); if not h then return nil end
    local src = h:read('*a'); h:close()
    return load(src, p, 't', {})()
end
local dir = root .. '/config/addons/crystalboy/claims/Hurami/'

check('title: GBC colour flag and padding dropped', X.title('JUENO LEG 1JUNO\128') == 'JUENO LEG 1JUNO')
check('title: zeros', X.title('DRAGONLAND 1\0\0\0\0') == 'DRAGONLAND 1')

-- an old addon's play time carries on
os.execute('mkdir -p "' .. dir .. '"')
f = real_open(dir .. 'playtime.lua', 'wb'); f:write('return { ["JUENO LEG 4JUNO"] = 25000 }\n'); f:close()

X.started('JUENO LEG 4JUNO\128', 'Legend of Jueno 4.gbc')
X.input()
clock = clock + 60; X.input(); X.tick()
check('play time added to the old file', (load_file(dir .. 'playtime.lua') or {})['JUENO LEG 4JUNO'] == 25060)
check('not finished yet (7 h = 25200 s)', load_file(dir .. 'claims.lua') == nil)

-- idle: no key for more than two minutes, nothing counts
clock = clock + 300; X.tick()
check('idle time not counted', load_file(dir .. 'playtime.lua')['JUENO LEG 4JUNO'] == 25060)

-- play on past 7 hours: finished
for _ = 1, 4 do clock = clock + 60; X.input(); X.tick() end
local claims = load_file(dir .. 'claims.lua') or {}
check('claim written once the hours are reached', type(claims['JUENO LEG 4JUNO']) == 'table')
check('claim in the old format', claims['JUENO LEG 4JUNO'] and claims['JUENO LEG 4JUNO'].delivered == false
      and claims['JUENO LEG 4JUNO'].name == 'Legend of Jueno 4' and claims['JUENO LEG 4JUNO'].rom == 'Legend of Jueno 4.gbc')
X.stopped()

-- another game: its own key
X.started('DRAGONLAND 2\0\0\0\0', 'Dragonland 2.gbc')
clock = clock + 30; X.input(); X.stopped()
check('second game counted on its own', load_file(dir .. 'playtime.lua')['DRAGONLAND 2'] == 30)

-- old battery save: padded to the new size
f = real_open(root .. '/config/addons/crystalboy/saves/Hurami/Legend of Jueno 1.sav', 'wb'); f:write(string.rep('A', 8192)); f:close()
local data = X.old_battery_save('Legend of Jueno 1.gbc', 131072)
check('old save found and padded', data ~= nil and #data == 131072 and data:sub(1, 1) == 'A' and data:sub(8193, 8193) == '\0')
check('no old save: nil', X.old_battery_save('Dragonland 3.gbc', 131072) == nil)

os.execute('rm -rf "' .. root .. '"')
print(string.format('%d passed, %d failed', pass, fail))
os.exit(fail == 0 and 0 or 1)
