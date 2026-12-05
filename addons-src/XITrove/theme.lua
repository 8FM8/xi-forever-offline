--[[
XITrove theme: the look of XITrove's own window, taken from xifo_ui.lua - the same palettes (Classic, Squad, Crimson),
the same colour list, metrics, scrollbars and row states the Squads menu and the Gambits window use. Nothing here
defines a colour of its own: a palette changed in xifo_ui changes here with it.

  TH.init(xifo_ui)        once, before anything else (XITrove.lua loads its own copy of xifo_ui.lua)
  TH.set(name)            'classic' | 'squad' | 'crimson'; anything else: xifo_ui's default (Crimson)
  TH.push(imgui) / TH.pop(imgui, token)     for XITrove's window only, popped right after it

On top of the shared window colours this adds only what a table needs (header, borders, row tint): FFXIPort's, as
before. Spacing is the shared one plus the table cell padding.
]]

local TH = { scale = 1.0 }
local U

function TH.init(xifo_ui)
    U = xifo_ui
    TH.THEMES, TH.ORDER, TH.NAMES, TH.times = U.THEMES, U.THEME_ORDER, U.THEME_NAMES, U.times
    TH.set(TH.name)
end

function TH.set(name)
    local c, used = U.theme(name)
    TH.colors, TH.name, TH.states = c, used, U.states(c)
    return used
end

function TH.s(px)
    return math.max(1, math.floor((px or 0) * TH.scale + 0.5))
end

local function color_list(c)
    local list = {}
    for _, item in ipairs(U.window_colors(c)) do
        list[#list + 1] = item
    end

    for _, item in ipairs({
        { 'ImGuiCol_TableHeaderBg', c.header }, { 'ImGuiCol_TableBorderStrong', c.header },
        { 'ImGuiCol_TableBorderLight', c.header }, { 'ImGuiCol_TableRowBg', { 0, 0, 0, 0 } },
        { 'ImGuiCol_TableRowBgAlt', { 1, 1, 1, 0.03 } },
    }) do
        list[#list + 1] = item
    end

    return list
end

local function style_list(c)
    local list = U.window_vars(c, TH.s)
    list[#list + 1] = { 'ImGuiStyleVar_CellPadding', { TH.s(4), TH.s(2) } }
    return list
end

-- Pushes the theme; returns a token that pop() closes exactly (also after a failed push). Constants that this ImGui
-- does not have are skipped, so nothing is pushed blind.
function TH.push(imgui)
    local token = { colors = 0, vars = 0 }
    local c = TH.colors
    pcall(function()
        for _, item in ipairs(color_list(c)) do
            local id = rawget(_G, item[1])
            if id ~= nil and item[2] ~= nil then
                imgui.PushStyleColor(id, item[2])
                token.colors = token.colors + 1
            end
        end

        if imgui.PushStyleVar then
            for _, item in ipairs(style_list(c)) do
                local id = rawget(_G, item[1])
                if id ~= nil then
                    imgui.PushStyleVar(id, item[2])
                    token.vars = token.vars + 1
                end
            end
        end
    end)

    return token
end

function TH.pop(imgui, token)
    if token == nil then
        return
    end

    if token.vars > 0 and imgui.PopStyleVar then
        pcall(imgui.PopStyleVar, token.vars)
    end

    if token.colors > 0 then
        pcall(imgui.PopStyleColor, token.colors)
    end

    token.vars, token.colors = 0, 0
end

-- Pushes colours, runs fn, pops exactly what was pushed (also when fn fails), then re-raises the error
function TH.with_colors(imgui, list, fn, ...)
    local pushed = 0
    local ok, err = pcall(function()
        for _, item in ipairs(list) do
            local id = rawget(_G, item[1])
            if id ~= nil and item[2] ~= nil and imgui.PushStyleColor then
                imgui.PushStyleColor(id, item[2])
                pushed = pushed + 1
            end
        end
    end)
    if ok then
        ok, err = pcall(fn, ...)
    end

    if pushed > 0 and imgui.PopStyleColor then
        imgui.PopStyleColor(pushed)
    end

    if not ok then
        error(err, 0)
    end
end

return TH
