--[[
XITrove view: what a list shows, made from the stacks it was given. Pure Lua (no game, no ImGui, no server): searching,
filtering by category, sorting, and showing equal plain stacks as one line with the sum of their quantities.

Nothing here changes a stack, joins stacks in the game or in the trove, or takes part in a transfer: a group is a way
of DISPLAYING its member stacks, and every member stays its own stack with its own row or slot.

  stack = { key = unique text, id = item id, name = text, qty = number, cat = category key, plain = bool,
            order = number (bag slot or trove row id), ... (whatever else the caller keeps on it) }
  plain: the stack has nothing of its own beside item and quantity - no signature, no augments or other own data, not
         unknown or damaged, not in use. Only plain stacks of the same item are ever shown as one line.

  V.category(resource)                 -> category key of an item resource (the game's own item type and flags)
  V.build(stacks, { search, category, sort, group, expanded = { [group key] = true } })
        -> entries, stats
     entry = { kind = 'stack', stack = s }                                    one stack
           | { kind = 'group', key, id, name, cat, qty (sum), members = { s, ... }, open = bool }   equal plain stacks
           | { kind = 'member', stack = s, group = entry, index = n }         a stack of an opened group (after it)
     stats = { stacks = shown stacks, total = stacks given, groups = number of groups }
]]

local V = {}

-- The game's own item types (Ashita SDK, ffxi/enums.h, ItemType) and the item flags used here (ItemFlags).
V.TYPE = { ITEM = 1, QUEST = 2, FISH = 3, WEAPON = 4, ARMOR = 5, LINKSHELL = 6, USABLE = 7, CRYSTAL = 8, CURRENCY = 9, FURNISHING = 10,
           PLANT = 11, FLOWERPOT = 12, PUPPET = 13, MANNEQUIN = 14, BOOK = 15 }
V.FLAG_SCROLL = 0x0080

V.CATEGORIES = {
    { key = 'all', label = 'All items' },
    { key = 'weapon', label = 'Weapons' },
    { key = 'armor', label = 'Armor' },
    { key = 'usable', label = 'Consumables' },
    { key = 'scroll', label = 'Scrolls' },
    { key = 'crystal', label = 'Crystals' },
    { key = 'material', label = 'Materials' },
    { key = 'furnishing', label = 'Furnishings' },
    { key = 'other', label = 'Other' },
}

V.CATEGORY_RANK, V.CATEGORY_LABEL = {}, {}
for i, cat in ipairs(V.CATEGORIES) do
    V.CATEGORY_RANK[cat.key], V.CATEGORY_LABEL[cat.key] = i, cat.label
end

V.SORTS = {
    { key = 'order', label = 'As stored' },
    { key = 'name', label = 'Name A-Z' },
    { key = 'name_desc', label = 'Name Z-A' },
    { key = 'qty', label = 'Quantity' },
    { key = 'category', label = 'Category' },
}

local function has_flag(flags, bit)
    flags = tonumber(flags) or 0
    return math.floor(flags / bit) % 2 == 1
end

-- weapon / armor / usable / scroll / crystal / material / furnishing / other, from the item resource of the game
-- a numeric field of an item resource. The game gives its resources as userdata (Ashita's IItem), tests and other
-- callers may give a table: both are read the same way, and whatever cannot be read is simply not there.
local function field(res, name)
    local ok, value = pcall(function() return res[name] end)
    return ok and tonumber(value) or nil
end

function V.category(res)
    local holds = type(res)
    if holds ~= 'table' and holds ~= 'userdata' and holds ~= 'cdata' then
        return 'other'
    end

    local kind = field(res, 'Type') or 0
    local flags = field(res, 'Flags') or 0
    local T = V.TYPE
    if kind == T.WEAPON then
        return 'weapon'
    elseif kind == T.ARMOR then
        return 'armor'
    elseif kind == T.CRYSTAL then
        return 'crystal'
    elseif kind == T.USABLE then
        return has_flag(flags, V.FLAG_SCROLL) and 'scroll' or 'usable'
    elseif kind == T.FURNISHING or kind == T.PLANT or kind == T.FLOWERPOT or kind == T.MANNEQUIN then
        return 'furnishing'
    elseif kind == T.ITEM or kind == T.FISH then
        return has_flag(flags, V.FLAG_SCROLL) and 'scroll' or 'material'
    end

    return 'other'
end

local function lower(text)
    return string.lower(tostring(text or ''))
end

-- the text typed into a search field, as it is compared (no pattern characters: a plain "contains")
function V.needle(text)
    text = lower(text):gsub('^%s+', ''):gsub('%s+$', '')
    return text
end

local function by_order(a, b)
    return (a.order or 0) < (b.order or 0)
end

local COMPARE = {
    order = function(a, b)
        return (a.order or 0) < (b.order or 0)
    end,
    name = function(a, b)
        if a.lname ~= b.lname then
            return a.lname < b.lname
        end

        return (a.order or 0) < (b.order or 0)
    end,
    name_desc = function(a, b)
        if a.lname ~= b.lname then
            return a.lname > b.lname
        end

        return (a.order or 0) < (b.order or 0)
    end,
    qty = function(a, b)
        if a.qty ~= b.qty then
            return a.qty > b.qty
        end

        if a.lname ~= b.lname then
            return a.lname < b.lname
        end

        return (a.order or 0) < (b.order or 0)
    end,
    category = function(a, b)
        local ra, rb = V.CATEGORY_RANK[a.cat] or 99, V.CATEGORY_RANK[b.cat] or 99
        if ra ~= rb then
            return ra < rb
        end

        if a.lname ~= b.lname then
            return a.lname < b.lname
        end

        return (a.order or 0) < (b.order or 0)
    end,
}

function V.build(stacks, opts)
    opts = opts or {}
    local needle = V.needle(opts.search)
    local category = (opts.category ~= nil and opts.category ~= 'all') and opts.category or nil
    local stats = { stacks = 0, total = #(stacks or {}), groups = 0 }

    -- 1. what passes the search and the category
    local shown = {}
    for _, s in ipairs(stacks or {}) do
        if (category == nil or s.cat == category) and (needle == '' or string.find(lower(s.name), needle, 1, true) ~= nil) then
            shown[#shown + 1] = s
        end
    end

    stats.stacks = #shown

    -- 2. equal plain stacks become one line (two or more of them); everything else stays a line of its own
    local lines, groups = {}, {}
    for _, s in ipairs(shown) do
        local line
        if opts.group ~= false and s.plain == true and s.id ~= nil then
            local g = groups[s.id]
            if g == nil then
                g = { kind = 'group', key = 'g' .. tostring(s.id), id = s.id, name = s.name, cat = s.cat, qty = 0, members = {}, order = s.order }
                groups[s.id] = g
                lines[#lines + 1] = g
            end

            g.members[#g.members + 1] = s
            g.qty = g.qty + (tonumber(s.qty) or 0)
            g.order = math.min(g.order or s.order or 0, s.order or 0)
        else
            line = { kind = 'stack', stack = s, name = s.name, cat = s.cat, qty = tonumber(s.qty) or 0, order = s.order }
            lines[#lines + 1] = line
        end
    end

    for i, line in ipairs(lines) do
        if line.kind == 'group' then
            if #line.members == 1 then
                local s = line.members[1]
                lines[i] = { kind = 'stack', stack = s, name = s.name, cat = s.cat, qty = tonumber(s.qty) or 0, order = s.order }
            else
                table.sort(line.members, by_order)
                stats.groups = stats.groups + 1
            end
        end
    end

    -- 3. the order
    for _, line in ipairs(lines) do
        line.lname = lower(line.name)
    end

    table.sort(lines, COMPARE[opts.sort] or COMPARE.order)

    -- 4. an opened group is followed by its stacks
    local entries = {}
    local expanded = opts.expanded or {}
    for _, line in ipairs(lines) do
        entries[#entries + 1] = line
        if line.kind == 'group' then
            line.open = expanded[line.key] == true
            if line.open then
                for index, s in ipairs(line.members) do
                    entries[#entries + 1] = { kind = 'member', stack = s, group = line, index = index }
                end
            end
        end
    end

    return entries, stats
end

-- the group line that holds the stack with this key (nil: none, or the stack is a line of its own)
function V.group_of(entries, key)
    for _, e in ipairs(entries or {}) do
        if e.kind == 'group' then
            for _, s in ipairs(e.members) do
                if s.key == key then
                    return e
                end
            end
        end
    end

    return nil
end

return V
