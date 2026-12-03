-- jitlog.lua -- minimal LuaJIT/moonjit trace-abort logger with decoder.
-- No vmdef dependency: reason table embedded (stable across LJ 2.x forks).
local jit = require('jit');
local jutil = require('jit.util');

local TRACEERR = {
    [0]='error thrown or hook called during recording', 'trace too short',
    'trace too long', 'trace too deep', 'too many snapshots', 'blacklisted',
    'retry recording', 'NYI: bytecode', 'leaving loop in root trace',
    'inner loop in root trace', 'loop unroll limit reached',
    'bad argument type', 'JIT disabled for function', 'call unroll limit reached',
    'down-recursion, restarting', 'NYI: FastFunc variant', 'NYI: return to lower frame',
    'store with nil or NaN key', 'missing metamethod', 'looping index lookup',
    'NYI: mixed sparse/dense table', 'symbol not in cache',
    'NYI: unsupported C type conversion', 'NYI: unsupported C function type',
    'guard would always fail', 'too many PHIs', 'persistent type instability',
    'failed to allocate mcode memory', 'machine code too long',
    'hit mcode limit (retrying)', 'too many spill slots',
    'inconsistent register allocation', 'NYI: cannot assemble IR instruction',
    'NYI: PHI shuffling too complex', 'NYI: register coalescing too complex',
};

local M = {};
local active = false;
local out = nil;
local startloc = '?';

local function fmtloc(func, pc)
    local ok, fi = pcall(jutil.funcinfo, func, pc);
    if ok and type(fi) == 'table' then
        return fi.loc or fi.name or tostring(fi.source or '?');
    end
    return '?';
end

local function on_event(what, tr, func, pc, otr, oex)
    if what == 'start' then
        startloc = fmtloc(func, pc);
    elseif what == 'abort' then
        local code = tonumber(otr);
        local reason = TRACEERR[code] or ('err#' .. tostring(code));
        if code == 7 or code == 15 then reason = reason .. ' info=' .. tostring(oex); end
        out:write(('[ABORT] %s -- %s at %s\n'):format(startloc, reason, fmtloc(func, pc)));
        out:flush();
    elseif what == 'stop' then
        out:write(('[OK] trace compiled at %s\n'):format(startloc));
        out:flush();
    end
end

function M.start(path)
    if active then M.off(); end
    out = assert(io.open(path, 'w'));
    jit.attach(on_event, 'trace');
    active = true;
end

function M.off()
    if active then
        jit.attach(on_event);
        active = false;
        if out then out:close(); end
        out = nil;
    end
end

return M;