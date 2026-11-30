local here = (arg and arg[0] or ''):match('^(.*)[/\\]') or '.'
package.path = here .. '/../../addons-src/vanasync/?.lua;' .. package.path
-- stand-ins: no ImGui, no d3d8 (the icon is not drawn here; its logic is)
package.preload['imgui'] = function() error('no imgui in tests') end
package.preload['d3d8'] = function() error('no d3d8 in tests') end
local H = require('hud')
local n, failed = 0, 0
local function check(name, ok) n = n + 1; if not ok then failed = failed + 1; print('FAIL ' .. name) end end

-- JSON reader
local t = H.decode('{"own":true,"ack":12,"hud":{"page":true,"mode":"radio","title":"Caf\\u00e9 \\"Live\\" \\ud83c\\udfb5","set":{"toast":true,"toastSeconds":4},"track":3,"volume":55,"paused":false}}')
check('decodes the reply', t and t.ack == 12 and t.hud.mode == 'radio' and t.hud.set.toast == true and t.hud.volume == 55)
check('unicode and escapes', t.hud.title == 'Café "Live" \240\159\142\181')
check('garbage is nil', H.decode('{"own":tru') == nil and H.decode('') == nil)

-- requests ride on snapshots until acknowledged, then stop; a lost one gives up after a few
H.request('next')
local seq = H.req[1]
local extra = H.snapshotExtra()
check('request in the snapshot', extra == (',"req":[%d,"next"]'):format(seq))
H.onReply('{"own":false,"ack":' .. seq .. '}', 10)
check('acknowledged: no more', H.req == nil and H.snapshotExtra() == '')
H.request('toggle')
for _ = 1, H.REPEAT + 2 do H.snapshotExtra() end
check('gives up after a few snapshots', H.req == nil)

-- the view: never shows old state as live
H.state = nil; H.replyAt = -100
local v = H.view(0)
check('no host: warning, neutral note', v.warn and v.icon == 'icons\\unknown.png')
H.onReply('{"own":false,"hud":{"page":true,"mode":"sync","label":"Game Sync","paused":false,"playing":true,"started":true,"title":"Against the Odds","artist":"JØ","source":"Melodies of Forever","context":"battle","combat":true,"track":1,"volume":80,"set":{"badge":true,"artist":true,"toast":true,"toastSeconds":4,"quietInCombat":true}}}', 100)
v = H.view(100)
check('sync: crystal and battle badge', v.icon == 'icons\\sync.png' and v.badge == 'badges\\battle.png' and not v.warn)
check('tooltip has title, artist, album, context', v.lines[2] == 'Against the Odds' and v.lines[3] == 'by JØ' and v.lines[4] == 'Melodies of Forever' and v.lines[5] == 'In battle')
v = H.view(102)
check('stale after the host stops answering', v.warn)
H.state.page = false; H.replyAt = 200
check('page closed: warning', H.view(200).warn)
H.state.page = true; H.state.started = false
check('not started: dormant crystal', H.view(200).icon == 'icons\\dormant.png')
H.state.started = true; H.state.mode = 'playlist'; H.state.paused = true; H.state.playing = false
v = H.view(200)
check('paused keeps the mode, dimmed, with a mark', v.icon == 'icons\\playlist.png' and v.paused and v.dim)
H.state.mode = 'something new'
check('unknown mode: neutral note', H.view(200).icon == 'icons\\unknown.png')
H.state.mode = 'sync'; H.state.set.badge = false
check('badge can be switched off', H.view(200).badge == nil)

-- Now Playing note: only on a real change, never in a fight when asked, no stale queue
H.lastTrack = nil; H.toast = nil
H.state = { page = true, mode = 'radio', label = 'Radio', started = true, playing = true, title = 'One', artist = 'A', track = 1, combat = false,
            set = { toast = true, toastSeconds = 4, artist = true, quietInCombat = true } }
H.replyAt = 300
H.noteTrack(300)
check('no note for the first report', H.toast == nil)
H.state.track = 2; H.state.title = 'Two'
H.noteTrack(301)
check('note on a change', H.toast and H.toast.text == 'Two — A' and H.toast.untilAt == 305)
H.noteTrack(301.5)
check('same track: no new note', H.toast.text == 'Two — A')
H.state.track = 3; H.state.title = 'Three'; H.state.combat = true
H.toast = nil
H.noteTrack(302)
check('quiet in combat', H.toast == nil)
H.state.track = 4; H.state.combat = false; H.state.set.toast = false
H.noteTrack(303)
check('off by default switch respected', H.toast == nil)

print(('%d of %d passed'):format(n - failed, n))
os.exit(failed == 0 and 0 or 1)
