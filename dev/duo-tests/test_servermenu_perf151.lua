-- Tests for servermenu 1.51 (2026-12-03, Discord performance thread): the lighter Gear table and the asks that wait for
-- their answer. The helpers (fit, X.fitMeasure, X.fontSize, X.keptGearRows, X.visibleRows, X.rowSpace, X.hovered,
-- X.answerIn) are read out of servermenu.lua and run on stand-ins for ImGui; the drawing itself is checked in game.
--   luajit test_servermenu_perf151.lua [servermenu.lua]
local HERE = (arg and arg[0] and arg[0]:match('^(.*)[/\\][^/\\]*$')) or '.'
local MENU = arg[1] or (HERE .. '/../../addons-src/servermenu/servermenu.lua')
local passed, failed = 0, 0
local function check(c, l) if c then passed = passed + 1 else failed = failed + 1; io.write('FAIL: ', l, '\n') end end
local function section(n) io.write('\n== ', n, '\n') end
local function readAll(p) local f = assert(io.open(p, 'rb')); local s = f:read('*a'); f:close(); return (s:gsub('\r\n', '\n')) end
local loadChunk = loadstring or load

local src = readAll(MENU)
local function grab(name)
    local a = assert(src:find('\nfunction ' .. name .. '%('), 'missing ' .. name)
    local b = assert(src:find('\nend\n', a, true), 'no end for ' .. name)
    return src:sub(a + 1, b + 4)
end
local function grabFit()
    local a = assert(src:find('\nfit = function%('), 'missing fit')
    local b = assert(src:find('\nend\n', a, true), 'no end for fit')
    return src:sub(a + 1, b + 4)
end

-- stand-ins
local clock = 100
function now() return clock end
local calls = 0
local fontSize = 13
local charW = { i = 3, l = 3, W = 11, M = 11, [' '] = 4, ['.'] = 3 }
local function widthOf(s)
    local w = 0
    for c in s:gmatch('.') do w = w + (charW[c] or 7) end
    return w * fontSize / 13
