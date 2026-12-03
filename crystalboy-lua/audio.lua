-- crystalboy_lua/audio.lua
-- M3A Windows waveOut audio bridge.
--
-- This module does NOT touch LuaGB internals.
-- core_adapter.lua converts LuaGB samples into PCM and calls Audio.enqueue().
-- This module owns the Windows waveOut path only.

local ffi = require('ffi');
local bit = require('bit');

local Audio = {};

Audio.VERSION = '0.5.10-m3A-audio-module-ring-v3';
--=====================================================================
-- M4A volume control. PCM is 16-bit little-endian stereo (matches the
-- waveOut WAVEFORMATEX). Levels cycle starting from 75%:
--   75 -> 100 -> muted -> 25 -> 50 -> 75 ...
--=====================================================================
local VOLUME_LEVELS = { 0.0, 0.25, 0.50, 0.75, 1.0 };
Audio.volume = 0.75;

function Audio.cycle_volume()
    local idx = 4;  -- default position of 0.75
    for i, v in ipairs(VOLUME_LEVELS) do
        if math.abs(v - Audio.volume) < 0.001 then
            idx = i;
            break;
        end
    end
    idx = idx + 1;
    if idx > #VOLUME_LEVELS then idx = 1; end
    Audio.volume = VOLUME_LEVELS[idx];
    return Audio.volume;
end