end
imgui = {}
local hoveredNow, scrollY, winH = false, 0, 300
local dummies = {}
local function reset()
    imgui = {
        CalcTextSize = function(s) calls = calls + 1; return widthOf(s), fontSize end,
        GetFontSize = function() return fontSize end,
        IsItemHovered = function() return hoveredNow end,
        GetScrollY = function() return scrollY end,
        GetWindowHeight = function() return winH end,
        GetTextLineHeightWithSpacing = function() return 24 end,
        GetTextLineHeight = function() return 20 end,
        Dummy = function(size) dummies[#dummies + 1] = size[2] end,
    }
end
reset()
function has(name) return imgui ~= nil and type(imgui[name]) == 'function' end
function textWidth(text)
    if not (imgui and imgui.CalcTextSize) then return nil end
    local ok, value = pcall(imgui.CalcTextSize, tostring(text or ''))
    if not ok then return nil end
    return type(value) == 'number' and value or nil
end
X = { fitKept = {}, fitKeptCount = 0, FIT_KEEP_MAX = 4000, GEAR_ROWS_KEEP = 2, ANSWER_WAIT = 20 }

assert(loadChunk(grab('X.fontSize') .. grab('X.fitMeasure') .. grabFit() .. grab('X.hovered') .. grab('X.keptGearRows')
    .. grab('X.visibleRows') .. grab('X.rowSpace') .. grab('X.answerIn'), '=1.51 helpers'))()
check(type(fit) == 'function', 'fit is read from the file')
check(src:find("addon.version = '1.53'", 1, true) ~= nil, 'servermenu says 1.53 (1.51 brought these)')

-- the old cut, one character at a time (1.50), to compare with
local function oldFit(text, maxWidth)
    text = tostring(text or '')
    if maxWidth == nil or maxWidth <= 0 then return '' end
    local width = textWidth(text)
    if width == nil then
        local maxChars = math.max(4, math.floor(maxWidth / 6.5))
        if #text <= maxChars then return text end
        return text:sub(1, maxChars - 3) .. '...'
    end
    if width <= maxWidth then return text end
    for n = #text - 1, 1, -1 do
        local candidate = text:sub(1, n) .. '...'
        local cw = textWidth(candidate)
        if cw == nil or cw <= maxWidth then return candidate end
    end
    return '...'
end

section('fit: the same cut as before, by halves')
local texts = { 'DEF:23 HP+10 STR+7 Enmity-2 Haste+2% "Regen"+1', 'Cactuar Ribbon', 'WWWWWWWWWWWWWWWWWWWWWWWW', 'iiiiiiiiiiiiiiii lll',
    'x', '', 'Lightning+4 Ice+4 Wind+4 Earth+4 Fire+4 Water+4 Light+4 Dark+4 Accuracy+10 Attack+10' }
local same, worst = true, 0
for _, t in ipairs(texts) do
    for w = 1, 400, 7 do
        local want = oldFit(t, w)
        calls = 0
        local got = X.fitMeasure(t, w)
        if got ~= want then same = false; io.write('  differs: "', t, '" at ', w, ': "', got, '" vs "', want, '"\n') end
        if calls > worst then worst = calls end
    end
end
check(same, 'fitMeasure cuts every text at every width as 1.50 did')
check(worst <= 9, 'at most 9 measurements for a text of up to ' .. #texts[7] .. ' characters (was one per character): ' .. worst)

section('fit: a cut text is kept')
calls = 0
local a1 = fit(texts[1], 120)
local n1 = calls
calls = 0
local a2 = fit(texts[1], 120)
check(a1 == a2 and calls == 0, 'the second time: no measurement (' .. calls .. '), the same text')
check(n1 > 0, 'the first time it is measured')
calls = 0; fit(texts[1], 120.6)
check(calls == 0, 'a width with a fraction is the same width (kept)')
fontSize = 26
calls = 0
local a3 = fit(texts[1], 120)
check(calls > 0 and a3 ~= a1, 'another font size (Size, scale) is measured again and cut shorter')
fontSize = 13
check(fit('abc', 0) == '' and fit('abc', nil) == '' and fit('abc', -5) == '', 'no width: nothing, as before')
check(fit(nil, 100) == '', 'nil text: empty')
X.fitKept, X.fitKeptCount = {}, 0
X.FIT_KEEP_MAX = 3
for i = 1, 3 do fit('text ' .. i, 50) end
check(X.fitKeptCount == 3, 'three kept')
fit('text 4', 50)
check(X.fitKeptCount == 1 and X.fitKept['text 1\0' .. '50\0' .. '13'] == nil, 'past the limit the kept texts start over (no endless growth)')
X.FIT_KEEP_MAX = 4000
imgui.CalcTextSize = nil
check(fit('abcdefghijklmnopqrstuvwxyz', 65) == 'abcdefg...', 'without CalcTextSize: the old estimate by characters')
reset()

section('the Gear rows are kept')
local made = 0
X.gearRows = function(items, needle, sortBy, labelOf)
    made = made + 1
    local rows = {}
    for k, item in ipairs(items) do
        local name, stats = labelOf(item)
        rows[#rows + 1] = { item = item, name = name, stats = stats, at = k }
    end
    return rows
end
X.statsFirst = function(stats, needle) return needle ~= '' and ('[' .. needle .. '] ' .. stats) or stats end
local items = {}
for i = 1, 150 do items[i] = { id = i, level = i % 75, name = 'piece ' .. i } end
local label = function(item) return item.name, 'STR+' .. item.id end
local r1 = X.keptGearRows(items, '', 'level', label)
local r2 = X.keptGearRows(items, '', 'level', label)
check(made == 1 and r1 == r2, 'same list, search and sort: made once (' .. made .. ')')
check(r1[5].shown == 'STR+5', 'each row keeps its stats line (shown)')
X.keptGearRows(items, 'str', 'level', label)
check(made == 2, 'a new search: made again')
check(X.gearRowsKept.rows[1].shown == '[str] STR+1', 'the shown line follows the search')
X.keptGearRows(items, 'str', 'name', label)
check(made == 3, 'a new sort: made again')
items[151] = { id = 151, level = 1, name = 'late piece' }
X.keptGearRows(items, 'str', 'name', label)
check(made == 4, 'a piece more in the same list (answer still coming in): made again')
local other = { { id = 1, level = 1, name = 'x' } }
X.keptGearRows(other, 'str', 'name', label)
check(made == 5, 'another slot\'s list: made again')
clock = clock + 1
X.keptGearRows(other, 'str', 'name', label)
check(made == 5, 'one second later: still kept')
clock = clock + 1.5
X.keptGearRows(other, 'str', 'name', label)
check(made == 6, 'after ' .. X.GEAR_ROWS_KEEP .. ' seconds: made again (a name the game gave late)')

section('only the rows that can be seen')
scrollY, winH = 0, 300
local first, last, step, gapY = X.visibleRows(150)
check(first == 1 and last >= 13 and last <= 15, 'at the top: rows 1 to ' .. last .. ' of 150')
check(step == 24 and gapY == 4, 'a row is a line with its spacing')
scrollY = 24 * 60
first, last = X.visibleRows(150)
check(first <= 61 and first >= 59 and last >= 73 and last <= 76, 'scrolled to row 61: rows ' .. first .. ' to ' .. last)
scrollY = 24 * 150 - winH   -- (as far as the box scrolls)
first, last = X.visibleRows(150)
check(last == 150 and first <= 138, 'at the bottom: rows ' .. first .. ' to the last')
scrollY = 0
first, last = X.visibleRows(5)
check(first == 1 and last == 5, 'a short list: all of it')
first, last = X.visibleRows(0)
check(last < first, 'an empty list: nothing')
-- the space above and below keeps the box as high as all rows
for _, sy in ipairs({ 0, 24 * 10 + 7, 24 * 60, 24 * 140, 24 * 150 - 300 }) do
    scrollY, dummies = sy, {}
    local f, l, st, gp = X.visibleRows(150)
    if f > 1 then X.rowSpace(f - 1, st, gp) end
    local drawn = l - f + 1
    if l < 150 then X.rowSpace(150 - l, st, gp) end
    local total = drawn * st
    for _, h in ipairs(dummies) do total = total + h + gp end
    check(total == 150 * st, 'scroll ' .. sy .. ': rows drawn plus space = the height of all 150 rows (' .. total .. ')')
end
dummies = {}
X.rowSpace(0, 24, 4)
check(#dummies == 0, 'no space for no rows')
imgui.GetScrollY = nil
first, last = X.visibleRows(150)
check(first == 1 and last == 150, 'without GetScrollY: every row, as before')
reset()
imgui.GetTextLineHeightWithSpacing = function() return 0 end
first, last = X.visibleRows(150)
check(first == 1 and last == 150, 'a row height of 0: every row')
reset()
imgui.GetScrollY = function() error('no window') end
first, last = X.visibleRows(150)
check(first == 1 and last == 150, 'a call that fails: every row')
reset()

section('a tooltip\'s text only under the mouse')
hoveredNow = false
check(X.hovered() == false, 'not hovered: no text made')
hoveredNow = true
check(X.hovered() == true, 'hovered: the text is made')
imgui.IsItemHovered = nil
check(X.hovered() == true, 'without IsItemHovered: made (a tooltip is never lost)')
reset()
local hoverUse = src:match('if X%.hovered%(%) then\n%s+local stats = itemStatsText%(item%.id, item%.name%);')
check(hoverUse ~= nil, 'the Gear table builds a row\'s tooltip only when X.hovered()')

section('the gear list draws from the kept rows and the visible range')
check(src:find('local rows = X.keptGearRows(g.items, needle', 1, true) ~= nil, 'gearView uses X.keptGearRows')
check(src:find('local first, last, step, gapY = X.visibleRows(#rows);', 1, true) ~= nil, 'gearView asks which rows can be seen')
check(src:find('for k = first, last do', 1, true) ~= nil, 'and draws only those')
check(src:find('if last < #rows then X.rowSpace(#rows - last, step, gapY); end', 1, true) ~= nil, 'with the space below')
check(src:find('local shown = row.shown or X.statsFirst(row.stats, needle);', 1, true) ~= nil, 'the kept stats line is used')

section('no new ask while the last answer is on its way')
check(X.answerIn(nil, 100) == true, 'nothing asked: may ask')
check(X.answerIn(95, 100) == false, 'asked 5 s ago, no answer yet: waits')
check(X.answerIn(79, 100) == true, 'asked over 20 s ago with no end: counted as lost, may ask')
local present = src:match("ashita%.events%.register%('d3d_present'.-\nend%);")
check(present and present:find("S.tab == 'Squad' and X.answerIn(S.panelAskedAt, t) then ask(); end", 1, true) ~= nil, 'the squad list is asked by itself only when its answer is in')
check(present and present:find('t - S.lastSheetAsk > 5 and X.answerIn(S.sheetAskedAt, t) then askSheet(); end', 1, true) ~= nil, 'the sheet too')
check(src:find("S.panelAskedAt = now() + (delay or 0);", 1, true) ~= nil, 'ask() marks the squad list as asked')
check(src:find("S.sheetAskedAt = now() + (delay or 0);", 1, true) ~= nil, 'askSheet() marks the sheet as asked')
check(src:find("if payload == 'end' then\n        S.panelAskedAt = nil;", 1, true) ~= nil, 'the squad list\'s end line clears it')
check(src:find("if text == 'end' then\n        S.sheetAskedAt = nil;", 1, true) ~= nil, 'the sheet\'s end line clears it')
-- the clicks still ask at once: openSheet and Refresh call askSheet / ask directly, not through the check
check(src:find('S.sheetFresh = true;        -- next frame', 1, true) ~= nil and src:find('askSheet(0);', 1, true) ~= nil, 'opening a sheet still asks at once')

io.write(string.format('\n%d passed, %d failed\n', passed, failed))
os.exit(failed == 0 and 0 or 1)