-- Scale a 16-bit LE PCM string by vol. Full/nominal volume passes through
-- untouched; muted returns silence. Cost: ~2048 samples per buffer, a few
-- buffers per second -- negligible.
local function scale_pcm(pcm, vol)
    if vol >= 0.999 then return pcm; end
    if vol <= 0.001 then return string.rep('\0', #pcm); end
    local out = {};
    local n = #pcm;
    local i = 1;
    while i + 1 <= n do
        local sample = pcm:byte(i) + pcm:byte(i + 1) * 256;
        if sample >= 32768 then sample = sample - 65536; end
        sample = math.floor(sample * vol + 0.5);
        if sample > 32767 then sample = 32767; end
        if sample < -32768 then sample = -32768; end
        if sample < 0 then sample = sample + 65536; end
        out[#out + 1] = string.char(sample % 256, math.floor(sample / 256));
        i = i + 2;
    end
    return table.concat(out);
end

local winmm = nil;
local device_open = false;
local init_failed = false;
local hwo = nil;
local hdrs = nil;
local bufs = nil;
local active_sample_rate = nil;

local queue = {};
local queued_bytes = 0;

-- Freshness cap: the backlog must never exceed ~125 ms of audio.
-- Excess is shed from the OLDEST end so what you hear tracks the game.
local LATENCY_CAP_BYTES = 16384;   -- 16384 / 131072 B/s ≈ 125 ms

-- M3A audio policy: correctness-first.
-- LuaGB produces 32 kHz stereo PCM in this adapter path.
-- Do not fall back to other sample rates because that would play the same
-- PCM at the wrong speed/pitch unless a resampler is added later.
local SAMPLE_RATES = { 32768 };

local CHANNELS = 2;

-- Reference-style fixed ring buffer.
-- BLOCK_BYTES is bytes per WAVEHDR buffer.
-- 8192 bytes == 2048 stereo frames of 16-bit PCM.
local BLOCK_BYTES = 8192;
local BLOCKS = 8;
local MAX_QUEUED = 5;

local WAVE_MAPPER = 0xFFFFFFFF;

local WHDR_DONE, WHDR_PREPARED, WHDR_INQUEUE = 0x01, 0x02, 0x10;

local reported = {};

local function diag(context, msg)
    if reported[context] then return end;
    reported[context] = true;
    print(('[crystalboy] DIAG %s: %s'):format(tostring(context), tostring(msg)));
end

-- Match the confirmed-working reference layout.
-- On a 32-bit client this should be sizeof == 32.
ffi.cdef[[
typedef struct {
    uint16_t wFormatTag;
    uint16_t nChannels;
    uint32_t nSamplesPerSec;
    uint32_t nAvgBytesPerSec;
    uint16_t nBlockAlign;
    uint16_t wBitsPerSample;
    uint16_t cbSize;
} WAVEFORMATEX;

typedef struct {
    char*       lpData;
    uint32_t    dwBufferLength;
    uint32_t    dwBytesRecorded;
    uintptr_t   dwUser;
    uint32_t    dwFlags;
    uint32_t    dwLoops;
    void*       lpNext;
    uintptr_t   reserved;
} WAVEHDR;

uint32_t __stdcall waveOutOpen(void** phwo, uint32_t uDeviceID, const WAVEFORMATEX* pwfxFormat, uintptr_t dwCallback, uintptr_t dwInstance, uint32_t dwFlags);
uint32_t __stdcall waveOutClose(void* hwo);
uint32_t __stdcall waveOutPrepareHeader(void* hwo, WAVEHDR* pwh, uint32_t uSize);
uint32_t __stdcall waveOutUnprepareHeader(void* hwo, WAVEHDR* pwh, uint32_t uSize);
uint32_t __stdcall waveOutWrite(void* hwo, WAVEHDR* pwh, uint32_t uSize);
uint32_t __stdcall waveOutReset(void* hwo);
]]


local function load_winmm()
    if winmm ~= nil then return true end;

    local ok, err = pcall(function()
        -- Prefer the explicit DLL object. Do not rely on ffi.C.* for winmm symbols.
        winmm = ffi.load('winmm.dll');
    end);

    if not ok then
        diag('m3a.audio.winmm', tostring(err));
        return false;
    end

    -- Some builds may only accept the short name.
    if type(winmm.waveOutOpen) ~= 'function' and type(winmm.waveOutOpen) ~= 'cdata' then
        local ok2, err2 = pcall(function()
            winmm = ffi.load('winmm');
        end);

        if not ok2 or (type(winmm.waveOutOpen) ~= 'function' and type(winmm.waveOutOpen) ~= 'cdata') then
            diag('m3a.audio.winmm_symbol', tostring(err2));
            winmm = nil;
            return false;
        end
    end

    return true;
end

local function close_device()
    if not device_open then return end;

    local ok, err = pcall(function()
        if hwo ~= nil and winmm ~= nil then
            -- Clear queued state before unpreparing/closing.
            winmm.waveOutReset(hwo);

            if hdrs ~= nil then
                for i = 0, BLOCKS - 1 do
                    local flags = tonumber(hdrs[i].dwFlags) or 0;
                    if bit.band(flags, WHDR_PREPARED) ~= 0 then
                        winmm.waveOutUnprepareHeader(hwo, hdrs + i, ffi.sizeof('WAVEHDR'));
                    end
                end
            end

            winmm.waveOutClose(hwo);
        end
    end);

    if not ok then
        diag('m3a.audio.close', tostring(err));
    end

    device_open = false;
    init_failed = false;
    hwo = nil;
    hdrs = nil;
    bufs = nil;
    active_sample_rate = nil;
end

local function init_device()
    if device_open then return true end;
    if init_failed then return false end;

    local last_err = 'no audio format attempted';

    for _, sample_rate in ipairs(SAMPLE_RATES) do
        local ok, err = pcall(function()
            if not load_winmm() then
                error('winmm.dll is not available');
            end

            local fmt = ffi.new('WAVEFORMATEX');
            fmt.wFormatTag      = 1;       -- WAVE_FORMAT_PCM
            fmt.nChannels       = CHANNELS;
            fmt.nSamplesPerSec  = sample_rate;
            fmt.wBitsPerSample  = 16;
            fmt.nBlockAlign     = CHANNELS * 2;
            fmt.nAvgBytesPerSec = sample_rate * CHANNELS * 2;
            fmt.cbSize          = 0;

            local dev = ffi.new('void*[1]');

            local hr = winmm.waveOutOpen(dev, WAVE_MAPPER, fmt, 0, 0, 0);

            if hr ~= 0 or dev[0] == nil then
                error(('waveOutOpen failed for %d Hz: 0x%08X'):format(sample_rate, tonumber(hr) or 0));
            end

            hwo = dev[0];
            active_sample_rate = sample_rate;
            device_open = true;

            -- Prepare a fixed ring of headers once.
            hdrs = ffi.new('WAVEHDR[?]', BLOCKS);
            bufs = {};

            for i = 0, BLOCKS - 1 do
                local buf = ffi.new('uint8_t[?]', BLOCK_BYTES);
                bufs[i] = buf;

                hdrs[i].lpData          = ffi.cast('char *', buf);
                hdrs[i].dwBufferLength  = BLOCK_BYTES;
                hdrs[i].dwBytesRecorded = 0;
                hdrs[i].dwUser          = i;
                hdrs[i].dwFlags         = 0;
                hdrs[i].dwLoops         = 0;
                hdrs[i].lpNext          = nil;
                hdrs[i].reserved        = 0;

                local hr_prepare = winmm.waveOutPrepareHeader(hwo, hdrs + i, ffi.sizeof('WAVEHDR'));
                if hr_prepare ~= 0 then
                    error(('waveOutPrepareHeader failed during init for block %d at %d Hz: 0x%08X')
                        :format(i, sample_rate, tonumber(hr_prepare) or 0));
                end
            end
        end);

        if ok then
            return true;
        end

        last_err = tostring(err);
        close_device();
    end

    diag('m3a.audio.init', last_err);
    init_failed = true;
    return false;
end

function Audio.init()
    -- Do not open the device immediately. Open lazily when PCM is available.
    return true;
end

function Audio.close()
    close_device();
end

function Audio.enqueue(pcm)
    if type(pcm) ~= 'string' or #pcm == 0 then return end;
    pcm = scale_pcm(pcm, Audio.volume);

    while #queue > 0 and queued_bytes + #pcm > LATENCY_CAP_BYTES do
        queued_bytes = queued_bytes - #queue[1];
        table.remove(queue, 1);
    end

    queue[#queue + 1] = pcm;
    queued_bytes = queued_bytes + #pcm;
end

function Audio.flush(max_bytes)
    if #queue == 0 then return end;

    if not device_open or hwo == nil then
        if init_failed then
            return;
        end

        if not init_device() then
            return;
        end
    end

    local ok, err = pcall(function()
        local block_bytes = tonumber(max_bytes) or BLOCK_BYTES;
        if block_bytes <= 0 then
            block_bytes = BLOCK_BYTES;
        end
        if block_bytes > BLOCK_BYTES then
            block_bytes = BLOCK_BYTES;
        end

        -- Greedy drain: production is ~131072 bytes/sec (32768 Hz stereo
        -- 16-bit) and must not be coupled to the render present rate.
        while #queue > 0 do
            local queued = 0;
            local free = nil;

            for i = 0, BLOCKS - 1 do
                local flags = tonumber(hdrs[i].dwFlags) or 0;

                if bit.band(flags, WHDR_INQUEUE) ~= 0 then
                    queued = queued + 1;
                elseif free == nil and bit.band(flags, WHDR_PREPARED) ~= 0 then
                    free = i;
                end
            end

            if free == nil or queued >= MAX_QUEUED then
                break;
            end

            local chunk = queue[1];

            if type(chunk) ~= 'string' or #chunk == 0 then
                table.remove(queue, 1);
                queued_bytes = math.max(0, queued_bytes - (type(chunk) == 'string' and #chunk or 0));
            else
                local write_len = math.min(#chunk, block_bytes);

                ffi.copy(bufs[free], chunk:sub(1, write_len), write_len);

                hdrs[free].dwBufferLength  = write_len;
                hdrs[free].dwBytesRecorded = 0;

                local hr_write = winmm.waveOutWrite(hwo, hdrs + free, ffi.sizeof('WAVEHDR'));
                
                if hr_write ~= 0 then
                    diag('m3a.audio.write', ('waveOutWrite failed: 0x%08X'):format(tonumber(hr_write) or 0));
                    close_device();
                    return;
                end

                if write_len >= #chunk then
                    table.remove(queue, 1);
                    queued_bytes = math.max(0, queued_bytes - #chunk);
                else
                    queue[1] = chunk:sub(write_len + 1);
                    queued_bytes = math.max(0, queued_bytes - write_len);
                end
            end
        end

    end);

    if not ok then
        diag('m3a.audio.flush', tostring(err));
        close_device();
    end
end


-- TEMPORARY M3A MINIMAL WAVEOUT PROBE START
function Audio.probe_minimal()
    local hdr_size = ffi.sizeof('WAVEHDR');

    local function probe_rate(sample_rate)
        local fmt = ffi.new('WAVEFORMATEX');
        fmt.wFormatTag      = 1;       -- WAVE_FORMAT_PCM
        fmt.nChannels       = CHANNELS;
        fmt.nSamplesPerSec  = sample_rate;
        fmt.wBitsPerSample  = 16;
        fmt.nBlockAlign     = CHANNELS * 2;
        fmt.nAvgBytesPerSec = sample_rate * CHANNELS * 2;
        fmt.cbSize          = 0;

        local dev = ffi.new('void*[1]');

        local hr_open = winmm.waveOutOpen(dev, WAVE_MAPPER, fmt, 0, 0, 0);
        if hr_open ~= 0 or dev[0] == nil then
            return false, ('open failed for %d Hz: 0x%08X')
                :format(sample_rate, tonumber(hr_open) or 0);
        end

        local probe_hwo = dev[0];

        -- 16 bytes of silence.
        -- For stereo 16-bit PCM this is 4 samples total, or 2 frames.
        local data = ffi.new('uint8_t[16]');

        local hdr = ffi.new('WAVEHDR');
        hdr.lpData          = ffi.cast('char *', data);
        hdr.dwBufferLength  = 16;
        hdr.dwBytesRecorded = 0;
        hdr.dwUser          = 0;
        hdr.dwFlags         = 0;
        hdr.dwLoops         = 0;
        hdr.lpNext          = nil;
        hdr.reserved        = 0;

        local hr_prepare = winmm.waveOutPrepareHeader(probe_hwo, hdr, hdr_size);
        if hr_prepare ~= 0 then
            winmm.waveOutClose(probe_hwo);
            return false, ('prepare failed for %d Hz hwo=%s: 0x%08X sizeof_hdr=%d')
                :format(sample_rate, tostring(probe_hwo), tonumber(hr_prepare) or 0, hdr_size);
        end

        local hr_write = winmm.waveOutWrite(probe_hwo, hdr, hdr_size);
        if hr_write ~= 0 then
            pcall(winmm.waveOutUnprepareHeader, probe_hwo, hdr, hdr_size);
            winmm.waveOutClose(probe_hwo);
            return false, ('write failed for %d Hz hwo=%s: 0x%08X')
                :format(sample_rate, tostring(probe_hwo), tonumber(hr_write) or 0);
        end

        local waited = 0;
        local done = false;

        while waited < 500 do
            if bit.band(tonumber(hdr.dwFlags) or 0, WHDR_DONE) ~= 0 then
                done = true;
                break;
            end
            waited = waited + 1;
        end

        if not done then
            pcall(winmm.waveOutReset, probe_hwo);
        end

        local hr_unprepare = winmm.waveOutUnprepareHeader(probe_hwo, hdr, hdr_size);
        if hr_unprepare ~= 0 then
            diag('m3a.audio.probe_unprepare', ('%d Hz: 0x%08X'):format(sample_rate, tonumber(hr_unprepare) or 0));
        end

        local hr_close = winmm.waveOutClose(probe_hwo);
        if hr_close ~= 0 then
            return false, ('close failed for %d Hz hwo=%s: 0x%08X')
                :format(sample_rate, tostring(probe_hwo), tonumber(hr_close) or 0);
        end

        return true, ('ok rate=%d hwo=%s waited=%d done=%s sizeof_hdr=%d version=%s')
            :format(sample_rate, tostring(probe_hwo), waited, tostring(done), hdr_size, Audio.VERSION);
    end

    local ok, result = pcall(function()
        if not load_winmm() then
            error('winmm.dll is not available');
        end

        local last_err = 'no rate attempted';

        for _, sample_rate in ipairs(SAMPLE_RATES) do
            local pok, pmsg = probe_rate(sample_rate);
            if pok then
                return pmsg;
            end
            last_err = pmsg;
        end

        error(last_err);
    end);

    if not ok then
        return false, tostring(result);
    end

    return true, result;
end
-- TEMPORARY M3A MINIMAL WAVEOUT PROBE END


return Audio;
